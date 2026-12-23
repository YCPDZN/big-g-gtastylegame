using System.Collections.Generic;
using UnityEngine;

namespace BigG
{
    /// <summary>
    /// Keeps the streets around the player busy: cars driving the lanes and cars parked at the kerb,
    /// spawned out of sight ahead of the player and cleared away behind.
    /// </summary>
    public sealed class TrafficSystem : MonoBehaviour
    {
        [System.Serializable]
        public sealed class Model
        {
            public VehicleController prefab;
            public float weight = 1f;
            public bool keepsPaint;   // taxis are black, vans are white
            public bool wideRoadsOnly;   // buses
        }

        [SerializeField] Model[] models;
        [SerializeField] int moving = 34;
        [SerializeField] int parked = 28;
        [SerializeField] float spawnNear = 70f;
        [SerializeField] float spawnFar = 210f;
        [SerializeField] float clearBeyond = 250f;
        [SerializeField] LayerMask vehicles;
        [SerializeField] LayerMask obstacles;

        static readonly Color[] Palette =
        {
            new Color(.08f, .08f, .09f), new Color(.72f, .72f, .74f), new Color(.42f, .43f, .46f), new Color(.86f, .86f, .84f),
            new Color(.06f, .10f, .22f), new Color(.40f, .04f, .04f), new Color(.15f, .22f, .16f), new Color(.55f, .45f, .30f),
            new Color(.20f, .30f, .45f), new Color(.62f, .18f, .05f), new Color(.30f, .30f, .32f), new Color(.75f, .62f, .12f)
        };

        readonly List<TrafficAgent> driving = new List<TrafficAgent>();
        readonly Dictionary<int, VehicleController> parkedAt = new Dictionary<int, VehicleController>();
        readonly List<VehicleController> loose = new List<VehicleController>();   // crashed, or left by the player
        const float Block = 200f;
        readonly Dictionary<(int, int), List<Lane>> roads = new Dictionary<(int, int), List<Lane>>();   // by where their middles are
        readonly Dictionary<(int, int), List<int>> spaces = new Dictionary<(int, int), List<int>>();     // the same for places to park
        readonly List<int> kerbside = new List<int>();   // the ones near enough
        float longest;
        readonly List<Lane> nearby = new List<Lane>();   // the ones worth spawning on
        Vector3 surveyed = Vector3.positiveInfinity;
        CityData data;
        Camera view;
        float timer;
        bool filled;

        public void Configure(Model[] carModels, LayerMask vehicleLayers, LayerMask blockers)
        {
            models = carModels;
            vehicles = vehicleLayers;
            obstacles = blockers;
        }

        /// <summary>Puts one particular car on the road: the one the player was in when they saved. Null if there is no such model.</summary>
        public VehicleController Bring(string model, Color paint, Vector3 at, Quaternion facing)
        {
            Model found = System.Array.Find(models, m => m.prefab && m.prefab.name == model);
            if (found == null) return null;
            VehicleController car = Instantiate(found.prefab, at, facing, transform);
            car.name = found.prefab.name;
            car.Repaint(paint);
            loose.Add(car);
            return car;
        }

        void Start()
        {
            data = City.Instance.Data;
            foreach (Lane lane in data.Lanes)
            {
                if (lane.IsTurn || lane.Length <= 20f) continue;
                In(roads, lane.Middle).Add(lane);
                longest = Mathf.Max(longest, lane.Length);
            }
            for (int i = 0; i < data.Parking.Length; i++) In(spaces, data.Parking[i].position).Add(i);
        }

        static List<T> In<T>(Dictionary<(int, int), List<T>> blocks, Vector3 at)
        {
            (int, int) block = (Mathf.FloorToInt(at.x / Block), Mathf.FloorToInt(at.z / Block));
            if (!blocks.TryGetValue(block, out List<T> there)) blocks[block] = there = new List<T>();
            return there;
        }

        static IEnumerable<T> Within<T>(Dictionary<(int, int), List<T>> blocks, Vector3 at, float reach)
        {
            for (int x = Mathf.FloorToInt((at.x - reach) / Block); x <= Mathf.FloorToInt((at.x + reach) / Block); x++)
                for (int z = Mathf.FloorToInt((at.z - reach) / Block); z <= Mathf.FloorToInt((at.z + reach) / Block); z++)
                    if (blocks.TryGetValue((x, z), out List<T> there))
                        foreach (T one in there) yield return one;
        }

