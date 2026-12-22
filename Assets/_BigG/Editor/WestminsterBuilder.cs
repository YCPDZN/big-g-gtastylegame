using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Animations;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.UIElements;
using Object = UnityEngine.Object;

namespace BigG.EditorTools
{
    /// <summary>
    /// Builds Westminster.unity: the real streets round Parliament, from the model and data that Tools/Blender writes.
    /// Unity's axes are the map's: +x is east, +z is north, and the origin is Big Ben.
    /// </summary>
    static partial class MenuSceneBuilder
    {
        const string WestminsterScene = Root + "Scenes/Westminster.unity";
        const string WestminsterFolder = Root + "Environment/Westminster/";
        const int RiversideLayer = 12;      // solid, and mirrored in the Thames
        const float ThamesHeight = -4.2f;

        static readonly string[] WestminsterFacades = { "FacadePortland", "FacadeGothic", "FacadeTower", "FacadeAbbey", "FacadeBanded", "FacadeBronze" };
        static readonly string[] WestminsterProps = { "PlaneA", "PlaneB", "PlaneC", "PhoneBox", "BusStop", "BusShelter", "FlagPole", "DolphinLamp", "Bollard", "Barrier" };

        /// <summary>For a project that already has its menu: adds Westminster and points New Game at it.</summary>
        static void AddWestminster()
        {
            if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            foreach (string folder in new[] { "Scenes", "Settings", "Materials" }) Directory.CreateDirectory(Root + folder);
            AssetDatabase.Refresh();
            NameLayers();
            ImportSettings();
            Dictionary<string, Material> materials = BuildMaterials();
            BuildPanel();
            BuildWestminsterScene(materials, BuildLocomotion());

            // Re-importing Big G gave his idle clip a new id, so point the menu's animator at it again.
            var menuAnimator = AssetDatabase.LoadAssetAtPath<AnimatorController>(Root + "Characters/BigG/BigG.controller");
            menuAnimator.layers[0].stateMachine.defaultState.motion = AssetDatabase.LoadAllAssetsAtPath(Root + "Characters/BigG/BigG.fbx").OfType<AnimationClip>().First(c => c.name == "Idle");
            EditorUtility.SetDirty(menuAnimator);

            ListScenes();
            var menu = EditorSceneManager.OpenScene(MenuScene);
            foreach (MainMenuController controller in Object.FindObjectsByType<MainMenuController>(FindObjectsSortMode.None))
            {
                var so = new SerializedObject(controller);
                so.FindProperty("worldScene").stringValue = Path.GetFileNameWithoutExtension(WestminsterScene);
                so.ApplyModifiedPropertiesWithoutUndo();
            }
            EditorSceneManager.MarkSceneDirty(menu);
            EditorSceneManager.SaveScene(menu);
            MarkWorldCurrent();
            AssetDatabase.SaveAssets();
            Debug.Log("BIG G: Westminster is ready. Press Play, then New Game.");
        }

        // ------------------------------------------------------------------ import

        static void ImportWestminster()
        {
            var leaves = (TextureImporter)AssetImporter.GetAtPath(Root + "Textures/City/PlaneLeaves_BaseColor.png");
            leaves.alphaIsTransparency = true;
            leaves.mipMapsPreserveCoverage = true;
            leaves.alphaTestReferenceValue = 0.5f;
            leaves.SaveAndReimport();
            Texture(Root + "Textures/Clock_Dial.png", TextureImporterType.Default, 1024, clamp: true);
            Texture(Root + "Textures/Rose_Window.png", TextureImporterType.Default, 512, clamp: true);
            Texture(Root + "Textures/Flag_Union.png", TextureImporterType.Default, 512, clamp: true);
            Texture(Root + "Textures/Signs.png", TextureImporterType.Default, 4096, clamp: true);
            Texture(Root + "UI/Map_Westminster.png", TextureImporterType.Default, 4096, clamp: true, mips: false);

            foreach (string model in new[] { "Westminster.fbx", "Westminster_Landmarks.fbx", "Westminster_Props.fbx" }.Select(f => WestminsterFolder + f).Append(VehicleFolder + "Bus.fbx"))
            {
                var importer = (ModelImporter)AssetImporter.GetAtPath(model);
                importer.materialImportMode = ModelImporterMaterialImportMode.None;
                importer.animationType = ModelImporterAnimationType.None;
                importer.importTangents = ModelImporterTangents.CalculateMikk;
                importer.importCameras = false;
                importer.importLights = false;
                importer.preserveHierarchy = true;      // the bus is one object: keep it, rather than folding it into the file
                importer.SaveAndReimport();
            }
        }

