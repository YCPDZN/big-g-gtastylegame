using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;
using Object = UnityEngine.Object;

namespace BigG.EditorTools
{
    /// <summary>
    /// The open world around Threadneedless Street: the city model, its props, the cars, the people and the
    /// systems that run them. The geometry and the JSON that goes with it come from Tools/Blender.
    /// </summary>
    static partial class MenuSceneBuilder
    {
        const int VehicleLayer = 11;
        const string CityFolder = Root + "Environment/City/";
        const string PropFolder = CityFolder + "Props/";
        const string VehicleFolder = Root + "Vehicles/";
        const string WorldVersionFile = Root + "Settings/World.version";
        const string WorldVersion = "westminster 1";

        static readonly string[] Facades = { "FacadeStock", "FacadeRed", "FacadeStucco", "FacadeGlass", "FacadeGlassBlue", "FacadeStone", "FacadeConcrete", "FacadeWarehouse" };
        static readonly string[] PropNames = { "TreeA", "TreeB", "TreeC", "StreetLamp", "RiverLamp", "TrafficSignal", "Bench", "Bin", "Railing" };

        // name, mass (kg), top speed (m/s), acceleration (m/s²), how often it turns up in traffic, its own paint (taxis and vans keep theirs)
        static readonly (string name, string title, float mass, float speed, float accel, float weight, Color? ownPaint)[] Cars =
        {
            ("Hatch", "Hatchback", 1150f, 42f, 7f, 3f, null),
            ("Saloon", "Saloon", 1450f, 48f, 7.5f, 3f, null),
            ("Cab", "Black cab", 1900f, 40f, 6f, 2f, new Color(.025f, .025f, .028f)),
            ("Van", "Van", 2300f, 36f, 5f, 1.4f, new Color(.82f, .82f, .80f)),
            ("Sports", "Sports car", 1350f, 62f, 10.5f, 0.6f, null),
        };

        // Lighter than the real thing (12 tonnes) so it sits right on the same springs as the cars.
        static readonly (string name, string title, float mass, float speed, float accel, float weight, Color? ownPaint)[] BusSpecs =
        {
            ("Bus", "Double-decker", 3400f, 26f, 3.6f, 2.2f, new Color(.55f, .012f, .012f).gamma),
        };

        static bool WorldIsCurrent => File.Exists(WorldVersionFile) && File.ReadAllText(WorldVersionFile).Trim() == WorldVersion;

        static void MarkWorldCurrent() => File.WriteAllText(WorldVersionFile, WorldVersion + "\n");

        // ------------------------------------------------------------------ import

        static void ImportCity()
        {
            foreach (string file in Directory.GetFiles(Root + "Textures/City"))
            {
                string path = file.Replace('\\', '/');
                if (path.EndsWith(".meta")) continue;
                if (path.EndsWith("_Normal.png")) Texture(path, TextureImporterType.NormalMap, 2048);
                else if (path.EndsWith("_Mask.png")) Texture(path, TextureImporterType.Default, 1024, linear: true);
                else if (path.EndsWith("Leaves_BaseColor.png")) Texture(path, TextureImporterType.Default, 1024, clamp: false);
                else Texture(path, TextureImporterType.Default, 2048);
            }
            var leaves = (TextureImporter)AssetImporter.GetAtPath(Root + "Textures/City/Leaves_BaseColor.png");
            leaves.alphaIsTransparency = true;
            leaves.mipMapsPreserveCoverage = true;
            leaves.alphaTestReferenceValue = 0.5f;
            leaves.SaveAndReimport();
            Texture(Root + "UI/Map.png", TextureImporterType.Default, 4096, clamp: true, mips: false);
            Texture(Root + "UI/Radar_Arrow.png", TextureImporterType.Default, 64, clamp: true, mips: false, compressed: false);

            foreach (string model in new[] { CityFolder + "Lundown.fbx", CityFolder + "Lundown_Props.fbx", VehicleFolder + "Vehicles.fbx" })
            {
                var importer = (ModelImporter)AssetImporter.GetAtPath(model);
                importer.materialImportMode = ModelImporterMaterialImportMode.None;
                importer.animationType = ModelImporterAnimationType.None;
                importer.importTangents = ModelImporterTangents.CalculateMikk;
                importer.importCameras = false;
                importer.importLights = false;
                importer.SaveAndReimport();
            }
        }

