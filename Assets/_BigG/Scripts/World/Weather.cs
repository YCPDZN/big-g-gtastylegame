using System;
using UnityEngine;

namespace BigG
{
    /// <summary>London weather: spells of rain and dry, and streets that take a while to dry off afterwards.</summary>
    [DefaultExecutionOrder(-60)]
    public sealed class Weather : MonoBehaviour
    {
        static readonly int SmoothnessId = Shader.PropertyToID("_Smoothness");

        /// <summary>How hard it's raining, 0 to 1.</summary>
        public static float Rain { get; private set; } = 1f;
        /// <summary>How wet the ground is, 0 to 1.</summary>
        public static float Wetness { get; private set; } = 1f;
        /// <summary>How much of the sunlight gets through the cloud.</summary>
        public static float SunShare => Mathf.Lerp(1f, 0.25f, Mathf.Max(Rain, cloud));

        static float cloud;

        [SerializeField] ParticleSystem rain;
        [SerializeField] Material[] surfaces = Array.Empty<Material>();
        [SerializeField, Range(0f, 1f)] float drySmoothness = 0.42f;
        [SerializeField] bool startWet = true;

        float[] wetSmoothness;
        float target, spell, rate;

        public void Configure(ParticleSystem rainfall, Material[] wetSurfaces)
        {
            rain = rainfall;
            surfaces = wetSurfaces;
        }

        void Awake()
        {
            wetSmoothness = Array.ConvertAll(surfaces, m => m.GetFloat(SmoothnessId));
            Rain = Wetness = target = startWet ? 1f : 0f;
            cloud = Rain;
            spell = UnityEngine.Random.Range(150f, 300f);
            if (rain) rate = rain.emission.rateOverTime.constant;
            Apply();
        }

        public void Save(SaveData data) => (data.rain, data.wetness, data.rainTarget, data.rainSpell) = (Rain, Wetness, target, spell);

        public void Load(SaveData data)
        {
            Rain = Mathf.Clamp01(data.rain);
            Wetness = Mathf.Clamp01(data.wetness);
            target = Mathf.Clamp01(data.rainTarget);
            spell = data.rainSpell;
            cloud = target > 0f ? 1f : 0.35f;
            Apply();
        }

        void OnDestroy()
        {
            for (int i = 0; i < surfaces.Length; i++) surfaces[i].SetFloat(SmoothnessId, wetSmoothness[i]);
        }

        void Update()
        {
            float dt = Time.deltaTime;
            spell -= dt;
            if (spell <= 0f)
            {
                // Dry spells run a bit longer than wet ones. This is London, not the desert.
                target = target > 0.5f ? 0f : UnityEngine.Random.Range(0.5f, 1f);
                spell = target > 0f ? UnityEngine.Random.Range(160f, 320f) : UnityEngine.Random.Range(200f, 420f);
            }
            Rain = Mathf.MoveTowards(Rain, target, dt / 25f);
            cloud = Mathf.MoveTowards(cloud, target > 0f ? 1f : 0.35f, dt / 40f);
            Wetness = Rain > Wetness ? Mathf.MoveTowards(Wetness, Rain, dt / 40f) : Mathf.MoveTowards(Wetness, Rain, dt / 150f);
            Apply();
        }

        void Apply()
        {
            if (rain)
            {
                ParticleSystem.EmissionModule emission = rain.emission;
                emission.rateOverTime = rate * Rain;
            }
            for (int i = 0; i < surfaces.Length; i++) surfaces[i].SetFloat(SmoothnessId, Mathf.Lerp(wetSmoothness[i] * drySmoothness, wetSmoothness[i], Wetness));
        }
    }
}