        // ------------------------------------------------------------------ materials

        static void WestminsterMaterials(Dictionary<string, Material> all, LitMaker lit)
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

            foreach (string facade in WestminsterFacades)
                Glow(lit(facade, Color.white, 1f, 0f, t + facade + "_BaseColor.jpg", t + facade + "_Normal.png", t + facade + "_Mask.png"), t + facade + "_Emission.png", 1.6f);
            Glow(lit("ClockDial", Color.white, 0.5f, 0f, "Textures/Clock_Dial.png"), "Textures/Clock_Dial.png", 1.5f);
            Glow(lit("RoseWindow", Color.white, 0.6f, 0f, "Textures/Rose_Window.png"), "Textures/Rose_Window.png", 0.8f);

            // Cut stone: one texture, four quarries.
            foreach ((string name, Color colour) in new[] { ("Limestone", Linear(.86f, .72f, .50f)), ("Portland", Linear(.97f, .94f, .88f)), ("AbbeyStone", Linear(.88f, .83f, .71f)), ("Ashlar", Linear(.72f, .70f, .67f)) })
                lit(name, colour, 1f, 0f, t + "Ashlar_BaseColor.jpg", t + "Ashlar_Normal.png", t + "Ashlar_Mask.png");
            lit("RoadRed", Color.white, 1f, 0f, t + "RoadRed_BaseColor.jpg", "Textures/Road_Normal.png", "Textures/Road_MetallicSmoothness.png");
            lit("FlagUnion", Color.white, 0.12f, 0f, "Textures/Flag_Union.png");
            lit("Signs", Color.white, 0.35f, 0f, "Textures/Signs.png");

            lit("Marble", Linear(.74f, .72f, .68f), 0.62f);
            lit("Gold", Linear(.83f, .56f, .16f), 0.78f, 1f);
            lit("Brass", Linear(.75f, .50f, .18f), 0.78f, 1f);
            lit("Bronze", Linear(.055f, .06f, .045f), 0.5f, 0.6f);
            lit("CastIron", Linear(.055f, .06f, .065f), 0.5f, 0.3f);
            lit("LeadRoof", Linear(.17f, .185f, .20f), 0.42f, 0.2f);
            lit("DomeGreen", Linear(.20f, .36f, .30f), 0.35f);
            lit("WhiteSteel", Linear(.80f, .81f, .82f), 0.65f);
            lit("BridgeGreen", Linear(.10f, .24f, .15f), 0.55f);
            lit("BridgeRed", Linear(.38f, .05f, .05f), 0.55f);
            lit("PaleBlue", Linear(.46f, .60f, .66f), 0.45f);
            lit("BrickBlack", Linear(.028f, .027f, .028f), 0.28f);
            lit("HandBlue", Linear(.012f, .02f, .06f), 0.5f);
            lit("BusPaint", Linear(.55f, .012f, .012f), 0.8f, 0.1f);
            lit("BarrierRed", Linear(.65f, .03f, .02f), 0.45f);
            lit("PhoneInside", Linear(.25f, .22f, .16f), 0.4f);

