using System;
using System.Collections;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.Controls;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.SceneManagement;
using UnityEngine.UIElements;

namespace BigG
{
    /// <summary>
    /// A scene that plays by itself: people talking, camera shots, subtitles, music, and a way to skip. Everything follows the
    /// times in a JSON file that Tools/Audio writes. TrainIntro and OfficeScene add what is special to each.
    /// To use other voices, put them in Intro/Resources/MyVoices under the line's number. The scene stretches to fit how long
    /// they are, and the lips follow them.
    /// </summary>
    [RequireComponent(typeof(UIDocument))]
    public abstract class StoryScene : MonoBehaviour
    {
        /// <summary>Someone who speaks. A voice on the phone has no body or face.</summary>
        [Serializable]
        public sealed class Performer
        {
            public string name;
            public AudioSource voice;
            public Animator body;
            public string clip;                       // the one long clip that acts the whole scene
            public SkinnedMeshRenderer[] face;        // skin, the inside of the mouth, teeth
            [NonSerialized] public int[][] shapes;
            [NonSerialized] public float[] mouth, target;
            [NonSerialized] public float length;
            [NonSerialized] public int state;
        }

        [Serializable]
        protected sealed class Script
        {
            public float answer, hangUp, door, fadeOut, length;
            public float[] buzzes;
            public Level[] score;
            public Line[] lines;
            public Shot[] shots;
        }

        [Serializable]
        protected sealed class Line
        {
            public string speaker, text;
            public float start, end;
        }

        [Serializable]
        protected sealed class Level
        {
            public float time, level;
        }

        [Serializable]
        protected sealed class Shot
        {
            public float start, lens;
            public Vector3 from, to, look, focus;
            public bool outside;
        }

        /// <summary>One line as it will be spoken, by the voice that is actually there.</summary>
        protected struct Take
        {
            public AudioClip clip;
            public LipSync lips;
            public float from, length, volume;
            public bool own;
        }

        [SerializeField] TextAsset script;
        [SerializeField] AudioClip[] voices;
        [Tooltip("The number of the first line, for voices in MyVoices.")]
        [SerializeField] int firstVoice = 1;
        [SerializeField] Performer[] cast;
        [SerializeField] protected AudioSource background, score, effects;
        [SerializeField] Camera view;
        [SerializeField] Volume volume;
        [SerializeField] string nextScene = "Westminster";
        [SerializeField] string worldScene = "Westminster";
        [SerializeField, Range(0f, 1f)] protected float backgroundLevel = 0.42f;
        [SerializeField, Range(0f, 1f)] protected float scoreLevel = 0.7f;

        const string OwnVoices = "MyVoices/";

        protected Script play;
        protected VisualElement root;
        protected float time, clock;                  // time waits for the voices; clock doesn't
        protected int shot = -1;
        Take[] takes;
        VisualElement fader;
        Label speaker, words, skip;
        DepthOfField focus;
        float skipUntil, backgroundVolume;
        int nextLine, speaking = -1, shownLine = -1;
        bool leaving;

        public void Configure(TextAsset text, AudioClip[] lines, int firstNumber, Performer[] people, AudioSource backgroundSource, AudioSource scoreSource,
                              AudioSource effectsSource, Camera lens, Volume post, string next)
        {
            script = text;
            voices = lines;
            firstVoice = firstNumber;
            cast = people;
            background = backgroundSource;
            score = scoreSource;
            effects = effectsSource;
            view = lens;
            volume = post;
            nextScene = next;
        }

        /// <summary>How unsteady the camera is: 1 is hand-held, 0 is on a tripod.</summary>
        protected virtual float Sway => 0.35f;
        /// <summary>The shake of something moving, on top of that.</summary>
        protected virtual float Rattle => 0f;
        /// <summary>How long the last fade takes. 0 cuts to black.</summary>
        protected virtual float FadeTime => 1.2f;
        protected virtual float BackgroundGain => 1f;
        /// <summary>Called when a line starts, before its voice plays.</summary>
        protected virtual void Prepare(Performer who, bool ownVoice) { }
        protected virtual void Begin() { }
        protected virtual void Tick() { }
        protected virtual void EndTitles() { }

