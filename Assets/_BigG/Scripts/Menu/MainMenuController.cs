using System;
using System.Collections;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.Controls;
using UnityEngine.SceneManagement;
using UnityEngine.UIElements;

namespace BigG
{
    /// <summary>
    /// Runs the front end: title card, main list, settings, codex, credits and quit prompt.
    /// Layout is in MainMenu.uxml, looks are in MainMenu.uss.
    /// </summary>
    [RequireComponent(typeof(UIDocument))]
    public sealed class MainMenuController : MonoBehaviour
    {
        enum Screen { Title, Main, Settings, Codex, Credits, Quit, Leaving }

        [SerializeField] MenuCameraRig cameraRig;
        [SerializeField] AudioSource music;
        [SerializeField] AudioSource ambience;
        [SerializeField] AudioSource effects;
        [SerializeField] AudioClip moveSound;
        [SerializeField] AudioClip selectSound;
        [SerializeField] AudioClip backSound;
        [SerializeField] string worldScene = "Westminster";
        [Tooltip("What New Game opens with. Leave it empty to go straight into the world.")]
        [SerializeField] string introScene = "TrainIntro";
        [SerializeField, Range(0f, 1f)] float musicLevel = 0.75f;
        [SerializeField, Range(0f, 1f)] float ambienceLevel = 0.5f;

        VisualElement root, fader;
        VisualElement portrait;
        Label prompt, loading, selectKey, backKey, personName, personRole, personText;
        readonly Dictionary<Screen, VisualElement> pages = new Dictionary<Screen, VisualElement>();
        readonly Dictionary<Screen, int> lastIndex = new Dictionary<Screen, int>();
        readonly List<VisualElement> rows = new List<VisualElement>();
        Screen screen;
        float fadeIn;
        bool usingGamepad, quietFocus;

        public void Configure(MenuCameraRig rig, AudioSource musicSource, AudioSource ambienceSource, AudioSource effectsSource,
                              AudioClip move, AudioClip select, AudioClip back)
        {
            cameraRig = rig;
            music = musicSource;
            ambience = ambienceSource;
            effects = effectsSource;
            moveSound = move;
            selectSound = select;
            backSound = back;
        }

        void OnEnable()
        {
            UnityEngine.Cursor.lockState = CursorLockMode.None;   // the game locks it
            UnityEngine.Cursor.visible = true;
            root = GetComponent<UIDocument>().rootVisualElement.Q("root");
            fader = root.Q("fader");
            fader.RemoveFromClassList("fader--clear");   // start black; clear by default so the editor view isn't
            prompt = root.Q<Label>("prompt");
            loading = root.Q<Label>("loading");
            selectKey = root.Q<Label>("select-key");
            backKey = root.Q<Label>("back-key");
            root.Q<Label>("version").text = $"v{Application.version}";

            pages[Screen.Main] = root.Q("main");
            pages[Screen.Settings] = root.Q("settings");
            pages[Screen.Codex] = root.Q("codex");
            pages[Screen.Credits] = root.Q("credits");
            pages[Screen.Quit] = root.Q("quit");
            BuildPages();

            root.RegisterCallback<NavigationMoveEvent>(OnMove, TrickleDown.TrickleDown);
            root.RegisterCallback<NavigationCancelEvent>(_ => Back(), TrickleDown.TrickleDown);
            root.RegisterCallback<FocusInEvent>(OnFocusIn);
            GameSettings.Changed += ApplyVolumes;

            music.volume = ambience.volume = 0f;
            music.Play();
            ambience.Play();
            Show(Screen.Title);
            root.schedule.Execute(() => fader.AddToClassList("fader--clear")).ExecuteLater(150);
            root.schedule.Execute(() => prompt.ToggleInClassList("prompt--dim")).Every(900);
        }

        void OnDisable() => GameSettings.Changed -= ApplyVolumes;

