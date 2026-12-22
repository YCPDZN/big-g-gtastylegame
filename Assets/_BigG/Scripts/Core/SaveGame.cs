using System.IO;
using UnityEngine;

namespace BigG
{
    /// <summary>Where the save lives. "Continue" appears on the menu once this file exists.</summary>
    public static class SaveGame
    {
        public static string FilePath => Path.Combine(Application.persistentDataPath, "save.json");
        public static bool Exists => File.Exists(FilePath);
    }
}