        // ------------------------------------------------------------------ materials

        static void CityMaterials(Dictionary<string, Material> all, LitMaker lit)
        {
            const string t = "Textures/City/";
            Texture2D Tex(string name) => AssetDatabase.LoadAssetAtPath<Texture2D>(Root + name);

            void Glow(Material m, string map, float strength)
            {
                m.SetTexture("_EmissionMap", Tex(map));
                m.SetColor("_EmissionColor", Color.white * strength);
                m.EnableKeyword("_EMISSION");
                m.globalIlluminationFlags = MaterialGlobalIlluminationFlags.None;
            }

            foreach (string facade in Facades)
                Glow(lit(facade, Color.white, 1f, 0f, t + facade + "_BaseColor.jpg", t + facade + "_Normal.png", t + facade + "_Mask.png"), t + facade + "_Emission.png", 1.6f);
            Glow(lit("Shopfront", Color.white, 1f, 0f, t + "Shopfront_BaseColor.jpg", t + "Shopfront_Normal.png", t + "Shopfront_Mask.png"), t + "Shopfront_Emission.png", 2.2f);
            foreach (string surface in new[] { "Paving", "Grass", "Gravel", "RoofFlat", "Concrete", "Bark" })
                lit(surface, Color.white, 1f, 0f, t + surface + "_BaseColor.jpg", t + surface + "_Normal.png", t + surface + "_Mask.png");
            lit("CityRoofSlate", Color.white, 1f, 0f, t + "RoofSlate_BaseColor.jpg", t + "RoofSlate_Normal.png", t + "RoofSlate_Mask.png");
            lit("Foliage", Linear(.55f, .85f, .45f), 0.15f, 0f, t + "Grass_BaseColor.jpg");
            lit("MetalGrey", Linear(.32f, .33f, .34f), 0.55f, 0.6f);
            lit("PondWater", Linear(.01f, .018f, .022f), 0.96f);

            Material leaves = lit("Leaves", Color.white, 0.25f, 0f, t + "Leaves_BaseColor.png");
            leaves.SetFloat("_AlphaClip", 1f);
            leaves.SetFloat("_Cutoff", 0.5f);
            leaves.EnableKeyword("_ALPHATEST_ON");
            leaves.SetFloat("_Cull", (float)CullMode.Off);
            leaves.renderQueue = (int)RenderQueue.AlphaTest;
            leaves.SetOverrideTag("RenderType", "TransparentCutout");

            foreach ((string name, Color colour) in new[] { ("SignalRed", Linear(.10f, .01f, .01f)), ("SignalAmber", Linear(.10f, .05f, .0f)), ("SignalGreen", Linear(.0f, .08f, .04f)) })
            {
                Material lens = lit(name, colour, 0.9f);
                lens.SetColor("_EmissionColor", Color.black);
                lens.EnableKeyword("_EMISSION");
            }

            // Cars
            lit("CarPaint", Color.white, 0.86f, 0.45f);
            lit("CarTrim", Linear(.02f, .02f, .022f), 0.45f);
            lit("CarChrome", Linear(.8f, .8f, .82f), 0.92f, 1f);
            lit("CarPlate", Linear(.85f, .8f, .2f), 0.4f);
            lit("CarRubber", Linear(.025f, .025f, .025f), 0.2f);
            lit("CarRim", Linear(.55f, .56f, .58f), 0.75f, 1f);
            foreach ((string name, Color colour) in new[] { ("CarHead", Linear(.8f, .8f, .78f)), ("CarTail", Linear(.35f, .01f, .01f)), ("CarSign", Linear(.9f, .55f, .1f)) })
            {
                Material lamp = lit(name, colour, 0.9f);
                lamp.SetColor("_EmissionColor", Color.black);
                lamp.EnableKeyword("_EMISSION");
            }
            Material glass = lit("CarGlass", new Color(0.05f, 0.06f, 0.07f, 0.42f), 0.96f);
            glass.SetFloat("_Surface", 1f);
            glass.SetFloat("_Blend", 0f);
            glass.SetFloat("_SrcBlend", (float)BlendMode.SrcAlpha);
            glass.SetFloat("_DstBlend", (float)BlendMode.OneMinusSrcAlpha);
            glass.SetFloat("_SrcBlendAlpha", (float)BlendMode.One);
            glass.SetFloat("_DstBlendAlpha", (float)BlendMode.OneMinusSrcAlpha);
            glass.SetFloat("_ZWrite", 0f);
            glass.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
            glass.renderQueue = (int)RenderQueue.Transparent;
            glass.SetOverrideTag("RenderType", "Transparent");

            Material sky = NewMaterial("DaySky", "Skybox/Procedural");
            sky.SetFloat("_SunDisk", 2f);
            sky.SetFloat("_SunSize", 0.035f);
            sky.SetFloat("_SunSizeConvergence", 6f);
            sky.SetFloat("_AtmosphereThickness", 1.15f);
            sky.SetColor("_SkyTint", new Color(.48f, .52f, .58f));
            sky.SetColor("_GroundColor", new Color(.30f, .31f, .33f));
            sky.SetFloat("_Exposure", 1.15f);
            all["DaySky"] = sky;

            foreach (Material m in all.Values)
                if (m.shader.name == "Universal Render Pipeline/Lit") m.enableInstancing = true;
        }