        protected virtual void Awake()
        {
            play = JsonUtility.FromJson<Script>(script.text);
            foreach (Performer who in cast)
            {
                who.face ??= new SkinnedMeshRenderer[0];
                who.shapes = FindShapes(who.face);
                who.mouth = new float[LipSync.Shapes.Length];
                who.target = new float[LipSync.Shapes.Length];
            }
            Rehearse();
            volume.profile.TryGet(out focus);     // a copy, so the asset on disk is left alone
            Time.timeScale = 1f;                  // in case a paused game was left for the menu
            AudioListener.pause = false;
        }

        void OnEnable()
        {
            UnityEngine.Cursor.lockState = CursorLockMode.Locked;
            UnityEngine.Cursor.visible = false;
            root = GetComponent<UIDocument>().rootVisualElement.Q("root");
            fader = root.Q("fader");
            speaker = root.Q<Label>("speaker");
            words = root.Q<Label>("words");
            skip = root.Q<Label>("skip");
        }

        void Start()
        {
            fader.style.opacity = 1f;
            background.volume = 0f;
            background.Play();
            score.volume = 0f;
            score.Play();
            foreach (Performer who in cast)
            {
                if (!who.body) continue;
                who.body.speed = 0f;              // Act() moves them along, so they stay in time with the words
                who.state = Animator.StringToHash(who.clip);
                who.length = Mathf.Max(1f, who.body.runtimeAnimatorController.animationClips[0].length);
            }
            Begin();
            Act();
            Frame();
        }

        void Update()
        {
            if (leaving) return;
            float step = Mathf.Min(Time.deltaTime, 0.1f);
            clock += step;
            time += step * Pace();

            Act();
            Speak();
            Tick();
            Frame();
            Titles();
            Skip();
            if (time >= play.length) StartCoroutine(Leave());
        }

        protected virtual void LateUpdate() => Mouths();

        // ------------------------------------------------------------------ voices

        Performer Who(int line)
        {
            foreach (Performer who in cast)
                if (who.name == play.lines[line].speaker) return who;
            return cast[0];
        }

        /// <summary>Finds a voice for each line and works out, before the scene starts, how long it is and what his lips do.</summary>
        void Rehearse()
        {
            takes = new Take[play.lines.Length];
            for (int i = 0; i < takes.Length; i++)
            {
                Line line = play.lines[i];
                AudioClip own = Resources.Load<AudioClip>(OwnVoices + (firstVoice + i).ToString("00"));
                var take = new Take { clip = own ? own : i < voices.Length ? voices[i] : null, own = own, length = line.end - line.start, volume = 1f };
                if (take.clip && Listen(take.clip, out float[] samples))
                {
                    var lips = new LipSync(line.text, samples, take.clip.channels, take.clip.frequency);
                    if (lips.End > lips.Start)
                    {
                        take.lips = lips;
                        if (own)
                        {
                            take.from = Mathf.Max(0f, lips.Start - 0.04f);          // skip the silence at either end
                            take.length = lips.End - take.from + 0.08f;
                            take.volume = Mathf.Clamp(0.125f / Mathf.Max(0.001f, lips.Loudness), 0.1f, 1f);
                        }
                    }
                }
                else if (own) take.length = own.length;
                takes[i] = take;
            }
        }

        static bool Listen(AudioClip clip, out float[] samples)
        {
            samples = new float[clip.samples * clip.channels];
            if (clip.loadState != AudioDataLoadState.Loaded) clip.LoadAudioData();
            return samples.Length > 0 && clip.loadType == AudioClipLoadType.DecompressOnLoad && clip.GetData(samples, 0);
        }

        /// <summary>While a line is spoken the scene runs faster or slower, so that it and the voice finish together.</summary>
        float Pace()
        {
            if (speaking < 0) return 1f;
            Line line = play.lines[speaking];
            return time < line.end ? (line.end - line.start) / Mathf.Max(0.2f, takes[speaking].length) : 1f;
        }

