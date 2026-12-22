using System;
using System.Globalization;
using System.IO;
using UnityEngine;

namespace BigG
{
    /// <summary>Everything a save remembers. GameState fills it in and puts it back.</summary>
    [Serializable]
    public sealed class SaveData
    {
        [Serializable] public sealed class CarData { public string model = ""; public Color paint; public Vector3 position; public float heading; }

        public int version = 1;
        public string scene, place;
        /// <summary>When it was saved, by the clock on the wall (UTC).</summary>
        public string saved;
        public float hour;
        public Vector3 position;
        public float heading, lookYaw, lookPitch;
        public float rain, wetness, rainTarget, rainSpell;
        public bool driving;
        public CarData car = new CarData();
        public Society society = new Society();

        /// <summary>Two lines for the list of saves.</summary>
        public string Title => string.IsNullOrEmpty(place) ? "London" : place;
        public string Details
        {
            get
            {
                int minutes = Mathf.FloorToInt(hour * 60f);
                string when = DateTime.TryParse(saved, CultureInfo.InvariantCulture, DateTimeStyles.RoundtripKind, out DateTime at) ? at.ToLocalTime().ToString("d MMM yyyy, HH:mm", CultureInfo.InvariantCulture) : "";
                return $"{minutes / 60:00}:{minutes % 60:00} in London. Saved {when}";
            }
        }
    }

    /// <summary>
    /// The save slots. The game only ever saves when the player picks a slot on the pause menu: nothing here runs by itself. "Continue"
    /// appears on the main menu once there is a save.
    /// </summary>
    public static class SaveGame
    {
        public const int Slots = 3;

        /// <summary>The save being loaded. Set before the scene changes; the city takes it from here as it starts.</summary>
        public static SaveData Loading { get; set; }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void Reset() => Loading = null;

        static string FilePath(int slot) => Path.Combine(Application.persistentDataPath, $"save{slot + 1}.json");

        /// <summary>What is in a slot, or null if it is empty or can't be read.</summary>
        public static SaveData Read(int slot)
        {
            string path = FilePath(slot);
            if (!File.Exists(path)) return null;
            try
            {
                var data = JsonUtility.FromJson<SaveData>(File.ReadAllText(path));
                return data != null && !string.IsNullOrEmpty(data.scene) ? data : null;
            }
            catch (Exception problem)
            {
                Debug.LogWarning($"BIG G: {Path.GetFileName(path)} could not be read. {problem.Message}");
                return null;
            }
        }

        /// <summary>True if there is a file in the slot, readable or not. Nothing is saved over one without asking.</summary>
        public static bool Taken(int slot) => File.Exists(FilePath(slot));

        public static bool Write(int slot, SaveData data)
        {
            data.saved = DateTime.UtcNow.ToString("o", CultureInfo.InvariantCulture);
            return SafeFile.Write(FilePath(slot), JsonUtility.ToJson(data));
        }

        /// <summary>The most recent save, or null.</summary>
        public static SaveData Latest()
        {
            SaveData latest = null;
            for (int i = 0; i < Slots; i++)
            {
                SaveData data = Read(i);
                if (data != null && (latest == null || string.CompareOrdinal(data.saved, latest.saved) > 0)) latest = data;
            }
            return latest;
        }
    }
}
