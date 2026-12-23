using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using UnityEngine.UIElements;

namespace BigG
{
    /// <summary>The CITIZENS pages: who lives in the city, and the one where the player makes somebody or changes them.</summary>
    public sealed partial class MainMenuController
    {
        CitizenLibrary library;
        CitizenPreview preview;
        ScrollView citizenList;
        Label citizenCount, summary;
        MenuEntry remove, addTen;
        Citizen draft;          // the one on the creator page; not kept until SAVE
        bool draftIsNew, sure;
        string editing;         // id of the one to come back to in the list
        int idea;
        readonly System.Random dice = new System.Random();

        void BuildCitizens()
        {
            library = CitizenLibrary.Load();
            preview = new CitizenPreview(library, GameObject.Find("Big G"));
            VisualElement page = pages[Screen.Citizens];
            citizenCount = page.Q<Label>("citizens-count");
            citizenList = page.Q<ScrollView>("citizens-list");
            citizenList.focusable = false;
            citizenList.verticalScroller.focusable = false;
            var items = page.Q("citizens-items");
            items.Clear();
            items.Add(Item("NEW CITIZEN", () => OpenCreator(null)));
            items.Add(addTen = Item("ADD TEN AT RANDOM", () =>
            {
                Citizens.AddRandom(10);
                ListCitizens();
                Show(Screen.Citizens);
            }));
            var back = page.Q("citizens-back");
            back.Clear();
            back.Add(Item("BACK", Back, silent: true));
            summary = pages[Screen.Creator].Q<Label>("creator-summary");
            summary.enableRichText = false;
        }

        void OpenCitizens()
        {
            editing = null;
            ListCitizens();
            Show(Screen.Citizens);
        }

        void ListCitizens()
        {
            citizenCount.text = Citizens.All.Count == 0 ? "Nobody lives in the city yet" : $"{Citizens.All.Count} of {Citizens.Most} live in the city";
            addTen.style.display = Citizens.Full ? DisplayStyle.None : DisplayStyle.Flex;
            citizenList.Clear();
            foreach (Citizen citizen in Citizens.All)
            {
                Citizen who = citizen;
                MenuEntry entry = Item(who.name, () => OpenCreator(who));
                entry.Detail = $"{library.Find(who.body).label} model. {Citizen.SideName(who.side)}.";
                entry.userData = who.id;
                entry.RegisterCallback<FocusInEvent>(_ =>
                {
                    preview.Show(who);
                    citizenList.ScrollTo(entry);
                });
                citizenList.Add(entry);
            }
        }

        void OpenCreator(Citizen who)
        {
            draftIsNew = who == null;
            if (draftIsNew && Citizens.Full) return;
            draft = draftIsNew ? library.Random(dice) : who.Copy();
            editing = draft.id;
            sure = false;
            idea = 0;
            BuildCreator();
            Show(Screen.Creator);
        }

