using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UIElements;

namespace BigG
{
    /// <summary>
    /// What an online game would draw over the other players: name, level and guild over their heads, speech bubbles, the chat window
    /// and who has just fallen out with whom. GameHud runs it.
    /// </summary>
    public sealed class CitizenOverlay
    {
        const float NamesWithin = 24f, WordsWithin = 32f, FeedSeconds = 11f;
        const int FeedLines = 7;

        sealed class Plate
        {
            public VisualElement Root, Health, HealthBar;
            public Label Name, Guild, Words;
            public StreetPerson Who;
            public string Shown;
            public bool Clear, Kept;
        }

        sealed class FeedLine { public Label Label; public float Left; }

        readonly VisualElement layer, feed;
        readonly Dictionary<StreetPerson, Plate> plates = new Dictionary<StreetPerson, Plate>();
        readonly Stack<Plate> spare = new Stack<Plate>();
        readonly List<StreetPerson> gone = new List<StreetPerson>();
        readonly List<FeedLine> lines = new List<FeedLine>();
        CitizenCrowd crowd;
        int frame;

        public CitizenOverlay(VisualElement root)
        {
            layer = root.Q("people");
            feed = root.Q("feed");
            layer.Clear();
            feed.Clear();
        }

        public void Close() => Listen(null);

        void Listen(CitizenCrowd to)
        {
            if (crowd == to) return;
            if (!ReferenceEquals(crowd, null))
            {
                crowd.Said -= OnSaid;
                crowd.Society.Happened -= OnHappened;
            }
            crowd = to;
            if (!to) return;
            to.Said += OnSaid;
            to.Society.Happened += OnHappened;
        }

        public void Update()
        {
            Listen(CitizenCrowd.Instance);
            for (int i = lines.Count - 1; i >= 0; i--)
            {
                lines[i].Left -= Time.deltaTime;
                if (lines[i].Left < 1f) lines[i].Label.AddToClassList("feed__line--going");
                if (lines[i].Left > 0f) continue;
                lines[i].Label.RemoveFromHierarchy();
                lines.RemoveAt(i);
            }
            Camera view = Camera.main;
            if (!crowd || !view || layer.panel == null) return;

            frame++;
            foreach (Plate p in plates.Values) p.Kept = false;
            Vector3 eye = view.transform.position;
            foreach (CitizenAgent a in crowd.Agents) if (a) Place(a, view, eye, NamesWithin);
            foreach (CitizenCrowd.Bubble b in crowd.Bubbles) if (b.Who) Place(b.Who, view, eye, WordsWithin, b.Text);
            gone.Clear();
            foreach (KeyValuePair<StreetPerson, Plate> p in plates) if (!p.Value.Kept) gone.Add(p.Key);
            foreach (StreetPerson who in gone)
            {
                Plate p = plates[who];
                plates.Remove(who);
                p.Root.style.display = DisplayStyle.None;
                p.Who = null;
                spare.Push(p);
            }
        }

        void Place(StreetPerson who, Camera view, Vector3 eye, float within, string words = null)
        {
            Vector3 head = who.transform.position + Vector3.up * (who.Down ? 0.9f : 2.02f);
            Vector3 to = head - eye;
            float distance = to.magnitude;
            if (distance > within || Vector3.Dot(to, view.transform.forward) < 0.5f) return;
            bool made = !plates.TryGetValue(who, out Plate plate);
            if (made)
            {
                plate = spare.Count > 0 ? spare.Pop() : Make();
                plate.Who = who;
                plate.Shown = null;
                plate.Words.style.display = DisplayStyle.None;
                plates[who] = plate;
            }
            // Not through walls. Looked at now and then, not every frame for everybody.
            if (made || (frame + (who.GetHashCode() & 7)) % 8 == 0) plate.Clear = !Physics.Linecast(eye, head, 1, QueryTriggerInteraction.Ignore);

            bool first = !plate.Kept;
            plate.Kept = true;
            plate.Root.style.display = plate.Clear ? DisplayStyle.Flex : DisplayStyle.None;
            if (first)
            {
                Describe(plate, who, distance);
                Vector2 at = RuntimePanelUtils.CameraTransformWorldToPanel(layer.panel, head, view);
                plate.Root.style.left = at.x;
                plate.Root.style.top = at.y;
                plate.Root.style.opacity = Mathf.Clamp01((within - distance) / 6f);
                plate.Words.style.display = DisplayStyle.None;
            }
            if (words == null) return;
            plate.Words.text = words;
            plate.Words.style.display = DisplayStyle.Flex;
        }