            Material leaves = lit("PlaneLeaves", Color.white, 0.2f, 0f, t + "PlaneLeaves_BaseColor.png");
            leaves.SetFloat("_AlphaClip", 1f);
            leaves.SetFloat("_Cutoff", 0.5f);
            leaves.EnableKeyword("_ALPHATEST_ON");
            leaves.SetFloat("_Cull", (float)CullMode.Off);
            leaves.renderQueue = (int)RenderQueue.AlphaTest;
            leaves.SetOverrideTag("RenderType", "TransparentCutout");

            foreach ((string name, Color colour, float smooth) in new[] { ("EyeGlass", new Color(.35f, .45f, .52f, .55f), 0.95f), ("ShelterGlass", new Color(.6f, .68f, .7f, .28f), 0.92f) })
            {
                Material glass = lit(name, colour, smooth);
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
            }

            // The Thames is browner than the menu's harbour. DayNight lightens it by day.
            Material thames = NewMaterial("Thames", "BigG/Harbour Water");
            thames.SetTexture("_NormalMap", Tex("Textures/Water_Normal.png"));
            thames.SetColor("_DeepColor", Linear(.016f, .021f, .016f));
            all["Thames"] = thames;

            foreach (Material m in all.Values)
                if (m.shader.name == "Universal Render Pipeline/Lit") m.enableInstancing = true;
        }

        static string WestminsterMaterialFor(string part) => part.Substring(part.IndexOf('_') + 1) switch
        {
            "RoofSlate" => "CityRoofSlate",
            "Water" => "Thames",
            "Bank" => "Concrete",      // never drawn
            string same => same
        };

        // ------------------------------------------------------------------ the city

        static void BuildWestminsterCity(Dictionary<string, Material> materials)
        {
            var city = (GameObject)PrefabUtility.InstantiatePrefab(AssetDatabase.LoadAssetAtPath<GameObject>(WestminsterFolder + "Westminster.fbx"));
            city.name = "Westminster";
            foreach (MeshRenderer part in city.GetComponentsInChildren<MeshRenderer>())
            {
                // The first letter of a part's name says what it is: see Tools/Blender/westminster_city.py.
                char kind = part.name[0];
                string material = WestminsterMaterialFor(part.name);
                part.sharedMaterial = materials[material];
                if (kind == 'C')
                {
                    part.gameObject.AddComponent<MeshCollider>();
                    part.enabled = false;
                    continue;
                }
                bool paint = material is "PaintWhite" or "PaintYellow" or "Signs";
                bool ground = material is "Road" or "RoadRed" or "Paving" or "Grass" or "Gravel" or "Concrete" || paint;
                part.shadowCastingMode = kind is 'A' or 'F' || ground ? ShadowCastingMode.Off : ShadowCastingMode.On;
                switch (kind)
                {
                    case 'A': part.gameObject.layer = 4; break;
                    case 'F': part.gameObject.layer = BackdropLayer; break;
                    default:
                        if (!paint) part.gameObject.AddComponent<MeshCollider>();
                        // Cars and people look for the ground on the default layer, so decks and kerbs stay there.
                        if (kind == 'R' && !ground) part.gameObject.layer = RiversideLayer;
                        break;
                }
                GameObjectUtility.SetStaticEditorFlags(part.gameObject, StaticEditorFlags.BatchingStatic | StaticEditorFlags.OccluderStatic | StaticEditorFlags.OccludeeStatic | StaticEditorFlags.ReflectionProbeStatic);
            }
        }

