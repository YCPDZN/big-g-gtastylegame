using System;
using System.Collections;
using System.Collections.Generic;
using System.Threading.Tasks;
using Unity.Jobs;
using UnityEngine;
using UnityEngine.Rendering;

namespace BigG
{
    /// <summary>
    /// London is too big to have in memory all at once. It comes in 300 metre squares, and this keeps the ones round the player:
    /// the nearest in full, with something to stand on and street furniture; the rest, out to where the haze hides them, as one
    /// cheap mesh each. Files are read and unpacked on other threads, and only a little is handed to Unity in any one frame.
    /// Westminster is in the scene itself, and is swapped for its own cheap version when the player is well away from it.
    /// </summary>
    [DefaultExecutionOrder(-90)]
    public sealed class CityCells : MonoBehaviour
    {
        [Serializable] public sealed class NamedMaterial { public string name; public Material material; }
        [Serializable] public sealed class NamedProp { public string name; public GameObject prefab; }

        /// <summary>A street lamp, for StreetLightPool.</summary>
        public sealed class Lamp { public Vector3 Head; public bool Lantern; }

        const string Folder = "London/";
        const float NearIn = 350f, NearOut = 460f, FarIn = 2100f, FarOut = 2350f;      // metres from the player to a square's nearest edge
        const float PropsIn = 200f, PropsOut = 235f;
        const float WestminsterIn = 420f, WestminsterOut = 560f;
        const int NearAtOnce = 2, FarAtOnce = 6, PropsAFrame = 10, SwapsAFrame = 40;

        [SerializeField] NamedMaterial[] materials = Array.Empty<NamedMaterial>();
        [SerializeField] NamedProp[] props = Array.Empty<NamedProp>();
        [Tooltip("The parts of Westminster to put away when the player is a long way off. Those that are a mesh only stop being drawn: their colliders cost nothing and are slow to bring back.")]
        [SerializeField] GameObject[] westminster = Array.Empty<GameObject>();
        [SerializeField] int riversideLayer = 12;
        [SerializeField] int backdropLayer = 8;

        sealed class Placed { public CellFile.Prop Prop; public GameObject Object; }

        sealed class Cell
        {
            public int X, Z;
            public bool HasNear;
            public bool Near, Far, FarOld;                 // what is there now
            public Coroutine NearLoad, FarLoad;
            public JobHandle Baking;
            public GameObject NearObject, FarObject, OldObject;
            public readonly List<Mesh> Meshes = new List<Mesh>(), FarMeshes = new List<Mesh>();
            public readonly List<Placed> Props = new List<Placed>();
            public readonly List<Lamp> Lamps = new List<Lamp>();
            public float Distance;
        }

        struct Bake : IJob
        {
            public EntityId Mesh;
            public void Execute() => Physics.BakeMesh(Mesh, false);
        }

        public static CityCells Instance { get; private set; }

        readonly Dictionary<(int, int), Cell> cells = new Dictionary<(int, int), Cell>();
        readonly List<Cell> queue = new List<Cell>();
        readonly Dictionary<string, Material> byName = new Dictionary<string, Material>();
        GameObject[] prefabs;
        Stack<GameObject>[] spare;
        Transform store;
        CityData data;
        float size;
        Rect centre;
        int nearLoads, farLoads;
        float propTimer, surveyTimer;
        bool westminsterShown = true;
        int swapped;                                       // how much of Westminster has been put the way westminsterShown says

        public void Configure(NamedMaterial[] surfaces, NamedProp[] furniture, GameObject[] oldTown)
        {
            materials = surfaces;
            props = furniture;
            westminster = oldTown;
        }

        void Awake()
        {
            Instance = this;
            foreach (NamedMaterial m in materials) byName[m.name] = m.material;
            prefabs = new GameObject[CellFile.PropNames.Length];
            spare = new Stack<GameObject>[prefabs.Length];
            for (int i = 0; i < prefabs.Length; i++)
            {
                spare[i] = new Stack<GameObject>();
                foreach (NamedProp p in props) if (p.name == CellFile.PropNames[i]) prefabs[i] = p.prefab;
            }
            store = new GameObject("Spare Props").transform;
            store.SetParent(transform, false);
            swapped = westminster.Length;
        }

