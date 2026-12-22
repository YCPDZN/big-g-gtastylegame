using System;
using UnityEngine;
using UnityEngine.Rendering;

namespace BigG
{
    /// <summary>
    /// A day in London, compressed into half an hour: the sun crosses the sky, the light goes from grey
    /// noon to orange evening to sodium night, windows and lamps come on, and the fog closes in.
    /// </summary>
    [DefaultExecutionOrder(-50)]
    public sealed class DayNight : MonoBehaviour
    {
        static readonly int EmissionColourId = Shader.PropertyToID("_EmissionColor");
        static readonly int BackdropEmissionId = Shader.PropertyToID("_Emission");
        static readonly int ColourId = Shader.PropertyToID("_Color");
        static readonly int ExposureId = Shader.PropertyToID("_Exposure");
        static readonly int BaseColourId = Shader.PropertyToID("_BaseColor");
        static readonly int DeepColourId = Shader.PropertyToID("_DeepColor");
        static readonly int HazeId = Shader.PropertyToID("_HazeColor");

        /// <summary>0 in daylight, 1 at night.</summary>
        public static float Darkness { get; private set; } = 1f;
        public static float Hour { get; private set; } = 21f;

        [SerializeField, Range(0f, 24f)] float hour = 19.6f;
        [SerializeField] float minutesPerDay = 30f;
        [Tooltip("Compass heading the sunlight travels at noon. 0 is due north, with the sun in the south, as in Westminster.")]
        [SerializeField] float noonHeading = 160f;
        [Tooltip("Optional: the river, which goes from near black at night to silty brown by day.")]
        [SerializeField] Material river;
        [SerializeField] Color riverByDay = new Color(.30f, .29f, .24f);
        [SerializeField] Light sun;
        [SerializeField] Light moon;
        [SerializeField] Material daySky;
        [SerializeField] Material nightSky;
        [Tooltip("Lit materials whose emission is windows or signs: dim by day.")]
        [SerializeField] Material[] windows = Array.Empty<Material>();
        [Tooltip("Backdrop-shader lamps and lanterns: off by day.")]
        [SerializeField] Material[] lamps = Array.Empty<Material>();
        [SerializeField] Material halo;
        [Tooltip("Hand-placed lights that should only shine at night.")]
        [SerializeField] Light[] nightLights = Array.Empty<Light>();
        [Tooltip("Backdrop-shader scenery: dark silhouettes at night, hazy grey by day.")]
        [SerializeField] Material[] backdrops = Array.Empty<Material>();
        [SerializeField] Color dayFacade = new Color(.36f, .38f, .42f);
        [SerializeField] ReflectionProbe[] probes = Array.Empty<ReflectionProbe>();

        [Serializable]
        struct Look
        {
            public float hour;
            public Color sun, sky, equator, ground, fog;
            public float sunIntensity, fogDensity;
        }

        // Key moments of the day; everything in between is blended.
        static readonly Look[] Day =
        {
            Key(0f, Rgb(.25f, .32f, .5f), 0f, Rgb(.050f, .060f, .085f), Rgb(.055f, .050f, .048f), Rgb(.015f, .015f, .016f), Rgb(.035f, .040f, .055f), .0026f),
            Key(5.2f, Rgb(.4f, .4f, .55f), 0f, Rgb(.060f, .070f, .100f), Rgb(.060f, .055f, .055f), Rgb(.016f, .016f, .017f), Rgb(.050f, .055f, .070f), .0026f),
            Key(6.4f, Rgb(1f, .55f, .3f), .6f, Rgb(.25f, .27f, .36f), Rgb(.30f, .24f, .22f), Rgb(.06f, .055f, .05f), Rgb(.42f, .36f, .36f), .0022f),
            Key(8.5f, Rgb(1f, .86f, .7f), 1.4f, Rgb(.42f, .48f, .58f), Rgb(.38f, .38f, .38f), Rgb(.10f, .095f, .09f), Rgb(.55f, .58f, .62f), .0014f),
            Key(13f, Rgb(1f, .96f, .9f), 1.75f, Rgb(.48f, .54f, .64f), Rgb(.42f, .42f, .42f), Rgb(.11f, .105f, .10f), Rgb(.62f, .66f, .70f), .0012f),
            Key(17.2f, Rgb(1f, .78f, .52f), 1.35f, Rgb(.40f, .42f, .52f), Rgb(.40f, .34f, .30f), Rgb(.09f, .08f, .07f), Rgb(.58f, .50f, .44f), .0015f),
            Key(18.6f, Rgb(1f, .46f, .2f), .55f, Rgb(.22f, .20f, .30f), Rgb(.34f, .22f, .16f), Rgb(.05f, .04f, .035f), Rgb(.48f, .30f, .22f), .0019f),
            Key(19.6f, Rgb(.6f, .35f, .4f), 0f, Rgb(.09f, .09f, .15f), Rgb(.12f, .085f, .08f), Rgb(.02f, .02f, .02f), Rgb(.13f, .10f, .12f), .0023f),
            Key(21f, Rgb(.25f, .32f, .5f), 0f, Rgb(.050f, .060f, .085f), Rgb(.055f, .050f, .048f), Rgb(.015f, .015f, .016f), Rgb(.035f, .040f, .055f), .0026f),
            Key(24f, Rgb(.25f, .32f, .5f), 0f, Rgb(.050f, .060f, .085f), Rgb(.055f, .050f, .048f), Rgb(.015f, .015f, .016f), Rgb(.035f, .040f, .055f), .0026f),
        };