        void BuildPages()
        {
            var main = pages[Screen.Main];
            main.Clear();
            if (SaveGame.Exists) main.Add(Item("CONTINUE", () => StartCoroutine(Leave(worldScene))));
            main.Add(Item("NEW GAME", () => StartCoroutine(Leave(Application.CanStreamedLevelBeLoaded(introScene) ? introScene : worldScene))));
            main.Add(Item("SETTINGS", () => Show(Screen.Settings)));
            main.Add(Item("CODEX", () => Show(Screen.Codex)));
            main.Add(Item("CREDITS", () => Show(Screen.Credits)));
            main.Add(Item("QUIT", () => Show(Screen.Quit)));

            var quit = pages[Screen.Quit].Q("quit-items");
            quit.Clear();
            quit.Add(Item("STAY", Back, silent: true));
            quit.Add(Item("QUIT TO DESKTOP", Quit));

            BuildCodex(pages[Screen.Codex]);

            var credits = pages[Screen.Credits].Q("credits-items");
            credits.Clear();
            credits.Add(Item("BACK", Back, silent: true));

            var display = pages[Screen.Settings].Q("display-rows");
            display.Clear();
            display.Add(Row("Resolution", () => $"{GameSettings.Resolutions[GameSettings.ResolutionIndex].x} \u00D7 {GameSettings.Resolutions[GameSettings.ResolutionIndex].y}", GameSettings.StepResolution));
            display.Add(Row("Fullscreen", () => OnOff(GameSettings.Fullscreen), _ => GameSettings.ToggleFullscreen()));
            display.Add(Row("V-Sync", () => OnOff(GameSettings.VSync), _ => GameSettings.ToggleVSync()));
            display.Add(Row("Frame rate limit", FrameLimitText, GameSettings.StepFrameLimit));
            display.Add(Row("Graphics quality", () => QualitySettings.names[GameSettings.Quality], GameSettings.StepQuality));

            var audioRows = pages[Screen.Settings].Q("audio-rows");
            audioRows.Clear();
            audioRows.Add(Meter("Master volume", () => GameSettings.MasterVolume, GameSettings.StepMaster));
            audioRows.Add(Meter("Music", () => GameSettings.MusicVolume, GameSettings.StepMusic));
            audioRows.Add(Meter("Effects", () => GameSettings.EffectsVolume, GameSettings.StepEffects));

            var settingsItems = pages[Screen.Settings].Q("settings-items");
            settingsItems.Clear();
            settingsItems.Add(Item("BACK", Back, silent: true));
        }

        /// <summary>A list of people. Moving to a name shows that person.</summary>
        void BuildCodex(VisualElement page)
        {
            portrait = page.Q("portrait");
            personName = page.Q<Label>("person-name");
            personRole = page.Q<Label>("person-role");
            personText = page.Q<Label>("person-text");
            page.Q<Label>("disclaimer").text = Codex.Disclaimer;

            var list = page.Q("codex-items");
            list.Clear();
            foreach (Codex.Entry person in Codex.People)
            {
                MenuEntry entry = Item(person.Name.ToUpperInvariant(), () => Meet(person), silent: true);
                entry.RegisterCallback<FocusInEvent>(_ => Meet(person));
                list.Add(entry);
            }
            MenuEntry back = Item("BACK", Back, silent: true);
            back.AddToClassList("codex-back");
            list.Add(back);
            Meet(Codex.People[0]);
        }

        void Meet(Codex.Entry person)
        {
            foreach (Codex.Entry other in Codex.People) portrait.EnableInClassList("portrait--" + other.Key, other == person);
            personName.text = person.Name;
            personRole.text = person.Role;
            personText.text = person.Text;
        }

        MenuEntry Item(string text, Action action, bool silent = false) => new MenuEntry(text, () =>
        {
            if (screen == Screen.Leaving) return;
            if (!silent) Play(selectSound);
            action();
        });

        OptionRow Row(string text, Func<string> read, Action<int> step) => new OptionRow(text, read, by => { step(by); Play(moveSound); });
        OptionRow Meter(string text, Func<int> read, Action<int> step) => new OptionRow(text, read, by => { step(by); Play(moveSound); });
        static string OnOff(bool on) => on ? "On" : "Off";

        static string FrameLimitText()
        {
            int limit = GameSettings.FrameLimits[GameSettings.FrameLimitIndex];
            return limit == 0 ? "Unlimited" : $"{limit} fps";
        }

        void Update()
        {
            fadeIn = Mathf.MoveTowards(fadeIn, screen == Screen.Leaving ? 0f : 1f, Time.unscaledDeltaTime / (screen == Screen.Leaving ? 0.8f : 2.5f));
            ApplyVolumes();
            WatchDevice();

            if (screen == Screen.Title)
            {
                if (fadeIn > 0.25f && AnyPress())
                {
                    Play(selectSound);
                    Show(Screen.Main);
                }
                return;
            }

            // Clicking empty space drops focus. Put it back so keyboard and gamepad keep working.
            if (rows.Count > 0 && !rows.Contains(root.focusController?.focusedElement as VisualElement)) FocusRow(lastIndex[screen], true);
        }

