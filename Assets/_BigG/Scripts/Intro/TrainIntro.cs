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
    /// The opening: Gareth on the train, on the phone to Josiah. Everything follows the times in Intro/TrainIntro.json,
    /// which Tools/Audio/train_intro.py writes. When it ends, or is skipped, the game loads.
    /// To use other voices, put them in Intro/Resources/MyVoices as 01 to 15. The scene stretches to fit how long they are,
    /// and Gareth's lips follow them.
    /// </summary>
    [RequireComponent(typeof(UIDocument))]
    public sealed class TrainIntro : MonoBehaviour
    {
        [Serializable]
        sealed class Script
        {
            public float answer, hangUp, fadeOut, length;
            public float[] buzzes;
            public Level[] score;
            public Line[] lines;
            public Shot[] shots;
        }

        [Serializable]
        sealed class Line
        {
            public string speaker, text;
            public float start, end;
        }

        [Serializable]
        sealed class Level
        {
            public float time, level;
        }

        [Serializable]
        sealed class Shot
        {
            public float start, lens;
            public Vector3 from, to, look, focus;
            public bool outside;
        }

        [SerializeField] TextAsset script;
        [SerializeField] AudioClip[] voices;
        [SerializeField] AudioClip buzz, lineDead, titleHit;
        [SerializeField] AudioSource train, score, gareth, josiah, effects;
        [SerializeField] Camera view;
        [SerializeField] Volume volume;
        [SerializeField] Animator actor;
        [SerializeField] SkinnedMeshRenderer[] face;      // his skin, the inside of his mouth, his teeth
        [SerializeField] Renderer phoneScreen;
        [SerializeField] Material screenCalling, screenOff, screenEnded;
        [SerializeField] Light sun;
        [SerializeField] Transform scenery;
        [SerializeField] float sceneryLength = 240f;
        [SerializeField] float trainSpeed = 15f;
        [SerializeField] string nextScene = "Westminster";
        [SerializeField, Range(0f, 1f)] float trainLevel = 0.42f;
        [SerializeField, Range(0f, 1f)] float scoreLevel = 0.7f;

        static readonly int CallState = Animator.StringToHash("Call");

        /// <summary>One line as it will be spoken, by the voice that is actually there.</summary>
        struct Take
        {
            public AudioClip clip;
            public LipSync lips;
            public float from, length, volume;
            public bool own;
        }

        const string OwnVoices = "MyVoices/";

        readonly float[] mouth = new float[LipSync.Shapes.Length];
        readonly float[] mouthTarget = new float[LipSync.Shapes.Length];
        Take[] takes;
        int[][] shapes;
        Script play;
        VisualElement root, fader;
        Label speaker, words, skip;
        DepthOfField focus;
        float time, clock, skipUntil, sunlight, trainVolume, callLength = 1f;
        int nextLine, nextBuzz, shot = -1, speaking = -1, shownLine = -1;
        bool hungUp, titled, leaving;

        public void Configure(TextAsset text, AudioClip[] lines, AudioClip buzzClip, AudioClip deadClip, AudioClip hitClip, AudioSource[] sources, Camera lens, Volume post,
                              Animator animator, SkinnedMeshRenderer[] body, Renderer screen, Material[] screens, Light light, Transform outside)
        {
            script = text;
            voices = lines;
            buzz = buzzClip;
            lineDead = deadClip;
            titleHit = hitClip;
            train = sources[0];
            score = sources[1];
            gareth = sources[2];
            josiah = sources[3];
            effects = sources[4];
            view = lens;
            volume = post;
            actor = animator;
            face = body;
            phoneScreen = screen;
            screenCalling = screens[0];
            screenOff = screens[1];
            screenEnded = screens[2];
            sun = light;
            scenery = outside;
        }

        void Awake()
        {
            play = JsonUtility.FromJson<Script>(script.text);
            FindShapes();
            Rehearse();
            volume.profile.TryGet(out focus);     // a copy, so the asset on disk is left alone
            sunlight = sun.intensity;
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
            phoneScreen.sharedMaterial = screenOff;
            train.volume = 0f;
            train.Play();
            score.volume = 0f;
            score.Play();
            actor.speed = 0f;                     // Act() moves it along, so he stays in time with the words
            callLength = Mathf.Max(1f, actor.runtimeAnimatorController.animationClips[0].length);
            Act();
            Frame();
        }

        void Update()
        {
            if (leaving) return;
            float step = Mathf.Min(Time.deltaTime, 0.1f);
            clock += step;                        // the train and the camera shake keep real time
            time += step * Pace();                // the scene waits for the voices

            Act();
            Speak();
            Phone();
            Frame();
            Titles();
            Skip();
            if (time >= play.length) StartCoroutine(Leave());
        }

        void LateUpdate()
        {
            // The rails go by outside, and the light comes and goes with the buildings.
            scenery.localPosition = new Vector3(0f, 0f, -Mathf.Repeat(clock * trainSpeed, sceneryLength));
            float shade = Mathf.PerlinNoise(clock * 0.55f, 3.1f) * 0.75f + Mathf.PerlinNoise(clock * 2.3f, 9.4f) * 0.25f;
            sun.intensity = sunlight * Mathf.Lerp(0.3f, 1.15f, Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(0.3f, 0.62f, shade)));

            Mouth();
        }

        // ------------------------------------------------------------------ voices

        bool Gareths(int line) => play.lines[line].speaker == "GARETH";

        /// <summary>Finds a voice for each line and works out, before the scene starts, how long it is and what his lips do.</summary>
        void Rehearse()
        {
            takes = new Take[play.lines.Length];
            for (int i = 0; i < takes.Length; i++)
            {
                Line line = play.lines[i];
                AudioClip own = Resources.Load<AudioClip>(OwnVoices + (i + 1).ToString("00"));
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

        /// <summary>The voices that come with the game already sound like a phone call. Your own Josiah gets the same treatment here.</summary>
        void PhoneLine(bool on)
        {
            if (!josiah.TryGetComponent(out AudioHighPassFilter low))
            {
                if (!on) return;
                low = josiah.gameObject.AddComponent<AudioHighPassFilter>();
                low.cutoffFrequency = 420f;
                var high = josiah.gameObject.AddComponent<AudioLowPassFilter>();
                high.cutoffFrequency = 3200f;
                josiah.gameObject.AddComponent<AudioDistortionFilter>().distortionLevel = 0.28f;
            }
            low.enabled = on;
            josiah.GetComponent<AudioLowPassFilter>().enabled = on;
            josiah.GetComponent<AudioDistortionFilter>().enabled = on;
        }

        void FindShapes()
        {
            shapes = new int[face.Length][];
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
        }

        void Mouth()
        {
            Array.Clear(mouthTarget, 0, mouthTarget.Length);
            if (speaking >= 0 && Gareths(speaking) && gareth.isPlaying && takes[speaking].lips != null) takes[speaking].lips.Evaluate(gareth.time, mouthTarget);
            float follow = 1f - Mathf.Exp(-Time.deltaTime * 40f);
            for (int i = 0; i < mouth.Length; i++)
            {
                mouth[i] = Mathf.Lerp(mouth[i], mouthTarget[i], follow);
                for (int f = 0; f < face.Length; f++)
                    if (shapes[f][i] >= 0) face[f].SetBlendShapeWeight(shapes[f][i], mouth[i] * 100f);
            }
        }

        float ScoreLevel()
        {
            Level[] levels = play.score;
            for (int i = 1; i < levels.Length; i++)
                if (time < levels[i].time) return Mathf.Lerp(levels[i - 1].level, levels[i].level, Mathf.InverseLerp(levels[i - 1].time, levels[i].time, time));
            return 0f;
        }

        void Act() => actor.Play(CallState, 0, Mathf.Clamp(time / callLength, 0f, 0.9999f));

        // ------------------------------------------------------------------ sound

        void Speak()
        {
            float effectsGain = GameSettings.EffectsGain;
            effects.volume = effectsGain;
            gareth.volume = effectsGain * (speaking >= 0 && Gareths(speaking) ? takes[speaking].volume : 1f);
            josiah.volume = effectsGain * (speaking >= 0 && !Gareths(speaking) ? takes[speaking].volume : 1f);
            bool outside = shot >= 0 && play.shots[shot].outside;
            float level = time > play.fadeOut ? Mathf.Clamp01(1f - (time - play.fadeOut) / 1.2f) : Mathf.Clamp01(time / 1.5f);
            trainVolume = Mathf.MoveTowards(trainVolume, trainLevel * (outside ? 1.6f : 1f) * level, Time.deltaTime * 2.5f);
            train.volume = Mathf.Min(1f, trainVolume * effectsGain);
            score.volume = scoreLevel * GameSettings.MusicGain * ScoreLevel();
            if (!titled && time >= play.fadeOut)
            {
                titled = true;
                if (titleHit) effects.PlayOneShot(titleHit, scoreLevel);
            }

            if (nextLine < play.lines.Length && time >= play.lines[nextLine].start)
            {
                speaking = nextLine;
                Take take = takes[nextLine];
                if (take.clip)
                {
                    AudioSource source = Gareths(nextLine) ? gareth : josiah;
                    if (!Gareths(nextLine)) PhoneLine(take.own);
                    source.volume = effectsGain * take.volume;
                    source.clip = take.clip;
                    source.time = take.from;
                    source.Play();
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
            speaker.text = play.lines[showing].speaker;
            speaker.EnableInClassList("speaker--far", play.lines[showing].speaker != "GARETH");
            words.text = play.lines[showing].text;
        }

        void Phone()
        {
            if (nextBuzz < play.buzzes.Length && time >= play.buzzes[nextBuzz])
            {
                phoneScreen.sharedMaterial = screenCalling;
                if (buzz) effects.PlayOneShot(buzz);
                nextBuzz++;
            }
            if (time >= play.answer && time < play.hangUp && phoneScreen.sharedMaterial != screenOff) phoneScreen.sharedMaterial = screenOff;
            if (!hungUp && time >= play.hangUp)
            {
                hungUp = true;
                phoneScreen.sharedMaterial = screenEnded;
                if (lineDead) effects.PlayOneShot(lineDead);
            }
        }

        // ------------------------------------------------------------------ picture

        void Frame()
        {
            while (shot + 1 < play.shots.Length && time >= play.shots[shot + 1].start) shot++;
            if (shot < 0) shot = 0;
            Shot now = play.shots[shot];
            float end = shot + 1 < play.shots.Length ? play.shots[shot + 1].start : play.fadeOut;
            float t = Mathf.Clamp01((time - now.start) / Mathf.Max(0.1f, end - now.start));

            // A hand-held camera on a moving train: a slow sway and a little rattle, less of both on long lenses.
            float ease = 36f / now.lens;
            Vector3 sway = new Vector3(Noise(0.45f, 1f), Noise(0.6f, 5f), 0f) * 0.010f + new Vector3(Noise(7f, 11f), Noise(9f, 17f), 0f) * 0.0011f;
            Vector3 position = Vector3.Lerp(now.from, now.to, t) + sway * ease;
            Quaternion rotation = Quaternion.LookRotation(now.look - position) * Quaternion.Euler(Noise(0.5f, 23f) * 0.35f * ease, Noise(0.4f, 31f) * 0.35f * ease, Noise(0.35f, 41f) * 0.5f * ease);
            view.transform.SetPositionAndRotation(position, rotation);
            view.fieldOfView = 2f * Mathf.Atan(12f / now.lens) * Mathf.Rad2Deg;     // a full-frame lens
            if (focus == null) return;
            focus.focusDistance.Override(Vector3.Distance(position, now.focus));
            focus.focalLength.Override(now.lens);
        }

        float Noise(float speed, float seed) => Mathf.PerlinNoise(clock * speed, seed) * 2f - 1f;

        void Titles()
        {
            root.EnableInClassList("show-date", time > 1.1f && time < 4.3f);
            bool ending = time >= play.fadeOut;
            root.EnableInClassList("show-title", ending && time > play.fadeOut + 0.15f && time < play.length - 0.7f);
            fader.style.opacity = ending ? 1f : 1f - Mathf.Clamp01((time - 0.3f) / 1.4f);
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
            AudioSource[] all = { train, score, gareth, josiah, effects };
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
            root.Q("loading").AddToClassList("loading--on");
            yield return null;
            AsyncOperation load = SceneManager.LoadSceneAsync(nextScene);
            while (load != null && !load.isDone) yield return null;
        }
    }
}
