using System;
using System.Collections.Generic;
using UnityEngine;

namespace BigG
{
    /// <summary>Player options: loaded once at startup, applied immediately, kept in PlayerPrefs.</summary>
    public static class GameSettings
    {
        public static readonly int[] FrameLimits = { 30, 60, 120, 144, 0 };   // 0 = unlimited
        const int VolumeSteps = 10;

        public static event Action Changed;

        public static List<Vector2Int> Resolutions { get; private set; } = new List<Vector2Int>();
        public static int ResolutionIndex { get; private set; }
        public static bool Fullscreen { get; private set; }
        public static bool VSync { get; private set; }
        public static int FrameLimitIndex { get; private set; }
        public static int Quality { get; private set; }
        public static int MasterVolume { get; private set; }
        public static int MusicVolume { get; private set; }
        public static int EffectsVolume { get; private set; }

        public static float MusicGain => Gain(MusicVolume);
        public static float EffectsGain => Gain(EffectsVolume);

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void Load()
        {
            Changed = null;
            Resolutions = new List<Vector2Int>();
            foreach (Resolution mode in Screen.resolutions)
            {
                var size = new Vector2Int(mode.width, mode.height);
                if (!Resolutions.Contains(size)) Resolutions.Add(size);
            }
            if (Resolutions.Count == 0) Resolutions.Add(new Vector2Int(Screen.width, Screen.height));

            var native = Resolutions[Resolutions.Count - 1];
            var saved = new Vector2Int(PlayerPrefs.GetInt("video.width", native.x), PlayerPrefs.GetInt("video.height", native.y));
            ResolutionIndex = Mathf.Max(0, Resolutions.IndexOf(saved));
            if (!Resolutions.Contains(saved)) ResolutionIndex = Resolutions.Count - 1;

            Fullscreen = PlayerPrefs.GetInt("video.fullscreen", 1) == 1;
            VSync = PlayerPrefs.GetInt("video.vsync", 1) == 1;
            FrameLimitIndex = Mathf.Clamp(PlayerPrefs.GetInt("video.framelimit", FrameLimits.Length - 1), 0, FrameLimits.Length - 1);
            Quality = Mathf.Clamp(PlayerPrefs.GetInt("video.quality", QualitySettings.names.Length - 1), 0, QualitySettings.names.Length - 1);
            MasterVolume = Mathf.Clamp(PlayerPrefs.GetInt("audio.master", 8), 0, VolumeSteps);
            MusicVolume = Mathf.Clamp(PlayerPrefs.GetInt("audio.music", 7), 0, VolumeSteps);
            EffectsVolume = Mathf.Clamp(PlayerPrefs.GetInt("audio.effects", 8), 0, VolumeSteps);

            ApplyScreen();
            ApplyQuality();
            ApplyAudio();
        }

        public static void StepResolution(int by)
        {
            ResolutionIndex = Mathf.Clamp(ResolutionIndex + by, 0, Resolutions.Count - 1);
            PlayerPrefs.SetInt("video.width", Resolutions[ResolutionIndex].x);
            PlayerPrefs.SetInt("video.height", Resolutions[ResolutionIndex].y);
            ApplyScreen();
            Save();
        }

        public static void ToggleFullscreen()
        {
            Fullscreen = !Fullscreen;
            PlayerPrefs.SetInt("video.fullscreen", Fullscreen ? 1 : 0);
            ApplyScreen();
            Save();
        }

        public static void ToggleVSync()
        {
            VSync = !VSync;
            PlayerPrefs.SetInt("video.vsync", VSync ? 1 : 0);
            ApplyQuality();
            Save();
        }

        public static void StepFrameLimit(int by)
        {
            FrameLimitIndex = Mathf.Clamp(FrameLimitIndex + by, 0, FrameLimits.Length - 1);
            PlayerPrefs.SetInt("video.framelimit", FrameLimitIndex);
            ApplyQuality();
            Save();
        }

        public static void StepQuality(int by)
        {
            Quality = Mathf.Clamp(Quality + by, 0, QualitySettings.names.Length - 1);
            PlayerPrefs.SetInt("video.quality", Quality);
            ApplyQuality();
            Save();
        }

        public static void StepMaster(int by) { MasterVolume = StepVolume("audio.master", MasterVolume, by); ApplyAudio(); Save(); }
        public static void StepMusic(int by) { MusicVolume = StepVolume("audio.music", MusicVolume, by); Save(); }
        public static void StepEffects(int by) { EffectsVolume = StepVolume("audio.effects", EffectsVolume, by); Save(); }

        static int StepVolume(string key, int value, int by)
        {
            value = Mathf.Clamp(value + by, 0, VolumeSteps);
            PlayerPrefs.SetInt(key, value);
            return value;
        }

        // Squared, so each step sounds like an even change in loudness.
        static float Gain(int step) => Mathf.Pow(step / (float)VolumeSteps, 2f);

        static void ApplyAudio() => AudioListener.volume = Gain(MasterVolume);

        static void ApplyQuality()
        {
            QualitySettings.SetQualityLevel(Quality, true);
            QualitySettings.vSyncCount = VSync ? 1 : 0;   // after SetQualityLevel, which resets it
            int limit = FrameLimits[FrameLimitIndex];
            Application.targetFrameRate = limit == 0 ? -1 : limit;
        }

        static void ApplyScreen()
        {
            if (Application.isEditor) return;
            Vector2Int size = Resolutions[ResolutionIndex];
            Screen.SetResolution(size.x, size.y, Fullscreen ? FullScreenMode.FullScreenWindow : FullScreenMode.Windowed);
        }

        static void Save()
        {
            PlayerPrefs.Save();
            Changed?.Invoke();
        }
    }
}