        void Update()
        {
            timer -= Time.deltaTime;
            if (timer > 0f) return;
            timer = 0.35f;
            view = Camera.main;
            Vector3 focus = City.Instance.Focus;
            VehicleController mine = City.Instance.Player ? City.Instance.Player.Vehicle : null;

            // Clear away what's far behind.
            for (int i = driving.Count - 1; i >= 0; i--)
            {
                TrafficAgent agent = driving[i];
                if (!agent)
                {
                    driving.RemoveAt(i);
                    continue;
                }
                var car = agent.GetComponent<VehicleController>();
                if (!agent.enabled && !agent.Finished)
                {
                    // Knocked out of traffic or taken: no longer ours to drive.
                    driving.RemoveAt(i);
                    loose.Add(car);
                    continue;
                }
                if (agent.Finished || (Far(agent.transform.position, focus, clearBeyond) && car != mine))
                {
                    driving.RemoveAt(i);
                    Destroy(agent.gameObject);
                }
            }
            var gone = new List<int>();
            foreach (KeyValuePair<int, VehicleController> spot in parkedAt)
            {
                VehicleController car = spot.Value;
                if (!car)
                {
                    gone.Add(spot.Key);
                    continue;
                }
                bool moved = !car.InTraffic || (car.transform.position - data.Parking[spot.Key].position).sqrMagnitude > 4f;
                if (moved && car != mine)
                {
                    loose.Add(car);
                    gone.Add(spot.Key);
                }
                else if (Far(car.transform.position, focus, 170f) && car != mine)
                {
                    Destroy(car.gameObject);
                    gone.Add(spot.Key);
                }
            }
            foreach (int spot in gone) parkedAt.Remove(spot);
            for (int i = loose.Count - 1; i >= 0; i--)
            {
                VehicleController car = loose[i];
                if (!car) loose.RemoveAt(i);
                else if (car != mine && (Far(car.transform.position, focus, clearBeyond) || car.transform.position.y < -8f))
                {
                    loose.RemoveAt(i);
                    Destroy(car.gameObject);
                }
            }

            // Fill the ring around the player.
            if (float.IsInfinity(surveyed.x) || Far(surveyed, focus, 40f))
            {
                surveyed = focus;
                nearby.Clear();
                foreach (Lane lane in Within(roads, focus, spawnFar + longest * 0.5f + 40f))
                    if (!Far(lane.Middle, focus, spawnFar + lane.Length * 0.5f + 40f)) nearby.Add(lane);
                kerbside.Clear();
                foreach (int spot in Within(spaces, focus, 170f)) if (!Far(data.Parking[spot].position, focus, 170f)) kerbside.Add(spot);
            }
            int tries = filled ? 4 : 400;
            for (int t = 0; t < tries && driving.Count < moving; t++) SpawnDriving(focus, filled ? spawnNear : 18f);
            filled = true;
            if (parkedAt.Count < parked)
            {
                foreach (int i in kerbside)
                {
                    if (parkedAt.Count >= parked) break;
                    if (parkedAt.ContainsKey(i)) continue;
                    Pose spot = data.Parking[i];
                    float d = Vector3.Distance(spot.position, focus);
                    if (d > 120f || (d < 40f && Visible(spot.position, 60f)) || !CityCells.Solid(spot.position)) continue;
                    if (Physics.CheckBox(spot.position + Vector3.up, new Vector3(1f, 0.8f, 2.4f), spot.rotation, vehicles, QueryTriggerInteraction.Ignore)) continue;
                    VehicleController car = Make(spot.position, spot.rotation, false, out _);
                    car.SetTraffic(true);
                    parkedAt[i] = car;
                }
            }
        }

        void SpawnDriving(Vector3 focus, float near)
        {
            if (nearby.Count == 0) return;
            Lane lane = nearby[Random.Range(0, nearby.Count)];
            float along = Random.Range(4f, lane.Length - 4f);
            Vector3 at = lane.Sample(along, out Vector3 direction);
            float d = Vector3.Distance(at, focus);
            if (d < near || d > spawnFar || !CityCells.Solid(at)) return;
            if (d < 130f && Visible(at, 200f)) return;
            if (Physics.CheckBox(at + Vector3.up, new Vector3(1.2f, 0.8f, 6f), Quaternion.LookRotation(direction), vehicles, QueryTriggerInteraction.Ignore)) return;

            VehicleController car = Make(at, Quaternion.LookRotation(direction), lane.Wide, out Model model);
            var agent = car.gameObject.AddComponent<TrafficAgent>();
            agent.WideRoadsOnly = model.wideRoadsOnly;
            agent.Begin(data, lane, along, lane.SpeedLimit * 0.7f, obstacles);
            driving.Add(agent);
        }

        VehicleController Make(Vector3 at, Quaternion facing, bool wide, out Model model)
        {
            float total = 0f;
            foreach (Model m in models) if (wide || !m.wideRoadsOnly) total += m.weight;
            float pick = Random.value * total;
            model = models[0];
            foreach (Model m in models)
            {
                if (!wide && m.wideRoadsOnly) continue;
                pick -= m.weight;
                if (pick <= 0f)
                {
                    model = m;
                    break;
                }
            }
            VehicleController car = Instantiate(model.prefab, at, facing, transform);
            car.name = model.prefab.name;
            if (!model.keepsPaint) car.Repaint(Palette[Random.Range(0, Palette.Length)]);
            return car;
        }

        bool Visible(Vector3 at, float within)
        {
            if (!view) return false;
            Vector3 v = view.WorldToViewportPoint(at + Vector3.up);
            return v.z > 0f && v.z < within && v.x > -0.1f && v.x < 1.1f && v.y > -0.1f && v.y < 1.1f;
        }

        static bool Far(Vector3 a, Vector3 b, float distance)
        {
            a.y = b.y = 0f;
            return (a - b).sqrMagnitude > distance * distance;
        }
    }
}
