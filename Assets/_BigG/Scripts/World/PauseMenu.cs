using System;
using System.Linq;
using UnityEngine;
using UnityEngine.UIElements;

namespace BigG
{
    /// <summary>
    /// The pages of the pause menu: resume, save, load, who's who among the Citizens, and leaving. Saving happens here, when the
    /// player picks a slot, and nowhere else in the game.
    /// </summary>
    public sealed class PauseMenu
    {
        enum Page { Main, Save, Load, Citizens, Leave }

        readonly VisualElement root, items, report;
        readonly Label note;
        readonly Action resume;
        readonly Action<string> leaveFor;   // a scene
        readonly Action<bool> sound;        // true for a choice, false for a move
        readonly System.Collections.Generic.List<MenuEntry> entries = new System.Collections.Generic.List<MenuEntry>();
        Page page;
        int index;
        MenuEntry sureOf;      // the slot that has been picked once already
        float wentBack = -1f;
        bool leaving, quiet;

        public PauseMenu(VisualElement root, Action resume, Action<string> leaveFor, Action<bool> sound)
        {
            this.root = root;
            this.resume = resume;
            this.leaveFor = leaveFor;
            this.sound = sound;
            items = root.Q("pause-items");
            note = root.Q<Label>("pause-note");
            report = root.Q("pause-report");
            root.RegisterCallback<NavigationCancelEvent>(_ => { if (page != Page.Main) Back(); }, TrickleDown.TrickleDown);
        }

        public void Open()
        {
            index = 0;
            Go(Page.Main);
        }

        /// <summary>Esc or Start. False if there was nothing to go back from, so the game should carry on.</summary>
        public bool Back()
        {
            if (Time.unscaledTime - wentBack < 0.15f) return true;   // the same key press, reported twice
            if (page == Page.Main) return false;
            wentBack = Time.unscaledTime;
            sound(false);
            Go(Page.Main);
            return true;
        }

        public void KeepFocus()
        {
            if (entries.Count > 0 && !entries.Contains(root.focusController?.focusedElement as MenuEntry)) Focus(index);
        }

        public void Move(int by)
        {
            if (entries.Count == 0) return;
            Focus((index + by + entries.Count) % entries.Count);
        }

        void Focus(int to)
        {
            quiet = to == index;
            entries[to].Focus();
            quiet = false;
        }

        MenuEntry Add(string text, Action action, string detail = null)
        {
            MenuEntry entry = null;
            entry = new MenuEntry(text, () =>
            {
                if (leaving) return;
                sound(true);
                action();
            });
            if (detail != null) entry.Detail = detail;
            int at = entries.Count;
            entry.RegisterCallback<FocusInEvent>(_ =>
            {
                if (!quiet && index != at) sound(false);
                index = at;
            });
            entries.Add(entry);
            items.Add(entry);
            return entry;
        }

        void Go(Page next)
        {
            int start = next == Page.Main ? (int)page : 0;   // back to the line it was opened from
            page = next;
            sureOf = null;
            items.Clear();
            entries.Clear();
            report.Clear();
            report.style.display = next == Page.Citizens ? DisplayStyle.Flex : DisplayStyle.None;
            note.text = "";
            switch (next)
            {
                case Page.Main:
                    Add("RESUME", resume);
                    Add("SAVE GAME", () => Go(Page.Save));
                    Add("LOAD GAME", () => Go(Page.Load));
                    Add("CITIZENS", () => Go(Page.Citizens));
                    Add("MAIN MENU", () => Go(Page.Leave));
                    break;
                case Page.Save:
                    note.text = "The game never saves by itself. Pick a slot.";
                    for (int i = 0; i < SaveGame.Slots; i++) AddSaveSlot(i);
                    Add("BACK", () => Back());
                    break;
                case Page.Load:
                    AddLoadSlots();
                    Add("BACK", () => Back());
                    break;
                case Page.Citizens:
                    Report();
                    Add("BACK", () => Back());
                    break;
                case Page.Leave:
                    note.text = "Anything since you last saved will be lost.";
                    Add("STAY", () => Back());
                    Add("SAVE GAME", () => Go(Page.Save));
                    Add("LEAVE", () => Leave("MainMenu"));
                    break;
            }
            index = Mathf.Clamp(start, 0, entries.Count - 1);
            Focus(index);
        }