        /// <summary>Which material each part of the city model gets: its name after the tile prefix.</summary>
        static string CityMaterialFor(string part) => part.Substring(part.IndexOf('_') + 1) switch
        {
            "RoofSlate" => "CityRoofSlate",
            string same => same
        };

        static string CarMaterialFor(string part) => part switch
        {
            "Paint" => "CarPaint",
            "Glass" => "CarGlass",
            "Trim" => "CarTrim",
            "Chrome" => "CarChrome",
            "Head" => "CarHead",
            "Tail" => "CarTail",
            "Plate" => "CarPlate",
            "TaxiSign" => "CarSign",
            _ => "CarTrim"
        };

        // ------------------------------------------------------------------ the city

        static Transform BuildCity(Dictionary<string, Material> materials)
        {
            var city = (GameObject)PrefabUtility.InstantiatePrefab(AssetDatabase.LoadAssetAtPath<GameObject>(CityFolder + "Lundown.fbx"));
            city.name = "Lundown";
            foreach (MeshRenderer part in city.GetComponentsInChildren<MeshRenderer>())
            {
                string material = CityMaterialFor(part.name);
                part.sharedMaterial = materials[material];
                bool flat = material is "Road" or "Paving" or "Grass" or "Gravel" or "PaintWhite" or "PaintYellow" or "Water" or "PondWater";
                part.shadowCastingMode = flat ? ShadowCastingMode.Off : ShadowCastingMode.On;
                if (material is "Water" or "PondWater") part.gameObject.layer = 4;
                else if (material is not ("PaintWhite" or "PaintYellow")) part.gameObject.AddComponent<MeshCollider>();
                GameObjectUtility.SetStaticEditorFlags(part.gameObject, StaticEditorFlags.BatchingStatic | StaticEditorFlags.OccluderStatic | StaticEditorFlags.OccludeeStatic | StaticEditorFlags.ReflectionProbeStatic);
            }
            return city.transform;
        }