        Color[] windowGlow, lampGlow, facades, hazes;
        float probeTimer;
        int probeNext;
        float[] lightIntensity;
        Color haloColour, riverByNight;
        float dayExposure, nightExposure, moonIntensity;

        public void Configure(Light sunLight, Light moonLight, Material day, Material night, Material[] lit, Material[] glowing, Material lampHalo, Light[] lights,
                              Material[] scenery, ReflectionProbe[] reflections)
        {
            backdrops = scenery;
            probes = reflections;
            sun = sunLight;
            moon = moonLight;
            daySky = day;
            nightSky = night;
            windows = lit;
            lamps = glowing;
            halo = lampHalo;
            nightLights = lights;
        }

        void Awake()
        {
            windowGlow = Array.ConvertAll(windows, m => m.GetColor(EmissionColourId));
            lampGlow = Array.ConvertAll(lamps, m => m.GetColor(BackdropEmissionId));
            lightIntensity = Array.ConvertAll(nightLights, l => l ? l.intensity : 0f);
            if (halo) haloColour = halo.GetColor(ColourId);
            facades = Array.ConvertAll(backdrops, m => m.GetColor(BaseColourId));
            hazes = Array.ConvertAll(backdrops, m => m.GetColor(HazeId));
            if (river) riverByNight = river.GetColor(DeepColourId);
            dayExposure = daySky.GetFloat(ExposureId);
            nightExposure = nightSky.GetFloat(ExposureId);
            moonIntensity = moon ? moon.intensity : 0f;
            RenderSettings.sun = sun;
            RenderSettings.fog = true;
            RenderSettings.fogMode = FogMode.ExponentialSquared;
            RenderSettings.ambientMode = AmbientMode.Trilight;
            Apply();
        }

        /// <summary>The scene's materials are shared assets: put them back as they were, so playing in the editor leaves no trace.</summary>
        void OnDestroy()
        {
            for (int i = 0; i < windows.Length; i++) windows[i].SetColor(EmissionColourId, windowGlow[i]);
            for (int i = 0; i < lamps.Length; i++) lamps[i].SetColor(BackdropEmissionId, lampGlow[i]);
            if (halo) halo.SetColor(ColourId, haloColour);
            if (river) river.SetColor(DeepColourId, riverByNight);
            for (int i = 0; i < backdrops.Length; i++)
            {
                backdrops[i].SetColor(BaseColourId, facades[i]);
                backdrops[i].SetColor(HazeId, hazes[i]);
            }
            daySky.SetFloat(ExposureId, dayExposure);
            nightSky.SetFloat(ExposureId, nightExposure);
        }

        public void SetHour(float to)
        {
            hour = Mathf.Repeat(to, 24f);
            Apply();
        }

        public void SkipHour() => hour = Mathf.Repeat(hour + 1f, 24f);

        void Update()
        {
            hour = Mathf.Repeat(hour + Time.deltaTime * 24f / (minutesPerDay * 60f), 24f);
            PlayerController player = City.Instance ? City.Instance.Player : null;
            if (player && player.Input != null && player.Input.ClockPressed) SkipHour();
            Apply();

            // Reflections are captured a probe at a time, so they keep up with the light without costing much.
            probeTimer -= Time.deltaTime;
            if (probes.Length > 0 && probeTimer <= 0f)
            {
                probeTimer = 1.5f;
                probeNext = (probeNext + 1) % probes.Length;
                if (probes[probeNext]) probes[probeNext].RenderProbe();
            }
        }