        void AddSaveSlot(int slot)
        {
            SaveData there = SaveGame.Read(slot);
            bool taken = SaveGame.Taken(slot);
            MenuEntry entry = null;
            entry = Add($"SLOT {slot + 1}", () =>
            {
                if (taken && sureOf != entry)
                {
                    if (sureOf != null) Go(Page.Save, slot);
                    entry = entries[slot];
                    sureOf = entry;
                    entry.Text = "SAVE OVER THIS ONE?";
                    return;
                }
                SaveData data = GameState.Capture();
                bool saved = SaveGame.Write(slot, data);
                Go(Page.Save, slot);
                note.text = saved ? $"Saved in slot {slot + 1}. You will come back to this spot." : "That could not be saved. Is the disk full?";
            }, there != null ? $"{there.Title}, {there.Details}" : taken ? "This save can\u2019t be read" : "Empty");
        }

        void Go(Page next, int at)
        {
            Go(next);
            Focus(at);
        }

        void AddLoadSlots()
        {
            for (int i = 0; i < SaveGame.Slots; i++)
            {
                SaveData save = SaveGame.Read(i);
                if (save != null) Add($"SLOT {i + 1}", () => Leave(GameState.Prepare(save, save.scene)), $"{save.Title}, {save.Details}");
            }
            note.text = entries.Count > 0 ? "Anything since you last saved will be lost." : "There are no saves yet.";
        }

        void Leave(string scene)
        {
            leaving = true;
            leaveFor(scene);
        }

        // ------------------------------------------------------------ the Citizens

        void Report()
        {
            CitizenCrowd crowd = CitizenCrowd.Instance;
            if (!crowd)
            {
                Line("There are no Citizens in the city.", "report__text");
                return;
            }
            Society society = crowd.Society;
            VisualElement left = Column(), right = Column();

            Line("Guilds", "report__heading", left);
            foreach (Society.Guild g in society.guilds.OrderByDescending(g => g.members.Count).Take(6))
                Line($"[{g.tag}] {g.name}: {g.members.Count} members, led by {society.NameOf(g.leader)}" + (g.warsWon > 0 ? $". Wars won: {g.warsWon}" : ""), "report__text", left);
            if (society.guilds.Count == 0) Line("Nobody has started one yet.", "report__text", left);
            if (society.wars.Count > 0) Line("At war", "report__heading", left);
            foreach (Society.War w in society.wars.Take(3)) Line(society.WarText(w), "report__text", left);

            Line("Your friends", "report__heading", left);
            string[] friends = Citizens.All.Where(c => society.LikesPlayer(c.id)).Select(c => c.name).ToArray();
            Line(friends.Length == 0 ? "None yet. Stop and talk to people." : string.Join(", ", friends.Take(12)) + (friends.Length > 12 ? $" and {friends.Length - 12} more" : ""), "report__text", left);

            Line("Lately", "report__heading", right);
            foreach (Society.Line l in society.log.AsEnumerable().Reverse().Take(14)) Line(l.text, "report__text", right);
            if (society.log.Count == 0) Line("Nothing to speak of.", "report__text", right);
        }

        VisualElement Column()
        {
            var column = new VisualElement { pickingMode = PickingMode.Ignore };
            column.AddToClassList("report__column");
            report.Add(column);
            return column;
        }

        void Line(string text, string style, VisualElement into = null)
        {
            var line = new Label(text) { pickingMode = PickingMode.Ignore, enableRichText = false };
            line.AddToClassList(style);
            (into ?? report).Add(line);
        }
    }
}
