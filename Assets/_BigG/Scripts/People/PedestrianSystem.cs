using System.Collections.Generic;
using UnityEngine;

namespace BigG
{
    /// <summary>Puts people on the pavements around the player, and takes them away again once he's moved on.</summary>
    public sealed class PedestrianSystem : MonoBehaviour
    {
        static readonly int BaseColourId = Shader.PropertyToID("_BaseColor");
        static readonly Color[] Tints =
        {
            Color.white, new Color(.75f, .8f, .95f), new Color(.95f, .85f, .75f), new Color(.7f, .9f, .75f),
            new Color(.9f, .7f, .7f), new Color(.6f, .6f, .65f), new Color(1f, .95f, .8f)
        };

        [Tooltip("Off because the only pedestrian model is Big G himself, tinted. Turn on once the prefab has its own model.")]
        [SerializeField] bool spawnPeople = false;
        [SerializeField] Pedestrian prefab;
        [SerializeField] int count = 24;
        [SerializeField] float spawnNear = 22f;
        [SerializeField] float spawnFar = 85f;
        [SerializeField] float clearBeyond = 115f;

        readonly List<Pedestrian> people = new List<Pedestrian>();
        CityData data;
        readonly List<int> nearby = new List<int>();   // pavement points within reach
        Vector3 surveyed = Vector3.positiveInfinity;
        float timer;
        bool filled;

        public void Configure(Pedestrian person) => prefab = person;

        void Start()
        {
            if (!spawnPeople)
            {
                enabled = false;
                return;
            }
            data = City.Instance.Data;
        }

        void Update()
        {
            timer -= Time.deltaTime;
            if (timer > 0f) return;
            timer = 0.5f;
            Vector3 focus = City.Instance.Focus;
            for (int i = people.Count - 1; i >= 0; i--)
            {
                Pedestrian p = people[i];
                Vector3 d = p.transform.position - focus;
                d.y = 0f;
                if (d.sqrMagnitude > clearBeyond * clearBeyond)
                {
                    people.RemoveAt(i);
                    Destroy(p.gameObject);
                }
            }

            if (float.IsInfinity(surveyed.x) || (surveyed - focus).sqrMagnitude > 400f)
            {
                surveyed = focus;
                nearby.Clear();
                float reach = spawnFar + 20f;
                for (int i = 0; i < data.WalkNodes.Length; i++)
                    if ((data.WalkNodes[i] - focus).sqrMagnitude < reach * reach) nearby.Add(i);
            }
            if (nearby.Count == 0) return;

            Camera view = Camera.main;
            int tries = filled ? 6 : 300;
            filled = true;
            for (int t = 0; t < tries && people.Count < count; t++)
            {
                int node = nearby[Random.Range(0, nearby.Count)];
                Vector3 at = data.WalkNodes[node];
                float d = Vector3.Distance(at, focus);
                if (d < spawnNear * (people.Count < count / 2 ? 0.4f : 1f) || d > spawnFar) continue;
                if (view && d < 50f)
                {
                    Vector3 v = view.WorldToViewportPoint(at + Vector3.up);
                    if (v.z > 0f && v.x > 0f && v.x < 1f && v.y > 0f && v.y < 1f && filled && people.Count >= count / 2) continue;
                }
                Pedestrian person = Instantiate(prefab, at, Quaternion.identity, transform);
                person.name = "Londoner";
                person.transform.localScale = Vector3.one * Random.Range(0.93f, 1.05f);
                var block = new MaterialPropertyBlock();
                block.SetColor(BaseColourId, Tints[Random.Range(0, Tints.Length)]);
                foreach (Renderer r in person.GetComponentsInChildren<Renderer>()) r.SetPropertyBlock(block);
                person.Begin(data, node);
                people.Add(person);
            }
        }
    }
}