        void Start()
        {
            data = City.Instance.Data;
            size = data.cell;
            if (size <= 0f || data.cells.Length == 0)
            {
                enabled = false;
                return;
            }
            centre = Rect.MinMaxRect(data.centre[0], data.centre[1], data.centre[2], data.centre[3]);
            for (int i = 0; i + 1 < data.far.Length; i += 2) At(data.far[i], data.far[i + 1]);
            for (int i = 0; i + 1 < data.cells.Length; i += 2) At(data.cells[i], data.cells[i + 1]).HasNear = true;

            // City has already put the player where the save says. There has to be ground there before anything moves.
            Vector3 focus = City.Instance.Focus;
            westminsterShown = ToWestminster(focus) < WestminsterOut;
            if (!westminsterShown) foreach (GameObject part in westminster) PutUp(part, false);
            Measure(focus);
            foreach (Cell cell in cells.Values)
            {
                if (cell.HasNear && cell.Distance < 220f) NearNow(cell);      // as far as the first cars and people are put
                if (cell.Distance < 700f) FarNow(cell);
            }
            FurnishAll(focus, int.MaxValue);
        }

        Cell At(int x, int z)
        {
            if (!cells.TryGetValue((x, z), out Cell cell)) cells[(x, z)] = cell = new Cell { X = x, Z = z };
            return cell;
        }

        void OnDestroy()
        {
            if (Instance == this) Instance = null;
            foreach (Cell cell in cells.Values)
            {
                cell.Baking.Complete();
                foreach (Mesh mesh in cell.Meshes) Destroy(mesh);
                foreach (Mesh mesh in cell.FarMeshes) Destroy(mesh);
            }
        }

        /// <summary>Whether there is ground at a spot yet. Nobody and nothing should be put where there isn't.</summary>
        public static bool Solid(Vector3 at)
        {
            CityCells all = Instance;
            if (!all || all.size <= 0f || !all.enabled) return true;
            if (all.cells.TryGetValue(all.Square(at), out Cell cell) && cell.HasNear) return cell.Near;
            return all.centre.Contains(new Vector2(at.x, at.z));
        }

        (int, int) Square(Vector3 at) => (Mathf.FloorToInt(at.x / size), Mathf.FloorToInt(at.z / size));

        /// <summary>Adds the lamps within reach of a spot.</summary>
        public void LampsNear(Vector3 at, float within, List<Lamp> found)
        {
            foreach (Cell cell in queue)
                if (cell.Near && cell.Distance < within + 60f)
                    foreach (Lamp lamp in cell.Lamps)
                        if ((lamp.Head - at).sqrMagnitude < within * within) found.Add(lamp);
        }

        float ToWestminster(Vector3 at) => Outside(at, centre.xMin, centre.yMin, centre.xMax, centre.yMax);

        static float Outside(Vector3 at, float x0, float z0, float x1, float z1)
        {
            float dx = Mathf.Max(0f, Mathf.Max(x0 - at.x, at.x - x1)), dz = Mathf.Max(0f, Mathf.Max(z0 - at.z, at.z - z1));
            return Mathf.Sqrt(dx * dx + dz * dz);
        }

        /// <summary>How far off every square is, and the ones that matter in order, nearest first.</summary>
        void Measure(Vector3 focus)
        {
            queue.Clear();
            foreach (Cell cell in cells.Values)
            {
                cell.Distance = Outside(focus, cell.X * size, cell.Z * size, (cell.X + 1) * size, (cell.Z + 1) * size);
                if (cell.Distance < FarOut || cell.Near || cell.Far || cell.NearLoad != null || cell.FarLoad != null) queue.Add(cell);
            }
            queue.Sort((a, b) => a.Distance.CompareTo(b.Distance));
        }

        // ------------------------------------------------------------ every frame

