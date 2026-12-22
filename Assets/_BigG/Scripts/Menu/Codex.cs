namespace BigG
{
    /// <summary>
    /// Who's who, for the CODEX page of the main menu. To add someone, add an entry here and a picture for them in MainMenu.uss
    /// (.portrait--key).
    /// </summary>
    public static class Codex
    {
        public sealed class Entry
        {
            public readonly string Key, Name, Role, Text;

            public Entry(string key, string name, string role, string text)
            {
                Key = key;
                Name = name;
                Role = role;
                Text = text;
            }
        }

        public static readonly Entry[] People =
        {
            new Entry("josiah", "Josiah Richards", "Cabinet Secretary",
                "The country's most senior civil servant. He runs the Cabinet Office, and the Prime Minister hears from him before hearing from almost anyone else.\n\n"
                + "Careful, dry and very hard to surprise. He believes civil servants should never pick sides, or be seen to get involved."),
            new Entry("peter", "Peter Chambers", "Private Secretary to the Cabinet Secretary (G7)",
                "Runs Josiah's private office. He decides who gets through the door, what goes in the diary and what gets written down.\n\n"
                + "He takes the minutes, and he remembers everything, including the meetings that never officially happened."),
            new Entry("gareth", "Gareth Williams", "Secretariat Officer Lead (Grade 7)",
                "Big G, to everyone who knows him. He leads a secretariat team at the Cabinet Office and takes the train in from south London.\n\n"
                + "He is who Josiah rings when something can't go in an email.")
        };

        public const string Disclaimer =
            "This is a work of fiction. All names, characters, places and events are invented or used fictitiously. "
            + "Any resemblance to actual persons, living or dead, or to actual events is purely coincidental.";
    }
}