        static Dictionary<string, GameObject> BuildPropPrefabs(Dictionary<string, Material> materials)
        {
            Directory.CreateDirectory(PropFolder);
            var made = new Dictionary<string, GameObject>();
            var model = (GameObject)PrefabUtility.InstantiatePrefab(AssetDatabase.LoadAssetAtPath<GameObject>(CityFolder + "Lundown_Props.fbx"));
            PrefabUtility.UnpackPrefabInstance(model, PrefabUnpackMode.Completely, InteractionMode.AutomatedAction);
            foreach (string name in PropNames)
            {
                Transform source = model.transform.Find(name);
                if (!source) continue;
                var root = new GameObject(name) { layer = PropLayer };
                source.SetParent(root.transform, true);
                foreach (MeshRenderer part in root.GetComponentsInChildren<MeshRenderer>())
                {
                    string material = part.name.Substring(part.name.IndexOf('_') + 1);
                    part.sharedMaterial = materials[material];
                    part.gameObject.layer = PropLayer;
                    bool glows = material is "LampGlow" or "LanternGlow" or "SignalRed" or "SignalAmber" or "SignalGreen";
                    part.shadowCastingMode = glows ? ShadowCastingMode.Off : ShadowCastingMode.On;
                }
                foreach (Transform t in root.GetComponentsInChildren<Transform>()) t.gameObject.layer = PropLayer;

                switch (name)
                {
                    case "TreeA":
                    case "TreeB":
                    case "TreeC":
                        Capsule(root, 0.3f, 6f);
                        break;
                    case "StreetLamp":
                        Capsule(root, 0.14f, 8f);
                        Halo(root.transform, materials["LampHalo"], new Vector3(-1.7f, 7.6f, 0f), 3.4f);
                        break;
                    case "RiverLamp":
                        Capsule(root, 0.16f, 4.4f);
                        Halo(root.transform, materials["LampHalo"], new Vector3(0f, 4f, 0f), 2.6f);
                        break;
                    case "TrafficSignal":
                        Capsule(root, 0.12f, 3.4f);
                        root.AddComponent<SignalHead>();
                        break;
                    default:
                        Bounds b = Encapsulate(root);
                        var box = root.AddComponent<BoxCollider>();
                        box.center = root.transform.InverseTransformPoint(b.center);
                        box.size = b.size;
                        break;
                }
                Cull(root, name == "StreetLamp" ? 0.02f : 0.014f);
                made[name] = PrefabUtility.SaveAsPrefabAsset(root, PropFolder + name + ".prefab");
                Object.DestroyImmediate(root);
            }
            Object.DestroyImmediate(model);
            return made;
        }

        /// <summary>Stops drawing a prop once it is smaller than this fraction of the screen's height.</summary>
        static void Cull(GameObject root, float smallest)
        {
            var group = root.AddComponent<LODGroup>();
            group.SetLODs(new[] { new LOD(smallest, root.GetComponentsInChildren<Renderer>()) });
            group.RecalculateBounds();
        }

        static void Capsule(GameObject root, float radius, float height)
        {
            var capsule = root.AddComponent<CapsuleCollider>();
            capsule.radius = radius;
            capsule.height = height;
            capsule.center = new Vector3(0f, height * 0.5f, 0f);
        }

        static void Halo(Transform parent, Material material, Vector3 at, float size)
        {
            GameObject halo = GameObject.CreatePrimitive(PrimitiveType.Quad);
            halo.name = "Halo";
            Object.DestroyImmediate(halo.GetComponent<Collider>());
            halo.layer = PropLayer;
            halo.transform.SetParent(parent, false);
            halo.transform.localPosition = at;
            halo.transform.localScale = Vector3.one * size;
            var renderer = halo.GetComponent<MeshRenderer>();
            renderer.sharedMaterial = material;
            renderer.shadowCastingMode = ShadowCastingMode.Off;
            halo.AddComponent<Billboard>();
        }

        static Bounds Encapsulate(GameObject root, System.Func<Renderer, bool> include = null)
        {
            Renderer[] renderers = root.GetComponentsInChildren<Renderer>().Where(r => include == null || include(r)).ToArray();
            Bounds b = renderers[0].bounds;
            foreach (Renderer r in renderers) b.Encapsulate(r.bounds);
            return b;
        }