        void Update()
        {
            Vector3 focus = City.Instance.Focus;
            // However fast the player got here, there is a floor.
            if (cells.TryGetValue(Square(focus), out Cell under) && under.HasNear && !under.Near) NearNow(under);

            surveyTimer -= Time.unscaledDeltaTime;
            if (surveyTimer <= 0f)
            {
                surveyTimer = 0.2f;
                Measure(focus);
                foreach (Cell cell in queue)
                {
                    if (cell.HasNear && !cell.Near && cell.NearLoad == null && cell.Distance < NearIn && nearLoads < NearAtOnce) cell.NearLoad = StartCoroutine(LoadNear(cell));
                    if (!cell.Far && cell.FarLoad == null && cell.Distance < FarIn && farLoads < FarAtOnce) cell.FarLoad = StartCoroutine(LoadFar(cell));
                    if (cell.Near && cell.Distance > NearOut) DropNear(cell);
                    if (cell.Far && cell.Distance > FarOut) DropFar(cell);
                }
                float away = ToWestminster(focus);
                if (westminsterShown ? away > WestminsterOut : away < WestminsterIn)
                {
                    westminsterShown = !westminsterShown;
                    swapped = westminster.Length - swapped;        // half way through the last change: only undo what was done
                    foreach (Cell cell in queue) Show(cell);
                }
            }
            SwapWestminster();

            propTimer -= Time.unscaledDeltaTime;
            if (propTimer <= 0f && FurnishAll(focus, PropsAFrame) < PropsAFrame) propTimer = 0.25f;
        }

        void SwapWestminster()
        {
            if (swapped >= westminster.Length) return;
            // Shown from the front of the list and hidden from the back, so a change of mind half way through picks up where it was.
            for (int i = 0; i < SwapsAFrame && swapped < westminster.Length; i++, swapped++)
            {
                PutUp(westminster[westminsterShown ? swapped : westminster.Length - 1 - swapped], westminsterShown);
            }
            if (swapped < westminster.Length) return;
            foreach (Cell cell in queue) Show(cell);
        }

        static void PutUp(GameObject part, bool up)
        {
            if (!part) return;
            if (part.TryGetComponent(out MeshRenderer look)) look.enabled = up;
            else part.SetActive(up);
        }

        /// <summary>The cheap version is only there while the full one isn't.</summary>
        void Show(Cell cell)
        {
            if (cell.FarObject) cell.FarObject.SetActive(!cell.Near);
            if (cell.OldObject) cell.OldObject.SetActive(!westminsterShown || swapped < westminster.Length);
        }

        // ------------------------------------------------------------ close to

        static string NearPath(Cell cell) => $"{Folder}n_{cell.X}_{cell.Z}";
        static string FarPath(Cell cell) => $"{Folder}f_{cell.X}_{cell.Z}";

        /// <summary>All at once, for when there is no time to do it properly.</summary>
        void NearNow(Cell cell)
        {
            if (cell.NearLoad != null)
            {
                StopCoroutine(cell.NearLoad);
                cell.NearLoad = null;
                nearLoads--;
                cell.Baking.Complete();
                DropNear(cell);
            }
            var asset = Resources.Load<TextAsset>(NearPath(cell));
            if (!asset)
            {
                cell.HasNear = false;
                return;
            }
            CellFile file = CellFile.Read(asset.bytes);
            Resources.UnloadAsset(asset);
            cell.NearObject = Holder(cell, "Square");
            foreach (CellFile.Shape shape in file.Shapes)
            {
                (MeshCollider floor, Mesh mesh) = Place(cell, file, shape);
                if (floor) floor.sharedMesh = mesh;
            }
            Finish(cell, file);
        }