        void Describe(Plate plate, StreetPerson who, float distance)
        {
            var agent = who as CitizenAgent;
            plate.Name.style.display = plate.Guild.style.display = agent && distance < NamesWithin ? DisplayStyle.Flex : DisplayStyle.None;
            bool hurt = who.Fighting && !who.Friendly;
            plate.Health.style.display = agent && hurt ? DisplayStyle.Flex : DisplayStyle.None;
            if (hurt) plate.HealthBar.style.width = Length.Percent(Mathf.Clamp01(who.Health) * 100f);
            if (!agent) return;
            Citizen c = agent.Citizen;
            Society.Guild guild = crowd.Society.GuildOf(c.id);
            string text = $"{crowd.Society.Level(c.id)}  {c.name}|{guild?.tag}";
            if (text == plate.Shown) return;
            plate.Shown = text;
            plate.Name.text = $"{crowd.Society.Level(c.id)}  {c.name}";
            plate.Guild.text = guild == null ? "" : $"[{guild.tag}] {guild.name}";
            if (guild != null) plate.Guild.style.color = Color.HSVToRGB(guild.hue / 360f, 0.45f, 1f);
            foreach (Side side in new[] { Side.Peace, Side.Own, Side.Trouble }) plate.Name.EnableInClassList("plate__name--" + side.ToString().ToLowerInvariant(), side == c.side);
        }

        Plate Make()
        {
            var plate = new Plate { Root = Box("plate"), Words = Text("plate__words"), Name = Text("plate__name"), Guild = Text("plate__guild"), Health = Box("plate__health"), HealthBar = Box("plate__bar") };
            plate.Health.Add(plate.HealthBar);
            plate.Root.Add(plate.Words);
            plate.Root.Add(plate.Name);
            plate.Root.Add(plate.Guild);
            plate.Root.Add(plate.Health);
            layer.Add(plate.Root);
            return plate;
        }

        static VisualElement Box(string style)
        {
            var box = new VisualElement { pickingMode = PickingMode.Ignore };
            box.AddToClassList(style);
            return box;
        }

        static Label Text(string style)
        {
            var text = new Label { pickingMode = PickingMode.Ignore, enableRichText = false };
            text.AddToClassList(style);
            return text;
        }

        // ------------------------------------------------------------ the chat window

        void OnSaid(CitizenAgent who, string text) => Feed($"{who.Citizen.name}: {text}", "feed__line--said");

        void OnHappened(Society.Happening h)
        {
            // Everybody hears about guilds and wars. The rest only matters if it is happening here.
            bool big = h.Kind is Society.Kind.Founded or Society.Kind.Disbanded or Society.Kind.War or Society.Kind.Peace;
            if (big || Near(h.A) || Near(h.B)) Feed(h.Text, big ? "feed__line--big" : "feed__line--news");
        }

        bool Near(string id)
        {
            if (string.IsNullOrEmpty(id)) return false;
            foreach (CitizenAgent a in crowd.Agents) if (a && a.Citizen.id == id) return a.DistanceTo(City.Instance.Focus) < 45f;
            return false;
        }

        void Feed(string text, string style)
        {
            Label label = Text("feed__line");
            label.AddToClassList(style);
            label.text = text;
            feed.Add(label);
            lines.Add(new FeedLine { Label = label, Left = FeedSeconds });
            while (lines.Count > FeedLines)
            {
                lines[0].Label.RemoveFromHierarchy();
                lines.RemoveAt(0);
            }
        }
    }
}