        static void PlaceProps(Dictionary<string, GameObject> prefabs, CityData data)
        {
            var parent = new GameObject("Props").transform;
            var groups = new Dictionary<string, Transform>();
            var random = new System.Random(1912);
            var signals = new List<(Vector3, int)>();
            for (int j = 0; j < data.junctions.Length; j++)
                if (data.junctions[j].sig) signals.Add((new Vector3(data.junctions[j].p[0], 0f, data.junctions[j].p[2]), j));

            foreach (CityData.PropData prop in data.props)
            {
                if (!prefabs.TryGetValue(prop.t, out GameObject prefab)) continue;
                if (!groups.TryGetValue(prop.t, out Transform group))
                {
                    group = new GameObject(prop.t + "s").transform;
                    group.SetParent(parent);
                    groups[prop.t] = group;
                }
                var placed = (GameObject)PrefabUtility.InstantiatePrefab(prefab, group);
                placed.transform.SetPositionAndRotation(new Vector3(prop.p[0], prop.p[1], prop.p[2]), Quaternion.Euler(0f, prop.r, 0f));
                if (prop.t.StartsWith("Tree")) placed.transform.localScale = Vector3.one * (0.85f + 0.3f * (float)random.NextDouble());
                GameObjectUtility.SetStaticEditorFlags(placed, StaticEditorFlags.BatchingStatic | StaticEditorFlags.OccludeeStatic);

                if (prop.t == "TrafficSignal")
                {
                    // Which junction it belongs to, and which way it faces: poles on the north and south arms turn
                    // to face the north-south traffic.
                    Vector3 at = placed.transform.position;
                    int junction = signals.OrderBy(s => (s.Item1 - at).sqrMagnitude).First().Item2;
                    int axis = Mathf.Abs(Mathf.Sin(prop.r * Mathf.Deg2Rad)) > 0.7f ? 0 : 1;
                    Renderer Lens(string colour) => placed.GetComponentsInChildren<Renderer>().First(r => r.name.EndsWith(colour));
                    placed.GetComponent<SignalHead>().Configure(Lens("SignalGreen"), Lens("SignalAmber"), Lens("SignalRed"), junction, axis);
                    GameObjectUtility.SetStaticEditorFlags(placed, (StaticEditorFlags)0);
                }
            }
        }

        // ------------------------------------------------------------------ cars

        static TrafficSystem.Model[] BuildVehicles(Dictionary<string, Material> materials) => BuildVehicles(materials, VehicleFolder + "Vehicles.fbx", Cars);

        static TrafficSystem.Model[] BuildVehicles(Dictionary<string, Material> materials, string file,
                                                   (string name, string title, float mass, float speed, float accel, float weight, Color? ownPaint)[] specs)
        {
            var physics = LoadOrCreate(VehicleFolder + "Bodywork.asset", () => new PhysicsMaterial("Bodywork"));
            physics.dynamicFriction = 0.25f;
            physics.staticFriction = 0.25f;
            physics.bounciness = 0.05f;
            physics.frictionCombine = PhysicsMaterialCombine.Minimum;
            EditorUtility.SetDirty(physics);

            var models = new List<TrafficSystem.Model>();
            var source = (GameObject)PrefabUtility.InstantiatePrefab(AssetDatabase.LoadAssetAtPath<GameObject>(file));
            PrefabUtility.UnpackPrefabInstance(source, PrefabUnpackMode.Completely, InteractionMode.AutomatedAction);
            foreach (var spec in specs)
            {
                Transform node = source.transform.Find(spec.name);
                if (!node) continue;
                var root = new GameObject(spec.name) { layer = VehicleLayer };
                foreach (Transform child in node.Cast<Transform>().ToArray()) child.SetParent(root.transform, true);

                var paint = new List<Renderer>();
                var heads = new List<Renderer>();
                var tails = new List<Renderer>();
                var signs = new List<Renderer>();
                var wheels = new List<VehicleController.Wheel>();
                foreach (MeshRenderer part in root.GetComponentsInChildren<MeshRenderer>())
                {
                    part.gameObject.layer = VehicleLayer;
                    string kind = part.name.Substring(spec.name.Length + 1);
                    if (kind.StartsWith("Wheel"))
                    {
                        part.sharedMaterials = kind.EndsWith("_Rim") ? new[] { materials["CarTrim"], materials["CarRim"] } : new[] { materials["CarRubber"] };
                        if (!kind.EndsWith("_Rim"))
                            wheels.Add(new VehicleController.Wheel { visual = part.transform, radius = part.bounds.extents.y, front = kind[5] == 'F' });
                        continue;
                    }
                    part.sharedMaterial = materials[CarMaterialFor(kind)];
                    part.shadowCastingMode = kind is "Glass" ? ShadowCastingMode.Off : ShadowCastingMode.On;
                    if (kind == "Paint") paint.Add(part);
                    if (kind == "Head") heads.Add(part);
                    if (kind == "Tail") tails.Add(part);
                    if (kind == "TaxiSign") signs.Add(part);
                }

                // Two boxes: the body up to the window line, and the cabin above it.
                Bounds body = Encapsulate(root, r => !r.name.Contains("Wheel"));
                Bounds cabin = Encapsulate(root, r => r.name.EndsWith("_Glass"));
                float floor = 0.3f;
                var lower = root.AddComponent<BoxCollider>();
                lower.center = new Vector3(body.center.x, (floor + cabin.min.y) * 0.5f, body.center.z);
                lower.size = new Vector3(body.size.x * 0.97f, cabin.min.y - floor, body.size.z * 0.98f);
                lower.sharedMaterial = physics;
                var upper = root.AddComponent<BoxCollider>();
                upper.center = new Vector3(cabin.center.x, (cabin.min.y + body.max.y) * 0.5f, cabin.center.z);
                upper.size = new Vector3(cabin.size.x * 0.92f, body.max.y - cabin.min.y, cabin.size.z * 0.9f);
                upper.sharedMaterial = physics;

                // Right-hand drive. The seat is where Big G's feet go; the driving pose sits his hips 0.47 m above it.
                var seat = new GameObject("Driver Seat").transform;
                seat.SetParent(root.transform, false);
                seat.localPosition = new Vector3(body.extents.x * 0.4f, spec.name == "Bus" ? 0.5f : cabin.min.y - 0.87f, cabin.max.z - Mathf.Min(cabin.size.z * 0.42f, 1.5f));

                var rigidbody = root.AddComponent<Rigidbody>();
                rigidbody.mass = spec.mass;
                var car = root.AddComponent<VehicleController>();
                car.Configure(spec.title, wheels.ToArray(), paint.ToArray(), heads.ToArray(), tails.ToArray(), signs.ToArray(), seat,
                              body.size.x, body.size.z, 1 | (1 << RiversideLayer), spec.speed, spec.accel, spec.mass, spec.ownPaint ?? Color.white);

                GameObject prefab = PrefabUtility.SaveAsPrefabAsset(root, VehicleFolder + spec.name + ".prefab");
                Object.DestroyImmediate(root);
                models.Add(new TrafficSystem.Model { prefab = prefab.GetComponent<VehicleController>(), weight = spec.weight, keepsPaint = spec.ownPaint.HasValue });
            }
            Object.DestroyImmediate(source);
            return models.ToArray();
        }