        void Apply()
        {
            Hour = hour;
            Look now = Sample(hour);

            // The sun climbs to 50 degrees at noon, from the east at six to the west at six.
            float arc = (hour - 6f) / 12f * Mathf.PI;
            float height = Mathf.Sin(arc);
            float elevation = height * 50f;
            float azimuth = Mathf.Lerp(-100f, 100f, (hour - 6f) / 12f) + noonHeading;
            sun.transform.rotation = Quaternion.Euler(Mathf.Max(elevation, -10f), azimuth, 0f);
            sun.color = now.sun;
            sun.intensity = now.sunIntensity * Weather.SunShare;
            sun.enabled = sun.intensity > 0.01f;
            sun.shadowStrength = Mathf.Lerp(0.95f, 0.55f, 1f - Weather.SunShare);

            Darkness = 1f - Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(-0.16f, 0.14f, height));
            if (moon) moon.intensity = moonIntensity * Darkness;

            float grey = 1f - Weather.SunShare;   // overcast and rain wash the colour out
            RenderSettings.ambientSkyColor = Color.Lerp(now.sky, Grey(now.sky) * 0.8f, grey * 0.6f);
            RenderSettings.ambientEquatorColor = Color.Lerp(now.equator, Grey(now.equator) * 0.85f, grey * 0.6f);
            RenderSettings.ambientGroundColor = now.ground;
            RenderSettings.fogColor = Color.Lerp(now.fog, Grey(now.fog) * 0.9f, grey * 0.7f);
            RenderSettings.fogDensity = now.fogDensity * (1f + Weather.Rain * 0.9f);

            // Swap skies at dusk, when both are near black.
            bool night = Darkness > 0.6f;
            RenderSettings.skybox = night ? nightSky : daySky;
            nightSky.SetFloat(ExposureId, nightExposure * Mathf.InverseLerp(0.6f, 1f, Darkness));
            daySky.SetFloat(ExposureId, dayExposure * Mathf.Clamp01(1f - Darkness / 0.6f) * Mathf.Lerp(1f, 0.6f, grey));

            float glow = Mathf.Lerp(0.08f, 1f, Darkness);
            for (int i = 0; i < windows.Length; i++) windows[i].SetColor(EmissionColourId, windowGlow[i] * glow);
            float on = Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(0.25f, 0.6f, Darkness));
            for (int i = 0; i < lamps.Length; i++) lamps[i].SetColor(BackdropEmissionId, Color.Lerp(lampGlow[i] * 0.04f, lampGlow[i], on));
            if (halo) halo.SetColor(ColourId, new Color(haloColour.r, haloColour.g, haloColour.b, haloColour.a * on));
            if (river) river.SetColor(DeepColourId, Color.Lerp(riverByDay * Mathf.Lerp(1f, 0.6f, grey), riverByNight, Darkness));
            for (int i = 0; i < backdrops.Length; i++)
            {
                backdrops[i].SetColor(BaseColourId, Color.Lerp(Color.Lerp(dayFacade, now.fog, 0.35f), facades[i], Darkness));
                backdrops[i].SetColor(HazeId, Color.Lerp(RenderSettings.fogColor, hazes[i], Darkness));
            }
            for (int i = 0; i < nightLights.Length; i++)
            {
                if (!nightLights[i]) continue;
                nightLights[i].intensity = lightIntensity[i] * on;
                nightLights[i].enabled = on > 0.01f;
            }
        }

        static Look Sample(float h)
        {
            for (int i = 1; i < Day.Length; i++)
            {
                if (h > Day[i].hour) continue;
                Look a = Day[i - 1], b = Day[i];
                float t = Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(a.hour, b.hour, h));
                return new Look
                {
                    hour = h,
                    sun = Color.Lerp(a.sun, b.sun, t),
                    sky = Color.Lerp(a.sky, b.sky, t),
                    equator = Color.Lerp(a.equator, b.equator, t),
                    ground = Color.Lerp(a.ground, b.ground, t),
                    fog = Color.Lerp(a.fog, b.fog, t),
                    sunIntensity = Mathf.Lerp(a.sunIntensity, b.sunIntensity, t),
                    fogDensity = Mathf.Lerp(a.fogDensity, b.fogDensity, t)
                };
            }
            return Day[Day.Length - 1];
        }

        static Look Key(float hour, Color sun, float intensity, Color sky, Color equator, Color ground, Color fog, float density) =>
            new Look { hour = hour, sun = sun, sunIntensity = intensity, sky = sky, equator = equator, ground = ground, fog = fog, fogDensity = density };

        static Color Rgb(float r, float g, float b) => new Color(r, g, b).gamma;   // written as linear values, like the builder's
        static Color Grey(Color c) => Color.white * c.grayscale;
    }
}