        static int[][] FindShapes(SkinnedMeshRenderer[] face)
        {
            var shapes = new int[face.Length][];
            for (int f = 0; f < face.Length; f++)
            {
                shapes[f] = new int[LipSync.Shapes.Length];
                Mesh mesh = face[f] ? face[f].sharedMesh : null;
                for (int i = 0; i < shapes[f].Length; i++)
                {
                    shapes[f][i] = -1;
                    for (int k = 0; mesh && k < mesh.blendShapeCount; k++)
                        if (mesh.GetBlendShapeName(k).EndsWith(LipSync.Shapes[i])) shapes[f][i] = k;
                }
            }
            return shapes;
        }

        void Mouths()
        {
            float follow = 1f - Mathf.Exp(-Time.deltaTime * 40f);
            Performer talking = speaking >= 0 ? Who(speaking) : null;
            foreach (Performer who in cast)
            {
                if (who.face.Length == 0) continue;
                Array.Clear(who.target, 0, who.target.Length);
                if (who == talking && who.voice.isPlaying && takes[speaking].lips != null) takes[speaking].lips.Evaluate(who.voice.time, who.target);
                for (int i = 0; i < who.mouth.Length; i++)
                {
                    who.mouth[i] = Mathf.Lerp(who.mouth[i], who.target[i], follow);
                    for (int f = 0; f < who.face.Length; f++)
                        if (who.shapes[f][i] >= 0) who.face[f].SetBlendShapeWeight(who.shapes[f][i], who.mouth[i] * 100f);
                }
            }
        }

        void Act()
        {
            foreach (Performer who in cast)
                if (who.body) who.body.Play(who.state, 0, Mathf.Clamp(time / who.length, 0f, 0.9999f));
        }

        // ------------------------------------------------------------------ sound

        float ScoreLevel()
        {
            Level[] levels = play.score;
            for (int i = 1; i < levels.Length; i++)
                if (time < levels[i].time) return Mathf.Lerp(levels[i - 1].level, levels[i].level, Mathf.InverseLerp(levels[i - 1].time, levels[i].time, time));
            return 0f;
        }

        void Speak()
        {
            float effectsGain = GameSettings.EffectsGain;
            effects.volume = effectsGain;
            Performer talking = speaking >= 0 ? Who(speaking) : null;
            foreach (Performer who in cast) who.voice.volume = effectsGain * (who == talking ? takes[speaking].volume : 1f);
            float level = time > play.fadeOut ? Mathf.Clamp01(1f - (time - play.fadeOut) / 1.2f) : Mathf.Clamp01(time / 1.5f);
            backgroundVolume = Mathf.MoveTowards(backgroundVolume, backgroundLevel * BackgroundGain * level, Time.deltaTime * 2.5f);
            background.volume = Mathf.Min(1f, backgroundVolume * effectsGain);
            score.volume = scoreLevel * GameSettings.MusicGain * ScoreLevel();

            if (nextLine < play.lines.Length && time >= play.lines[nextLine].start)
            {
                speaking = nextLine;
                Take take = takes[nextLine];
                if (take.clip)
                {
                    Performer who = Who(nextLine);
                    Prepare(who, take.own);
                    who.voice.volume = effectsGain * take.volume;
                    who.voice.clip = take.clip;
                    who.voice.time = take.from;
                    who.voice.Play();
                }
                nextLine++;
            }

            int showing = -1;
            for (int i = 0; i < nextLine; i++)
                if (time < play.lines[i].end + 0.35f) showing = i;
            if (showing == shownLine) return;
            shownLine = showing;
            bool on = showing >= 0;
            speaker.EnableInClassList("subtitle--on", on);
            words.EnableInClassList("subtitle--on", on);
            if (!on) return;
            foreach (Performer who in cast) speaker.EnableInClassList("speaker--" + who.name.ToLowerInvariant(), who.name == play.lines[showing].speaker);
            speaker.text = play.lines[showing].speaker;
            words.text = play.lines[showing].text;
        }

        // ------------------------------------------------------------------ picture

