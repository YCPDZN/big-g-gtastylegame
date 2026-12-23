using System.Collections.Generic;
using UnityEngine;

namespace BigG
{
    /// <summary>
    /// There are thousands of street lamps and only a handful of real lights. Every few frames the lights
    /// move to the lamps nearest the camera (weighted towards what's in front of it) and fade in there.
    /// Further off, the lamp heads glow on their own.
    /// </summary>
    public sealed class StreetLightPool : MonoBehaviour
    {
        [SerializeField] int count = 18;
        [SerializeField] int shadowed = 3;
        [SerializeField] Color sodium = new Color(1f, .78f, .52f);
        [SerializeField] Color lantern = new Color(1f, .62f, .32f);

        const float Reach = 130f;

        readonly List<CityCells.Lamp> lamps = new List<CityCells.Lamp>();        // the ones that are always there; CityCells has the rest
        readonly List<CityCells.Lamp> close = new List<CityCells.Lamp>();
        readonly HashSet<CityCells.Lamp> wanted = new HashSet<CityCells.Lamp>();
        Light[] lights;
        CityCells.Lamp[] assigned;
        float[] fade;
        float timer;

        void Start()
        {
            foreach (CityData.PropData prop in City.Instance.Data.props)
            {
                if (prop.t is "StreetLamp" or "RiverLamp" or "DolphinLamp") lamps.Add(LampAt(prop.t, new Vector3(prop.p[0], prop.p[1], prop.p[2]), prop.r));
            }

            lights = new Light[count];
            assigned = new CityCells.Lamp[count];
            fade = new float[count];
            for (int i = 0; i < count; i++)
            {
                var light = new GameObject("Pooled Street Light").AddComponent<Light>();
                light.transform.SetParent(transform, false);
                light.type = LightType.Spot;
                light.transform.rotation = Quaternion.Euler(90f, 0f, 0f);
                light.spotAngle = 132f;
                light.innerSpotAngle = 60f;
                light.range = 17f;
                light.shadows = i < shadowed ? LightShadows.Soft : LightShadows.None;
                light.shadowBias = 0.03f;
                light.shadowNormalBias = 0.3f;
                light.enabled = false;
                lights[i] = light;
            }
        }

        /// <summary>Where the light comes from. The street lamp's head reaches 1.7 m out over the road; the lanterns sit on top of their posts.</summary>
        public static CityCells.Lamp LampAt(string kind, Vector3 at, float turn)
        {
            bool lantern = kind != "StreetLamp";
            Vector3 head = lantern ? new Vector3(0f, kind == "DolphinLamp" ? 3.4f : 3.9f, 0f) : new Vector3(-1.7f, 7.55f, 0f);
            return new CityCells.Lamp { Head = at + Quaternion.Euler(0f, turn, 0f) * head, Lantern = lantern };
        }

        void Update()
        {
            float on = Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(0.25f, 0.6f, DayNight.Darkness));
            timer -= Time.deltaTime;
            if (timer <= 0f && on > 0f)
            {
                timer = 0.25f;
                Reassign();
            }
            for (int i = 0; i < lights.Length; i++)
            {
                fade[i] = Mathf.MoveTowards(fade[i], assigned[i] != null ? 1f : 0f, Time.deltaTime * 3f);
                Light light = lights[i];
                light.enabled = on > 0f && fade[i] > 0f;
                if (!light.enabled) continue;
                bool river = assigned[i] != null && assigned[i].Lantern;
                light.intensity = (river ? 5f : 9f) * on * fade[i];
            }
        }

        void Reassign()
        {
            Camera view = Camera.main;
            if (!view) return;
            Vector3 eye = view.transform.position + view.transform.forward * 14f;
            close.Clear();
            foreach (CityCells.Lamp lamp in lamps) if ((lamp.Head - eye).sqrMagnitude < Reach * Reach) close.Add(lamp);
            if (CityCells.Instance) CityCells.Instance.LampsNear(eye, Reach, close);
            close.Sort((a, b) => (a.Head - eye).sqrMagnitude.CompareTo((b.Head - eye).sqrMagnitude));
            wanted.Clear();
            for (int i = 0; i < Mathf.Min(count, close.Count); i++) wanted.Add(close[i]);

            // Lights already on a wanted lamp stay put; the rest move.
            for (int i = 0; i < lights.Length; i++)
                if (assigned[i] != null && !wanted.Remove(assigned[i])) assigned[i] = null;
            foreach (CityCells.Lamp lamp in wanted)
            {
                for (int i = 0; i < lights.Length; i++)
                {
                    if (assigned[i] != null || fade[i] > 0f) continue;
                    assigned[i] = lamp;
                    lights[i].transform.position = lamp.Head + Vector3.down * 0.15f;
                    lights[i].color = lamp.Lantern ? lantern : sodium;
                    break;
                }
            }
        }
    }
}
