using System.Collections.Generic;
using UnityEngine;

namespace BigG
{
    /// <summary>Puts people on the pavements around the player, and takes them away again once he's moved on.</summary>
    public sealed class PedestrianSystem : MonoBehaviour
    {
        const int Outfits = 14;   // each different set of clothes is a texture, so passers-by share a few

        [SerializeField] bool passersBy = true;
        [SerializeField] int count = 22;
        [SerializeField] float spawnNear = 22f;
        [SerializeField] float spawnFar = 85f;
        [SerializeField] float clearBeyond = 115f;

        readonly List<Pedestrian> people = new List<Pedestrian>();
        readonly List<int> nearby = new List<int>();   // pavement points within reach
        readonly List<(CitizenLibrary.Body kind, int[] colours)> clothes = new List<(CitizenLibrary.Body, int[])>();
        Pavements paths;
        CitizenLibrary library;
        Speech speech;
        Vector3 surveyed = Vector3.positiveInfinity;
        float timer;
        bool filled;

        void Start()
        {
            library = CitizenLibrary.Load();
            if (!passersBy || !library)
            {
                enabled = false;
                return;
            }
            paths = City.Instance.Pavements;
            var dice = new System.Random();
            var lines = Resources.Load<TextAsset>("CitizenLines");
            if (lines) speech = new Speech(lines.text, dice);
            for (int i = 0; i < Outfits; i++) clothes.Add((library.Bodies[i % library.Bodies.Count], CitizenLibrary.RandomColours(dice)));
        }

        void Update()
        {
            timer -= Time.deltaTime;
            if (timer > 0f) return;
            timer = 0.5f;
            Vector3 focus = City.Instance.Focus;
            for (int i = people.Count - 1; i >= 0; i--)
            {
                if (people[i] && people[i].DistanceTo(focus) < clearBeyond) continue;
                if (people[i]) Destroy(people[i].gameObject);
                people.RemoveAt(i);
            }

            if (float.IsInfinity(surveyed.x) || (surveyed - focus).sqrMagnitude > 400f)
            {
                surveyed = focus;
                nearby.Clear();
                float reach = spawnFar + 20f;
                foreach (int i in paths.Reachable)
                    if ((paths[i] - focus).sqrMagnitude < reach * reach) nearby.Add(i);
            }
            if (nearby.Count == 0) return;

            Camera view = Camera.main;
            bool first = !filled;
            int tries = first ? 200 : 6;
            filled = true;
            for (int t = 0; t < tries && people.Count < count; t++)
            {
                int node = nearby[Random.Range(0, nearby.Count)];
                Vector3 at = paths[node];
                float d = Vector3.Distance(at, focus);
                if (d < (first ? spawnNear * 0.4f : spawnNear) || d > spawnFar) continue;
                if (!first && view && d < 60f)
                {
                    Vector3 v = view.WorldToViewportPoint(at + Vector3.up);
                    if (v.z > 0f && v.x > -0.05f && v.x < 1.05f && v.y > -0.05f && v.y < 1.05f) continue;   // not in plain sight
                }
                (CitizenLibrary.Body kind, int[] colours) = clothes[Random.Range(0, clothes.Count)];
                people.Add(Pedestrian.Make(paths, node, transform, library, kind, colours, speech));
            }
        }
    }
}