        // ------------------------------------------------------------------ people

        static Pedestrian BuildPedestrian(Material skin, RuntimeAnimatorController locomotion)
        {
            var person = new GameObject("Lundoner") { layer = CharacterLayer };
            GameObject body = PlaceCharacter(skin, locomotion);
            body.transform.SetParent(person.transform, false);
            foreach (SkinnedMeshRenderer r in body.GetComponentsInChildren<SkinnedMeshRenderer>()) r.updateWhenOffscreen = false;
            var animator = body.GetComponent<Animator>();
            animator.cullingMode = AnimatorCullingMode.CullUpdateTransforms;
            var capsule = person.AddComponent<CapsuleCollider>();
            capsule.isTrigger = true;
            capsule.radius = 0.35f;
            capsule.height = 1.8f;
            capsule.center = new Vector3(0f, 0.9f, 0f);
            var rigidbody = person.AddComponent<Rigidbody>();
            rigidbody.isKinematic = true;
            rigidbody.useGravity = false;
            person.AddComponent<Pedestrian>().Configure(animator, body.transform);
            GameObject prefab = PrefabUtility.SaveAsPrefabAsset(person, Root + "Characters/BigG/Lundoner.prefab");
            Object.DestroyImmediate(person);
            return prefab.GetComponent<Pedestrian>();
        }

        // ------------------------------------------------------------------ putting it together