        void Show(Screen next)
        {
            screen = next;
            bool panel = next == Screen.Settings || next == Screen.Codex || next == Screen.Credits;
            root.EnableInClassList("root--title", next == Screen.Title);
            root.EnableInClassList("root--panel", panel);
            root.EnableInClassList("root--codex", next == Screen.Codex);
            foreach (var page in pages) page.Value.EnableInClassList("page--open", page.Key == next);
            cameraRig.Show(next == Screen.Title ? MenuShot.Title : panel ? MenuShot.Panel : MenuShot.Main);

            rows.Clear();
            if (!pages.TryGetValue(next, out var open)) return;
            open.Query<VisualElement>().Where(e => e is MenuEntry || e is OptionRow).ToList(rows);
            if (next != Screen.Main || !lastIndex.ContainsKey(next)) lastIndex[next] = 0;
            FocusRow(lastIndex[next], true);
        }

        void Back()
        {
            if (screen == Screen.Title || screen == Screen.Leaving) return;
            if (screen == Screen.Main)
            {
                Play(selectSound);
                Show(Screen.Quit);
                return;
            }
            Play(backSound);
            Show(Screen.Main);
        }

        void OnMove(NavigationMoveEvent evt)
        {
            if (rows.Count > 0)
            {
                int index = lastIndex[screen];
                switch (evt.direction)
                {
                    case NavigationMoveEvent.Direction.Up:
                    case NavigationMoveEvent.Direction.Previous:
                        FocusRow((index + rows.Count - 1) % rows.Count, false);
                        break;
                    case NavigationMoveEvent.Direction.Down:
                    case NavigationMoveEvent.Direction.Next:
                        FocusRow((index + 1) % rows.Count, false);
                        break;
                    case NavigationMoveEvent.Direction.Left:
                        (rows[index] as OptionRow)?.Step(-1);
                        break;
                    case NavigationMoveEvent.Direction.Right:
                        (rows[index] as OptionRow)?.Step(1);
                        break;
                }
            }
            evt.StopPropagation();
            root.focusController.IgnoreEvent(evt);
        }

        void FocusRow(int index, bool quiet)
        {
            quietFocus = quiet;
            rows[index].Focus();
            quietFocus = false;
        }

        void OnFocusIn(FocusInEvent evt)
        {
            int index = rows.IndexOf(evt.target as VisualElement);
            if (index < 0) return;
            if (!quietFocus && lastIndex[screen] != index) Play(moveSound);
            lastIndex[screen] = index;
        }

        IEnumerator Leave(string scene)
        {
            screen = Screen.Leaving;
            rows.Clear();
            fader.RemoveFromClassList("fader--clear");
            yield return new WaitForSecondsRealtime(0.9f);
            loading.AddToClassList("loading--on");
            AsyncOperation load = SceneManager.LoadSceneAsync(scene);
            while (!load.isDone) yield return null;
        }

        static void Quit()
        {
#if UNITY_EDITOR
            UnityEditor.EditorApplication.isPlaying = false;
#else
            Application.Quit();
#endif
        }

        void Play(AudioClip clip)
        {
            if (clip) effects.PlayOneShot(clip);
        }

        void ApplyVolumes()
        {
            music.volume = musicLevel * GameSettings.MusicGain * fadeIn;
            ambience.volume = ambienceLevel * GameSettings.EffectsGain * fadeIn;
            effects.volume = GameSettings.EffectsGain;
        }

        /// <summary>Swap the on-screen button names to match whatever was touched last.</summary>
        void WatchDevice()
        {
            bool pad = usingGamepad;
            if (Gamepad.current != null && Gamepad.current.wasUpdatedThisFrame && GamepadPressed()) pad = true;
            if (Keyboard.current?.anyKey.wasPressedThisFrame == true || Mouse.current?.leftButton.wasPressedThisFrame == true) pad = false;
            if (pad == usingGamepad) return;
            usingGamepad = pad;
            selectKey.text = pad ? Gamepad.current.buttonSouth.displayName : "Enter";
            backKey.text = pad ? Gamepad.current.buttonEast.displayName : "Esc";
            prompt.text = pad ? "Press any button" : "Press any key";
        }

        static bool AnyPress() =>
            Keyboard.current?.anyKey.wasPressedThisFrame == true
            || Mouse.current?.leftButton.wasPressedThisFrame == true
            || GamepadPressed();

        static bool GamepadPressed()
        {
            if (Gamepad.current == null) return false;
            foreach (InputControl control in Gamepad.current.allControls)
                if (control is ButtonControl button && !button.synthetic && button.wasPressedThisFrame) return true;
            return false;
        }
    }
}