        /// <summary>The wheel of the London Eye, and hands for the clocks.</summary>
        static void BuildMovingLandmarks(Dictionary<string, Material> materials, CityData data)
        {
            var model = (GameObject)PrefabUtility.InstantiatePrefab(AssetDatabase.LoadAssetAtPath<GameObject>(WestminsterFolder + "Westminster_Landmarks.fbx"));
            PrefabUtility.UnpackPrefabInstance(model, PrefabUnpackMode.Completely, InteractionMode.AutomatedAction);
            MeshRenderer[] parts = model.GetComponentsInChildren<MeshRenderer>();
            foreach (MeshRenderer part in parts)
            {
                part.sharedMaterial = materials[WestminsterMaterialFor(part.name)];
                part.gameObject.layer = RiversideLayer;
            }

            var wheel = new GameObject("London Eye").transform;
            foreach (MeshRenderer part in parts.Where(p => p.name.StartsWith("EyeWheel")))
            {
                part.transform.SetParent(wheel, true);
                if (part.name.EndsWith("EyeGlass")) part.shadowCastingMode = ShadowCastingMode.Off;
            }
            wheel.SetPositionAndRotation(new Vector3(data.wheel.p[0], data.wheel.p[1], data.wheel.p[2]), Quaternion.Euler(0f, data.wheel.r, 0f));
            wheel.gameObject.AddComponent<SlowTurn>();

            Transform Hand(string kind) => parts.First(p => p.name.StartsWith(kind)).transform;
            Transform hour = Hand("ClockHour"), minute = Hand("ClockMinute");
            var clocks = new GameObject("Clocks").transform;
            var hours = new List<Transform>();
            var minutes = new List<Transform>();
            foreach (CityData.ClockData clock in data.clocks)
            {
                var face = new GameObject("Clock").transform;
                face.SetParent(clocks);
                face.SetPositionAndRotation(new Vector3(clock.p[0], clock.p[1], clock.p[2]), Quaternion.Euler(0f, clock.r, 0f));
                face.localScale = Vector3.one * clock.s;
                foreach ((Transform hand, List<Transform> list) in new[] { (hour, hours), (minute, minutes) })
                {
                    // A pivot of its own, so the model keeps whatever turn the importer gave it.
                    var pivot = new GameObject(hand.name).transform;
                    pivot.SetParent(face, false);
                    var copy = Object.Instantiate(hand.gameObject, pivot, false);
                    copy.transform.localPosition = Vector3.zero;
                    copy.transform.localRotation = hand.rotation;
                    copy.transform.localScale = hand.lossyScale;
                    list.Add(pivot);
                }
            }
            clocks.gameObject.AddComponent<GreatClock>().Configure(hours.ToArray(), minutes.ToArray());
            Object.DestroyImmediate(model);
        }

        static Dictionary<string, GameObject> WestminsterPropPrefabs(Dictionary<string, Material> materials)
        {
            Dictionary<string, GameObject> made = BuildPropPrefabs(materials);      // lamps, signals, benches and bins
            var model = (GameObject)PrefabUtility.InstantiatePrefab(AssetDatabase.LoadAssetAtPath<GameObject>(WestminsterFolder + "Westminster_Props.fbx"));
            PrefabUtility.UnpackPrefabInstance(model, PrefabUnpackMode.Completely, InteractionMode.AutomatedAction);
            foreach (string name in WestminsterProps)
            {
                Transform source = model.transform.Find(name);
                if (!source) continue;
                var root = new GameObject(name) { layer = PropLayer };
                source.SetParent(root.transform, true);
                foreach (MeshRenderer part in root.GetComponentsInChildren<MeshRenderer>())
                {
                    string material = part.name.Substring(part.name.IndexOf('_') + 1);
                    part.sharedMaterial = materials[material];
                    part.shadowCastingMode = material is "LanternGlow" or "ShelterGlass" ? ShadowCastingMode.Off : ShadowCastingMode.On;
                }
                foreach (Transform t in root.GetComponentsInChildren<Transform>()) t.gameObject.layer = PropLayer;
                switch (name)
                {
                    case "PlaneA":
                    case "PlaneB":
                    case "PlaneC":
                        Capsule(root, 0.42f, 6f);
                        break;
                    case "FlagPole": Capsule(root, 0.15f, 11f); break;
                    case "BusStop": Capsule(root, 0.1f, 3f); break;
                    case "Bollard": Capsule(root, 0.14f, 1.1f); break;
                    case "DolphinLamp":
                        Capsule(root, 0.4f, 3.8f);
                        Halo(root.transform, materials["LampHalo"], new Vector3(0f, 3.5f, 0f), 2.8f);
                        break;
                    default:
                        Bounds b = Encapsulate(root);
                        var box = root.AddComponent<BoxCollider>();
                        box.center = root.transform.InverseTransformPoint(b.center);
                        box.size = b.size;
                        break;
                }
                Cull(root, name.StartsWith("Plane") ? 0.03f : 0.016f);
                made[name] = PrefabUtility.SaveAsPrefabAsset(root, PropFolder + name + ".prefab");
                Object.DestroyImmediate(root);
            }
            Object.DestroyImmediate(model);
            return made;
        }