        void Frame()
        {
            while (shot + 1 < play.shots.Length && time >= play.shots[shot + 1].start) shot++;
            if (shot < 0) shot = 0;
            Shot now = play.shots[shot];
            float end = shot + 1 < play.shots.Length ? play.shots[shot + 1].start : play.fadeOut;
            float t = Mathf.Clamp01((time - now.start) / Mathf.Max(0.1f, end - now.start));

            // A slow sway, and a little rattle if something is moving. Less of both on long lenses.
            float ease = 36f / now.lens;
            Vector3 sway = new Vector3(Noise(0.45f, 1f), Noise(0.6f, 5f), 0f) * (0.010f * Sway) + new Vector3(Noise(7f, 11f), Noise(9f, 17f), 0f) * (0.0011f * Rattle);
            Vector3 position = Vector3.Lerp(now.from, now.to, t) + sway * ease;
            Vector3 turn = new Vector3(Noise(0.5f, 23f) * 0.35f, Noise(0.4f, 31f) * 0.35f, Noise(0.35f, 41f) * 0.5f) * (ease * Sway);
            view.transform.SetPositionAndRotation(position, Quaternion.LookRotation(now.look - position) * Quaternion.Euler(turn));
            view.fieldOfView = 2f * Mathf.Atan(12f / now.lens) * Mathf.Rad2Deg;     // a full-frame lens
            if (focus == null) return;
            focus.focusDistance.Override(Vector3.Distance(position, now.focus));
            focus.focalLength.Override(now.lens);
        }

        float Noise(float speed, float seed) => Mathf.PerlinNoise(clock * speed, seed) * 2f - 1f;

        void Titles()
        {
            root.EnableInClassList("show-date", time > 1.1f && time < 4.3f);
            float opening = 1f - Mathf.Clamp01((time - 0.3f) / 1.4f);
            float closing = time < play.fadeOut ? 0f : FadeTime <= 0f ? 1f : Mathf.Clamp01((time - play.fadeOut) / FadeTime);
            fader.style.opacity = Mathf.Max(opening, closing);
            EndTitles();
        }

        // ------------------------------------------------------------------ leaving

        void Skip()
        {
            bool shown = Time.unscaledTime < skipUntil;
            skip.EnableInClassList("skip--on", shown);
            if (time < 0.6f || !AnyPress(out bool pad)) return;
            if (shown)
            {
                StartCoroutine(Leave());
                return;
            }
            skip.text = pad ? "Press again to skip" : "Press any key again to skip";
            skipUntil = Time.unscaledTime + 3f;
        }

        static bool AnyPress(out bool pad)
        {
            pad = false;
            if (Keyboard.current?.anyKey.wasPressedThisFrame == true || Mouse.current?.leftButton.wasPressedThisFrame == true) return true;
            if (Gamepad.current == null) return false;
            foreach (InputControl control in Gamepad.current.allControls)
                if (control is ButtonControl button && !button.synthetic && button.wasPressedThisFrame) return pad = true;
            return false;
        }

        IEnumerator Leave()
        {
            leaving = true;
            skip.RemoveFromClassList("skip--on");
            root.RemoveFromClassList("show-title");
            root.RemoveFromClassList("show-date");
            speaker.RemoveFromClassList("subtitle--on");
            words.RemoveFromClassList("subtitle--on");
            float from = fader.resolvedStyle.opacity;
            AudioSource[] all = GetComponentsInChildren<AudioSource>();
            var start = new float[all.Length];
            for (int i = 0; i < all.Length; i++) start[i] = all[i].volume;
            for (float t = 0f; t < 1f; t += Time.unscaledDeltaTime / 0.6f)
            {
                fader.style.opacity = Mathf.Lerp(from, 1f, t);
                for (int i = 0; i < all.Length; i++) all[i].volume = start[i] * (1f - t);
                yield return null;
            }
            fader.style.opacity = 1f;
            foreach (AudioSource source in all) source.Stop();
            string next = Application.CanStreamedLevelBeLoaded(nextScene) ? nextScene : worldScene;
            if (next == worldScene) root.Q("loading").AddToClassList("loading--on");     // the city takes a while; another scene doesn't
            yield return null;
            AsyncOperation load = SceneManager.LoadSceneAsync(next);
            while (load != null && !load.isDone) yield return null;
        }
    }
}