        /// <summary>Everything the open world adds to the Lundown scene once the street, the river and the player are in.</summary>
        static void BuildOpenWorld(Dictionary<string, Material> materials, RuntimeAnimatorController locomotion, PlayerController player, Camera camera,
                                   GameObject bigG, ParticleSystem rain, Transform lights, Light moon)
        {
            var json = AssetDatabase.LoadAssetAtPath<TextAsset>(CityFolder + "Lundown.json");
            CityData data = CityData.Parse(json.text);

            BuildCity(materials);
            PlaceProps(BuildPropPrefabs(materials), data);

            // Invisible walls round the edge of the world, well up the hills, and a rail along the river.
            var bounds = new GameObject("World Edge").transform;
            float x0 = data.bounds[0] - 110f, z0 = data.bounds[1] - 30f, x1 = data.bounds[2] + 110f, z1 = data.bounds[3] + 110f;
            Edge(bounds, "West", new Vector3(x0, 40f, (z0 + z1) * 0.5f), new Vector3(2f, 200f, z1 - z0));
            Edge(bounds, "East", new Vector3(x1, 40f, (z0 + z1) * 0.5f), new Vector3(2f, 200f, z1 - z0));
            Edge(bounds, "South", new Vector3((x0 + x1) * 0.5f, 40f, z1), new Vector3(x1 - x0, 200f, 2f));
            Edge(bounds, "River", new Vector3(0f, 2f, -3.4f), new Vector3(1520f, 8f, 1f));

            // Systems
            var world = new GameObject("Lundown Systems");
            world.AddComponent<City>().Configure(json, player);
            Light sun = new GameObject("Sun").AddComponent<Light>();
            sun.transform.SetParent(world.transform);
            sun.type = LightType.Directional;
            sun.shadows = LightShadows.Soft;
            sun.shadowBias = 0.05f;
            sun.shadowNormalBias = 0.4f;

            string[] lamps = { "LampGlow", "LanternGlow", "BeaconGlow", "WindowLit", "ShopInterior", "PhoneGlow", "PhoneSign", "WheelGlow", "BusWindows", "City", "Glass", "ClockFace", "Stone" };
            string[] silhouettes = { "City", "CityDark", "Glass", "Slate", "DomeLead", "BridgeSteel", "Stone", "WheelSpoke" };
            Light[] nightLights = lights.GetComponentsInChildren<Light>().Where(l => l != moon).ToArray();
            ReflectionProbe[] probes = Object.FindObjectsByType<ReflectionProbe>(FindObjectsSortMode.None);
            foreach (ReflectionProbe probe in probes) probe.refreshMode = ReflectionProbeRefreshMode.ViaScripting;
            world.AddComponent<DayNight>().Configure(sun, moon, materials["DaySky"], materials["Sky"],
                Facades.Append("Shopfront").Select(f => materials[f]).ToArray(), lamps.Select(l => materials[l]).ToArray(),
                materials["LampHalo"], nightLights, silhouettes.Select(s => materials[s]).ToArray(), probes);
            world.AddComponent<Weather>().Configure(rain, new[] { "Road", "Quay", "Paving", "Concrete", "RoofFlat", "CityRoofSlate", "Gravel" }.Select(m => materials[m]).ToArray());
            var pool = new GameObject("Street Light Pool").AddComponent<StreetLightPool>();
            pool.transform.SetParent(world.transform);

            var traffic = new GameObject("Traffic").AddComponent<TrafficSystem>();
            traffic.transform.SetParent(world.transform);
            traffic.Configure(BuildVehicles(materials), 1 << VehicleLayer, (1 << VehicleLayer) | (1 << CharacterLayer));
            var people = new GameObject("People").AddComponent<PedestrianSystem>();
            people.transform.SetParent(world.transform);
            people.Configure(BuildPedestrian(materials["BigG"], locomotion));

            // Big G's rig fixes: feet on the ground, leaning into turns, looking about.
            Transform Bone(string name) => bigG.GetComponentsInChildren<Transform>().First(t => t.name == name);
            bigG.AddComponent<ProceduralRig>().Configure(player, player.transform,
                new[] { "Hips", "Spine", "Neck", "Head", "LeftUpperLeg", "LeftLowerLeg", "LeftFoot", "RightUpperLeg", "RightLowerLeg", "RightFoot" }.Select(Bone).ToArray(), 1);

            camera.farClipPlane = 2600f;
        }

        static void Edge(Transform parent, string name, Vector3 centre, Vector3 size)
        {
            var edge = new GameObject(name) { isStatic = true };
            edge.transform.SetParent(parent);
            edge.transform.position = centre;
            edge.AddComponent<BoxCollider>().size = size;
        }
    }
}