        static void PlaceWestminsterProps(Dictionary<string, GameObject> prefabs, CityData data)
        {
            var parent = new GameObject("Props").transform;
            var groups = new Dictionary<string, Transform>();
            var random = new System.Random(1097);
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
                if (prop.t.StartsWith("Plane")) placed.transform.localScale = Vector3.one * (0.85f + 0.3f * (float)random.NextDouble());
                if (prop.t == "TrafficSignal")
                {
                    Renderer Lens(string colour) => placed.GetComponentsInChildren<Renderer>().First(r => r.name.EndsWith(colour));
                    placed.GetComponent<SignalHead>().Configure(Lens("SignalGreen"), Lens("SignalAmber"), Lens("SignalRed"), prop.j, prop.a);
                }
                else GameObjectUtility.SetStaticEditorFlags(placed, StaticEditorFlags.OccludeeStatic);
            }
        }

        // ------------------------------------------------------------------ putting it together

        static void BuildWestminsterScene(Dictionary<string, Material> materials, RuntimeAnimatorController locomotion)
        {
            var json = AssetDatabase.LoadAssetAtPath<TextAsset>(WestminsterFolder + "Westminster.json");
            CityData data = CityData.Parse(json.text);
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            Ambient(materials["DaySky"]);

            BuildWestminsterCity(materials);
            BuildMovingLandmarks(materials, data);
            PlaceWestminsterProps(WestminsterPropPrefabs(materials), data);

            // Invisible walls round the edge of the map, just inside where the streets are barriered off.
            var bounds = new GameObject("World Edge").transform;
            float x0 = data.bounds[0], z0 = data.bounds[1], x1 = data.bounds[2], z1 = data.bounds[3];
            Edge(bounds, "West", new Vector3(x0 + 1f, 60f, (z0 + z1) * 0.5f), new Vector3(2f, 200f, z1 - z0));
            Edge(bounds, "East", new Vector3(x1 - 1f, 60f, (z0 + z1) * 0.5f), new Vector3(2f, 200f, z1 - z0));
            Edge(bounds, "South", new Vector3((x0 + x1) * 0.5f, 60f, z0 + 1f), new Vector3(x1 - x0, 200f, 2f));
            Edge(bounds, "North", new Vector3((x0 + x1) * 0.5f, 60f, z1 - 1f), new Vector3(x1 - x0, 200f, 2f));

            // Player: on the lawn side of Parliament Square, looking at Big Ben.
            var player = new GameObject("Player") { layer = CharacterLayer, tag = "Player" };
            player.transform.SetPositionAndRotation(new Vector3(-150f, 0.2f, 6.5f), Quaternion.Euler(0f, 93f, 0f));
            GameObject bigG = PlaceCharacter(materials["BigG"], locomotion);
            bigG.transform.SetParent(player.transform, false);
            var body = player.AddComponent<CharacterController>();
            body.height = 1.8f;
            body.radius = 0.27f;
            body.center = new Vector3(0f, 0.93f, 0f);
            body.stepOffset = 0.28f;
            body.skinWidth = 0.03f;
            body.minMoveDistance = 0f;
            body.slopeLimit = 50f;
            var controller = player.AddComponent<PlayerController>();
            var animator = bigG.GetComponent<Animator>();

            // Camera
            var view = new GameObject("Player Camera") { tag = "MainCamera" };
            var camera = view.AddComponent<Camera>();
            camera.nearClipPlane = 0.08f;
            camera.farClipPlane = 3200f;
            camera.fieldOfView = 50f;
            var extra = camera.GetUniversalAdditionalCameraData();
            extra.renderPostProcessing = true;
            extra.dithering = true;
            view.AddComponent<AudioListener>();
            int solid = ~((1 << CharacterLayer) | (1 << PropLayer) | (1 << BackdropLayer) | (1 << VehicleLayer) | (1 << 4) | (1 << 2));
            view.AddComponent<ThirdPersonCamera>().Configure(controller, solid);
            view.transform.SetPositionAndRotation(new Vector3(-153.3f, 2f, 6.9f), Quaternion.Euler(4f, 93f, 0f));
            controller.Configure(animator, view.transform, 1 << VehicleLayer, ~((1 << CharacterLayer) | (1 << 4) | (1 << 2) | (1 << VehicleLayer)));

            var mirrorObject = new GameObject("Water Reflection Camera");
            var mirror = mirrorObject.AddComponent<Camera>();
            mirror.cullingMask = (1 << BackdropLayer) | (1 << RiversideLayer);
            mirror.farClipPlane = 1800f;
            mirror.allowMSAA = false;
            mirror.depth = -10;
            var reflection = mirrorObject.AddComponent<HarbourReflection>();
            reflection.Configure(camera, ThamesHeight);
            var river = new Bounds();
            river.SetMinMax(new Vector3(-10f, -5f, z0), new Vector3(420f, 5f, z1));
            reflection.OnlyNear(river, 240f);

            PostProcessing("StreetLook", shallowFocus: false);
            ParticleSystem rain = Rain(materials["Rain"]);
            rain.gameObject.AddComponent<FollowPlayer>().Configure(player.transform);

            // Light
            var world = new GameObject("London Systems");
            world.AddComponent<City>().Configure(json, controller);
            Light sun = Directional(world.transform, "Sun", Color.white, 1.5f);
            Light moon = Directional(world.transform, "Moon", new Color(.52f, .66f, 1f), 0.16f);
            moon.transform.rotation = Quaternion.Euler(58f, 28f, 0f);
            foreach ((string name, Vector3 at, Vector3 size) in new[]
            {
                ("Parliament Square Reflections", new Vector3(-150f, 3f, -5f), new Vector3(220f, 120f, 180f)),
                ("Whitehall Reflections", new Vector3(-106f, 3f, 330f), new Vector3(60f, 90f, 420f)),
                ("Trafalgar Square Reflections", new Vector3(-230f, 3f, 815f), new Vector3(180f, 90f, 150f)),
                ("Embankment Reflections", new Vector3(60f, 3f, 260f), new Vector3(70f, 90f, 420f)),
                ("Victoria Street Reflections", new Vector3(-700f, 3f, -290f), new Vector3(420f, 90f, 160f)),
            }) Reflections(name, at, size);
            ReflectionProbe[] probes = Object.FindObjectsByType<ReflectionProbe>(FindObjectsSortMode.None);
            foreach (ReflectionProbe probe in probes)
            {
                probe.refreshMode = ReflectionProbeRefreshMode.ViaScripting;
                probe.timeSlicingMode = ReflectionProbeTimeSlicingMode.IndividualFaces;
                probe.resolution = 128;
            }

            var dayNight = world.AddComponent<DayNight>();
            dayNight.Configure(sun, moon, materials["DaySky"], materials["Sky"],
                Facades.Concat(WestminsterFacades).Append("Shopfront").Append("ClockDial").Append("RoseWindow").Select(f => materials[f]).ToArray(),
                new[] { "LampGlow", "LanternGlow" }.Select(l => materials[l]).ToArray(), materials["LampHalo"], new Light[0], new Material[0], probes);
            var clock = new SerializedObject(dayNight);
            clock.FindProperty("hour").floatValue = 10.2f;
            clock.FindProperty("noonHeading").floatValue = 0f;
            clock.FindProperty("river").objectReferenceValue = materials["Thames"];
            clock.ApplyModifiedPropertiesWithoutUndo();
            var weather = world.AddComponent<Weather>();
            weather.Configure(rain, new[] { "Road", "RoadRed", "Quay", "Paving", "Concrete", "RoofFlat", "CityRoofSlate", "Gravel" }.Select(m => materials[m]).ToArray());
            var sky = new SerializedObject(weather);
            sky.FindProperty("startWet").boolValue = false;
            sky.ApplyModifiedPropertiesWithoutUndo();
            var pool = new GameObject("Street Light Pool").AddComponent<StreetLightPool>();
            pool.transform.SetParent(world.transform);

            // Traffic, with buses on the main roads, and people
            var traffic = new GameObject("Traffic").AddComponent<TrafficSystem>();
            traffic.transform.SetParent(world.transform);
            TrafficSystem.Model[] models = BuildVehicles(materials).Concat(BuildVehicles(materials, VehicleFolder + "Bus.fbx", BusSpecs)).ToArray();
            foreach (TrafficSystem.Model model in models) if (model.prefab.name == "Bus") model.wideRoadsOnly = true;
            traffic.Configure(models, 1 << VehicleLayer, (1 << VehicleLayer) | (1 << CharacterLayer));
            var people = new GameObject("People").AddComponent<PedestrianSystem>();
            people.transform.SetParent(world.transform);
            people.Configure(BuildPedestrian(materials["BigG"], locomotion));

            // Big G's rig fixes: feet on the ground, leaning into turns, looking about.
            Transform Bone(string name) => bigG.GetComponentsInChildren<Transform>().First(t => t.name == name);
            bigG.AddComponent<ProceduralRig>().Configure(controller, player.transform,
                new[] { "Hips", "Spine", "Neck", "Head", "LeftUpperLeg", "LeftLowerLeg", "LeftFoot", "RightUpperLeg", "RightLowerLeg", "RightFoot" }.Select(Bone).ToArray(), 1);

            // Sound and overlay
            AudioClip Clip(string file) => AssetDatabase.LoadAssetAtPath<AudioClip>(Root + "Audio/" + file);
            AudioSource steps = Source(player, "Footsteps", null);
            player.AddComponent<Footsteps>().Configure(animator, controller, steps, Enumerable.Range(1, 4).Select(i => Clip($"Step_{i}.wav")).ToArray());
            var hud = new GameObject("Game HUD");
            var document = hud.AddComponent<UIDocument>();
            document.panelSettings = Panel();
            document.visualTreeAsset = AssetDatabase.LoadAssetAtPath<VisualTreeAsset>(Root + "UI/Hud.uxml");
            var overlay = hud.AddComponent<GameHud>();
            overlay.Configure(controller, Source(hud, "Rain", "Audio/Ambience_Rain.ogg"), Source(hud, "Effects", null), Clip("UI_Move.wav"), Clip("UI_Select.wav"));
            overlay.UseMap(AssetDatabase.LoadAssetAtPath<Texture2D>(Root + "UI/Map_Westminster.png"), "WESTMINSTER",
                           "Map data \u00a9 OpenStreetMap contributors (ODbL). Contains OS data \u00a9 Crown copyright and database right.");

            EditorSceneManager.SaveScene(scene, WestminsterScene);
        }

        static Light Directional(Transform parent, string name, Color colour, float intensity)
        {
            var light = new GameObject(name).AddComponent<Light>();
            light.transform.SetParent(parent);
            light.type = LightType.Directional;
            light.color = colour;
            light.intensity = intensity;
            light.shadows = LightShadows.Soft;
            light.shadowBias = 0.05f;
            light.shadowNormalBias = 0.4f;
            return light;
        }
    }
}