        IEnumerator LoadNear(Cell cell)
        {
            nearLoads++;
            ResourceRequest request = Resources.LoadAsync<TextAsset>(NearPath(cell));
            yield return request;
            var asset = request.asset as TextAsset;
            CellFile file = null;
            if (asset)
            {
                byte[] bytes = asset.bytes;
                Resources.UnloadAsset(asset);
                Task<CellFile> reading = Task.Run(() => CellFile.Read(bytes));
                while (!reading.IsCompleted) yield return null;
                if (reading.IsFaulted) Debug.LogException(reading.Exception);
                else file = reading.Result;
            }
            if (file == null)
            {
                Debug.LogWarning($"BIG G: {NearPath(cell)} is missing or damaged. Run Tools/London/london_build.py.");
                cell.HasNear = false;
                cell.NearLoad = null;
                nearLoads--;
                yield break;
            }
            cell.NearObject = Holder(cell, "Square");
            cell.NearObject.SetActive(false);
            var floors = new List<(MeshCollider, Mesh)>();
            foreach (CellFile.Shape shape in file.Shapes)
            {
                (MeshCollider floor, Mesh mesh) = Place(cell, file, shape);
                if (floor)
                {
                    floors.Add((floor, mesh));
                    cell.Baking = JobHandle.CombineDependencies(cell.Baking, new Bake { Mesh = mesh.GetEntityId() }.Schedule());
                }
                yield return null;
            }
            JobHandle.ScheduleBatchedJobs();
            while (!cell.Baking.IsCompleted) yield return null;
            cell.Baking.Complete();
            foreach ((MeshCollider floor, Mesh mesh) in floors)
            {
                floor.sharedMesh = mesh;
                yield return null;
            }
            cell.NearLoad = null;
            nearLoads--;
            Finish(cell, file);
        }

        GameObject Holder(Cell cell, string kind)
        {
            var holder = new GameObject($"{kind} {cell.X}, {cell.Z}");
            holder.transform.SetParent(transform, false);
            return holder;
        }

        (MeshCollider, Mesh) Place(Cell cell, CellFile file, CellFile.Shape shape)
        {
            var part = new GameObject(shape.Kind.ToString());
            part.transform.SetParent(cell.NearObject.transform, false);
            part.transform.localPosition = file.Centre;
            Mesh mesh = shape.Build(part.name);
            cell.Meshes.Add(mesh);
            bool solid = shape.Kind is CellFile.Kind.Ground or CellFile.Kind.Solid or CellFile.Kind.Bank or CellFile.Kind.Riverside;
            if (shape.Kind is not (CellFile.Kind.Solid or CellFile.Kind.Bank))
            {
                if (shape.Kind == CellFile.Kind.Riverside) part.layer = riversideLayer;      // mirrored in the Thames
                part.AddComponent<MeshFilter>().sharedMesh = mesh;
                var look = part.AddComponent<MeshRenderer>();
                look.sharedMaterials = Array.ConvertAll(shape.Materials, Named);
                look.shadowCastingMode = shape.Kind is CellFile.Kind.Walls or CellFile.Kind.Riverside ? ShadowCastingMode.On : ShadowCastingMode.Off;
            }
            if (!solid) mesh.UploadMeshData(true);      // no second copy in memory
            if (!solid) return (null, mesh);
            // On an object of its own: next to a MeshFilter it would help itself to the mesh, and work it all out there and then.
            var floor = new GameObject("Collider") { layer = part.layer };
            floor.transform.SetParent(part.transform, false);
            return (floor.AddComponent<MeshCollider>(), mesh);
        }

        Material Named(string name) => byName.TryGetValue(name, out Material m) ? m : null;

        void Finish(Cell cell, CellFile file)
        {
            cell.NearObject.SetActive(true);
            cell.Near = true;
            foreach (CellFile.Prop prop in file.Props)
            {
                cell.Props.Add(new Placed { Prop = prop });
                string kind = CellFile.PropNames[prop.Kind];
                if (kind is "StreetLamp" or "RiverLamp" or "DolphinLamp") cell.Lamps.Add(StreetLightPool.LampAt(kind, prop.At, prop.Turn));
            }
            Show(cell);
        }

        void DropNear(Cell cell)
        {
            cell.Near = false;
            foreach (Placed placed in cell.Props) PutAway(placed);
            cell.Props.Clear();
            cell.Lamps.Clear();
            if (cell.NearObject) Destroy(cell.NearObject);
            cell.NearObject = null;
            foreach (Mesh mesh in cell.Meshes) Destroy(mesh);
            cell.Meshes.Clear();
            Show(cell);
        }

        // ------------------------------------------------------------ from far off

        void FarNow(Cell cell)
        {
            var asset = Resources.Load<TextAsset>(FarPath(cell));
            if (asset) PlaceFar(cell, CellFile.Read(asset.bytes));
            cell.Far = true;
        }

