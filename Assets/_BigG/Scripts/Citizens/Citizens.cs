using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEngine;

namespace BigG
{
    /// <summary>
    /// Everybody who has been made on the CITIZENS page. There is nobody until the player makes somebody. They live in the city whichever save is being played, so they are in a file
    /// of their own, written when the player makes, changes or deletes somebody and at no other time.
    /// </summary>
    public static class Citizens
    {
        public const int Most = 100;
        const int Version = 2;
        const string Starter = "neighbour";

        [Serializable] sealed class Roster { public int version = Version; public List<Citizen> citizens = new List<Citizen>(); }

        static List<Citizen> all;
        static bool old;   // the file is from before version 2, when the game put forty people of its own in it

        static string FilePath => Path.Combine(Application.persistentDataPath, "citizens.json");
        public static bool Full => All.Count >= Most;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void Reset() => (all, old) = (null, false);

        public static IReadOnlyList<Citizen> All
        {
            get
            {
                if (all == null) all = Read() ?? new List<Citizen>();
                return all;
            }
        }

        static List<Citizen> Read()
        {
            if (!File.Exists(FilePath)) return null;
            try
            {
                var roster = JsonUtility.FromJson<Roster>(File.ReadAllText(FilePath));
                var people = new List<Citizen>();
                old = roster.version < Version;
                foreach (Citizen c in roster.citizens)
                {
                    if (old && c.id != null && c.id.StartsWith(Starter, StringComparison.Ordinal)) continue;   // the game's own, not the player's
                    if (string.IsNullOrEmpty(c.id) || people.Any(p => p.id == c.id)) continue;
                    c.name = Citizen.Clean(c.name, Citizen.NameLength);
                    if (c.name.Length == 0) c.name = "Nobody";
                    c.about = Citizen.Clean(c.about, Citizen.AboutLength);
                    if (c.colours == null || c.colours.Length != 4) c.colours = new int[4];
                    people.Add(c);
                }
                return people;
            }
            catch (Exception problem)
            {
                // Keep what's there under another name rather than write over it.
                Debug.LogWarning($"BIG G: citizens.json could not be read, so it has been put aside as citizens.broken.json. {problem.Message}");
                try { File.Copy(FilePath, Path.ChangeExtension(FilePath, ".broken.json"), true); }
                catch (IOException) { }
                return null;
            }
        }

        static Citizen Fresh(CitizenLibrary library, System.Random dice, List<Citizen> people)
        {
            Citizen person = library.Random(dice);
            for (int i = 0; i < 20 && people.Any(p => p.name == person.name); i++) person.name = Names.Random(dice, library.Find(person.body).female);
            return person;
        }

        /// <summary>Adds somebody, or replaces them if they are here already.</summary>
        public static void Keep(Citizen person)
        {
            List<Citizen> people = All.ToList();
            int at = people.FindIndex(p => p.id == person.id);
            if (at >= 0) people[at] = person.Copy();
            else if (people.Count < Most) people.Insert(0, person.Copy());
            Write(people);
        }

        public static void Remove(string id) => Write(All.Where(p => p.id != id).ToList());

        /// <summary>Adds people made up on the spot, and says how many there was room for.</summary>
        public static int AddRandom(int count)
        {
            CitizenLibrary library = CitizenLibrary.Load();
            if (!library) return 0;
            List<Citizen> people = All.ToList();
            var dice = new System.Random();
            count = Mathf.Min(count, Most - people.Count);
            for (int i = 0; i < count; i++) people.Insert(0, Fresh(library, dice, people));
            if (count > 0) Write(people);
            return count;
        }

        static void Write(List<Citizen> people)
        {
            all = people;
            if (old)
            {
                // The people it came with are about to go for good, so keep the old file by, once.
                old = false;
                try { File.Copy(FilePath, Path.ChangeExtension(FilePath, ".old.json"), true); }
                catch (IOException) { }
            }
            SafeFile.Write(FilePath, JsonUtility.ToJson(new Roster { citizens = people }, true));
        }
    }
}
