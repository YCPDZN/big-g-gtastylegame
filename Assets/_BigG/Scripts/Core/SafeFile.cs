using System;
using System.IO;
using UnityEngine;

namespace BigG
{
    /// <summary>Writes a file so that a crash or a full disk half way through leaves the old one as it was.</summary>
    public static class SafeFile
    {
        public static bool Write(string path, string text)
        {
            try
            {
                string next = path + ".new";
                File.WriteAllText(next, text);
                if (File.Exists(path)) File.Replace(next, path, null);
                else File.Move(next, path);
                return true;
            }
            catch (Exception problem) when (problem is IOException or UnauthorizedAccessException)
            {
                Debug.LogError($"BIG G: {Path.GetFileName(path)} could not be written. {problem.Message}");
                return false;
            }
        }
    }
}