        IEnumerator LoadFar(Cell cell)
        {
            farLoads++;
            ResourceRequest request = Resources.LoadAsync<TextAsset>(FarPath(cell));
            yield return request;
            if (request.asset is TextAsset asset)
            {
                byte[] bytes = asset.bytes;
                Resources.UnloadAsset(asset);
                Task<CellFile> reading = Task.Run(() => CellFile.Read(bytes));
                while (!reading.IsCompleted) yield return null;
                if (reading.IsFaulted) Debug.LogException(reading.Exception);
                else PlaceFar(cell, reading.Result);
            }
            cell.Far = true;
            cell.FarLoad = null;
            farLoads--;
        }

        void PlaceFar(Cell cell, CellFile file)
        {
            foreach (CellFile.Shape shape in file.Shapes)
            {
                bool old = shape.Kind == CellFile.Kind.FarWestminster;
                GameObject part = Holder(cell, old ? "Westminster from afar" : "From afar");
                part.layer = backdropLayer;
                part.transform.localPosition = file.Centre;
                Mesh mesh = shape.Build(part.name);
                mesh.UploadMeshData(true);
                cell.FarMeshes.Add(mesh);
                part.AddComponent<MeshFilter>().sharedMesh = mesh;
                var look = part.AddComponent<MeshRenderer>();
                look.sharedMaterials = Array.ConvertAll(shape.Materials, Named);
                look.shadowCastingMode = ShadowCastingMode.Off;
                if (old) cell.OldObject = part;
                else cell.FarObject = part;
            }
            Show(cell);
        }

        void DropFar(Cell cell)
        {
            cell.Far = false;
            if (cell.FarObject) Destroy(cell.FarObject);
            if (cell.OldObject) Destroy(cell.OldObject);
            cell.FarObject = cell.OldObject = null;
            foreach (Mesh mesh in cell.FarMeshes) Destroy(mesh);
            cell.FarMeshes.Clear();
        }

        // ------------------------------------------------------------ street furniture

        /// <summary>Puts out what is near and takes in what isn't, using the same few hundred objects over and over. Returns how many new ones it put out.</summary>
        int FurnishAll(Vector3 focus, int most)
        {
            int done = 0;
            foreach (Cell cell in queue)
            {
                if (!cell.Near) continue;
                foreach (Placed placed in cell.Props)
                {
                    bool tree = placed.Prop.Kind is >= 5 and <= 10;        // seen from further off: they are there as long as their square is
                    float dx = placed.Prop.At.x - focus.x, dz = placed.Prop.At.z - focus.z, away = dx * dx + dz * dz;
                    if (placed.Object)
                    {
                        if (!tree && away > PropsOut * PropsOut) PutAway(placed);
                    }
                    else if (tree || away < PropsIn * PropsIn)
                    {
                        if (!PutOut(placed)) continue;
                        if (++done >= most) return done;
                    }
                }
            }
            return done;
        }

        bool PutOut(Placed placed)
        {
            CellFile.Prop prop = placed.Prop;
            if (!prefabs[prop.Kind]) return false;
            GameObject thing = null;
            while (!thing && spare[prop.Kind].Count > 0) thing = spare[prop.Kind].Pop();
            Quaternion facing = Quaternion.Euler(0f, prop.Turn, 0f);
            if (thing) thing.transform.SetPositionAndRotation(prop.At, facing);
            else thing = Instantiate(prefabs[prop.Kind], prop.At, facing, store);
            if (prop.Kind is >= 8 and <= 10) thing.transform.localScale = Vector3.one * (0.85f + 0.3f * Mathf.Repeat(prop.At.x * 0.37f + prop.At.z * 0.73f, 1f));      // no two planes the same size
            if (prop.Junction >= 0 && thing.TryGetComponent(out SignalHead light)) light.Assign(prop.Junction, prop.Axis);
            thing.SetActive(true);
            placed.Object = thing;
            return true;
        }

        void PutAway(Placed placed)
        {
            if (!placed.Object) return;
            placed.Object.SetActive(false);
            spare[placed.Prop.Kind].Push(placed.Object);
            placed.Object = null;
        }
    }
}