        /// <summary>The rows depend on what the chosen body wears, so this runs again when the body changes.</summary>
        void BuildCreator()
        {
            CitizenLibrary.Body body = library.Find(draft.body);
            draft.body = body.key;
            var list = pages[Screen.Creator].Q("creator-rows");
            list.Clear();
            list.Add(new TextRow("Name", Citizen.NameLength, "Nobody", () => draft.name,
                text => Change(() => { if (Citizen.Clean(text, Citizen.NameLength) is { Length: > 0 } name) draft.name = name; }),
                _ => Change(() => draft.name = Names.Random(dice, library.Find(draft.body).female))));
            list.Add(Row("Model", () => library.Find(draft.body).label, by =>
            {
                int at = library.Bodies.ToList().FindIndex(b => b.key == draft.body);
                draft.body = library.Bodies[(at + by + library.Bodies.Count) % library.Bodies.Count].key;
                Changed();
                root.schedule.Execute(() =>   // once this row has finished with the key press
                {
                    if (screen != Screen.Creator) return;
                    BuildCreator();
                    Show(Screen.Creator, keepPlace: true);
                });
            }));
            for (int i = 0; i < body.garments.Length; i++)
            {
                if (!body.Wears((Garment)i)) continue;
                int piece = i;
                int count = CitizenLibrary.Palette.Length;
                list.Add(Row(body.garments[i], () => CitizenLibrary.Palette[Mathf.Clamp(draft.colours[piece], 0, count - 1)].name,
                    by => Change(() => draft.colours[piece] = (draft.colours[piece] + by + count) % count))
                    .WithSwatch(() => library.Colour(library.Find(draft.body), (Garment)piece, draft.colours[piece])));
            }
            list.Add(Row("Temperament", () => Citizen.SideName(draft.side), by => Change(() => draft.side = (Side)(((int)draft.side + by + 3) % 3))));
            list.Add(new TextRow("About them", Citizen.AboutLength, "Leave it to chance", () => draft.about,
                text => Change(() => draft.about = Citizen.Clean(text, Citizen.AboutLength)),
                by => Change(() =>
                {
                    idea = (idea + by + Personality.Ideas.Length) % Personality.Ideas.Length;
                    draft.about = Personality.Ideas[idea];
                })));

            var items = pages[Screen.Creator].Q("creator-items");
            items.Clear();
            items.Add(Item("RANDOM CLOTHES", () =>
            {
                Change(() => draft.colours = CitizenLibrary.RandomColours(dice));
                list.Query<OptionRow>().ForEach(r => r.Refresh());
            }, silent: true));
            items.Add(Item(draftIsNew ? "SAVE CITIZEN" : "SAVE CHANGES", () =>
            {
                Citizens.Keep(draft);
                ListCitizens();
                Show(Screen.Citizens);
            }));
            remove = null;
            if (!draftIsNew) items.Add(remove = Item("DELETE", Remove));
            items.Add(Item("BACK WITHOUT SAVING", Back, silent: true));
            Changed();
        }

        void Remove()
        {
            if (!sure)
            {
                sure = true;
                remove.Text = $"DELETE {draft.name.ToUpperInvariant()} FOR GOOD?";
                return;
            }
            Citizens.Remove(draft.id);
            editing = null;
            ListCitizens();
            Show(Screen.Citizens);
        }

        void Change(System.Action what)
        {
            what();
            Changed();
        }

        void Changed()
        {
            summary.text = new Personality(draft).Summary;
            preview.Show(draft);
        }

        /// <summary>Where to put the cursor when the list opens: on whoever was being looked at, or at the top.</summary>
        int CitizenRow()
        {
            Citizen who = Citizens.All.FirstOrDefault(c => c.id == editing) ?? Citizens.All.FirstOrDefault();
            if (who != null) preview.Show(who);
            else preview.Visible(false);
            return editing == null ? 0 : Mathf.Max(0, rows.FindIndex(r => r.userData as string == editing));
        }
    }

    /// <summary>Stands a Citizen where Big G stands in the menu, while the CITIZENS pages are open.</summary>
    public sealed class CitizenPreview
    {
        readonly CitizenLibrary library;
        readonly GameObject bigG;
        readonly Transform place;
        CitizenBody body;
        string kind, wearing;

        public CitizenPreview(CitizenLibrary citizenLibrary, GameObject usual)
        {
            library = citizenLibrary;
            bigG = usual;
            place = new GameObject("Citizen Preview").transform;
            if (bigG) place.SetPositionAndRotation(bigG.transform.position, bigG.transform.rotation);
        }

        public void Show(Citizen who)
        {
            CitizenLibrary.Body wanted = library.Find(who.body);
            if (!body || kind != wanted.key)
            {
                if (body) Object.Destroy(body.gameObject);
                body = CitizenBody.Make(wanted, place);
                kind = wanted.key;
                wearing = null;
            }
            string clothes = string.Join(",", who.colours);
            if (clothes != wearing) body.Dress(library, wanted, who.colours);
            wearing = clothes;
            Visible(true);
        }

        public void Visible(bool on)
        {
            on &= body;
            if (body) body.gameObject.SetActive(on);
            if (bigG) bigG.SetActive(!on);
        }
    }
}
