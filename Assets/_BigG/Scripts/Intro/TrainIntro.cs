using UnityEngine;

namespace BigG
{
    /// <summary>
    /// The opening: Gareth on the train, on the phone to Josiah. Follows Intro/TrainIntro.json, which Tools/Audio/train_intro.py
    /// writes. OfficeScene comes next.
    /// </summary>
    public sealed class TrainIntro : StoryScene
    {
        [SerializeField] AudioClip buzz, lineDead, titleHit;
        [SerializeField] Renderer phoneScreen;
        [SerializeField] Material screenCalling, screenOff, screenEnded;
        [SerializeField] Light sun;
        [SerializeField] Transform scenery;
        [SerializeField] float sceneryLength = 240f;
        [SerializeField] float trainSpeed = 15f;

        float sunlight;
        int nextBuzz;
        bool hungUp, titled;

        public void ConfigureTrain(AudioClip buzzClip, AudioClip deadClip, AudioClip hitClip, Renderer screen, Material[] screens, Light light, Transform outside)
        {
            buzz = buzzClip;
            lineDead = deadClip;
            titleHit = hitClip;
            phoneScreen = screen;
            screenCalling = screens[0];
            screenOff = screens[1];
            screenEnded = screens[2];
            sun = light;
            scenery = outside;
        }

        protected override float Sway => 1f;
        protected override float Rattle => 1f;
        protected override float FadeTime => 0f;
        protected override float BackgroundGain => shot >= 0 && play.shots[shot].outside ? 1.6f : 1f;

        protected override void Awake()
        {
            base.Awake();
            sunlight = sun.intensity;
        }

        protected override void Begin() => phoneScreen.sharedMaterial = screenOff;

        protected override void Tick()
        {
            Phone();
            if (titled || time < play.fadeOut) return;
            titled = true;
            if (titleHit) effects.PlayOneShot(titleHit, scoreLevel);
        }

        protected override void EndTitles() => root.EnableInClassList("show-title", time > play.fadeOut + 0.15f && time < play.length - 0.7f);

        protected override void LateUpdate()
        {
            // The rails go by outside, and the light comes and goes with the buildings.
            scenery.localPosition = new Vector3(0f, 0f, -Mathf.Repeat(clock * trainSpeed, sceneryLength));
            float shade = Mathf.PerlinNoise(clock * 0.55f, 3.1f) * 0.75f + Mathf.PerlinNoise(clock * 2.3f, 9.4f) * 0.25f;
            sun.intensity = sunlight * Mathf.Lerp(0.3f, 1.15f, Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(0.3f, 0.62f, shade)));
            base.LateUpdate();
        }

        /// <summary>The voices that come with the game already sound like a phone call. Your own Josiah gets the same treatment here.</summary>
        protected override void Prepare(Performer who, bool ownVoice)
        {
            if (who.name != "JOSIAH") return;
            GameObject josiah = who.voice.gameObject;
            bool on = ownVoice;
            if (!josiah.TryGetComponent(out AudioHighPassFilter low))
            {
                if (!on) return;
                low = josiah.AddComponent<AudioHighPassFilter>();
                low.cutoffFrequency = 420f;
                var high = josiah.AddComponent<AudioLowPassFilter>();
                high.cutoffFrequency = 3200f;
                josiah.AddComponent<AudioDistortionFilter>().distortionLevel = 0.28f;
            }
            low.enabled = on;
            josiah.GetComponent<AudioLowPassFilter>().enabled = on;
            josiah.GetComponent<AudioDistortionFilter>().enabled = on;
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
    }
}
