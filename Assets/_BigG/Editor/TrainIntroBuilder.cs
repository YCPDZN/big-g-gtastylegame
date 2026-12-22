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
    /// Builds TrainIntro.unity, the scene New Game opens with: Gareth in a train carriage with London going by.
    /// The models come from Tools/Blender/train_set.py and train_gareth.py; words, times and cameras from Intro/TrainIntro.json.
    /// </summary>
    static partial class MenuSceneBuilder
    {
        const string IntroScene = Root + "Scenes/TrainIntro.unity";
        const string IntroVersionFile = Generated + "Intro.version";
        const string IntroVersion = "train 2";
        const string TrainModel = Root + "Environment/Train/Train.fbx";
        const string Gareth = Root + "Characters/Gareth/";
        const float SceneryLength = 240f;

        static bool IntroIsCurrent => File.Exists(IntroScene) && File.Exists(IntroVersionFile) && File.ReadAllText(IntroVersionFile).Trim() == IntroVersion;

        [MenuItem("BIG G/Rebuild Train Intro", priority = 21)]
        static void RebuildIntro()
        {
            if (!EditorUtility.DisplayDialog("Rebuild the train intro?", "This replaces the scene TrainIntro.unity. Changes you made to it by hand will be lost.", "Rebuild", "Cancel")) return;
            if (EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) AddIntro();
        }

        /// <summary>Builds only the intro, then goes back to the scene that was open.</summary>
        static void AddIntro()
        {
            string open = EditorSceneManager.GetActiveScene().path;
            BuildIntroScene();
            ListScenes();
            AssetDatabase.SaveAssets();
            EditorSceneManager.OpenScene(string.IsNullOrEmpty(open) || !File.Exists(open) ? MenuScene : open);
            Debug.Log("BIG G: the train intro is ready. Press Play, then New Game.");
        }

        static void ImportIntro()
        {
            Texture(Gareth + "Suit_BaseColor.png", TextureImporterType.Default, 2048);
            Texture(Gareth + "Suit_Normal.png", TextureImporterType.NormalMap, 2048);
            Texture(Gareth + "Suit_MetallicSmoothness.png", TextureImporterType.Default, 2048, linear: true);
            const string t = Root + "Textures/Train/";
            Texture(t + "Seat_Fabric.jpg", TextureImporterType.Default, 1024);
            Texture(t + "Train_Floor.jpg", TextureImporterType.Default, 512);
            Texture(t + "Phone_Calling.png", TextureImporterType.Default, 2048);
            Texture(t + "Phone_Ended.png", TextureImporterType.Default, 2048);
            Texture(t + "Train_Board.png", TextureImporterType.Default, 2048);

            var set = (ModelImporter)AssetImporter.GetAtPath(TrainModel);
            set.materialImportMode = ModelImporterMaterialImportMode.None;
            set.animationType = ModelImporterAnimationType.None;
            set.importTangents = ModelImporterTangents.CalculateMikk;
            set.SaveAndReimport();

            var actor = (ModelImporter)AssetImporter.GetAtPath(Gareth + "GarethTrain.fbx");
            actor.materialImportMode = ModelImporterMaterialImportMode.None;
            actor.animationType = ModelImporterAnimationType.Generic;
            actor.importTangents = ModelImporterTangents.CalculateMikk;
            actor.animationRotationError = 0.1f;    // keeps the phone still against his ear
            actor.animationPositionError = 0.1f;
            actor.importBlendShapes = true;
            actor.importBlendShapeNormals = ModelImporterNormals.None;
            ModelImporterClipAnimation[] clips = actor.defaultClipAnimations;
            foreach (ModelImporterClipAnimation clip in clips)
            {
                clip.name = clip.takeName.Substring(clip.takeName.LastIndexOf('|') + 1);
                clip.loopTime = false;
            }
            actor.clipAnimations = clips;
            actor.SaveAndReimport();

            Audio(Root + "Intro/Score.ogg", AudioClipLoadType.CompressedInMemory);
            Audio(Root + "Intro/Train.ogg", AudioClipLoadType.CompressedInMemory);
        }

        static Material IntroLit(string name, Color colour, float smoothness, float metallic = 0f, string map = null, float glow = 0f)
        {
            Material m = NewMaterial("Train" + name, "Universal Render Pipeline/Lit");
            m.SetColor("_BaseColor", colour);
            m.SetFloat("_Smoothness", smoothness);
            m.SetFloat("_Metallic", metallic);
            Texture2D texture = map == null ? null : AssetDatabase.LoadAssetAtPath<Texture2D>(Root + map);
            if (texture) m.SetTexture("_BaseMap", texture);
            if (glow > 0f)
            {
                m.EnableKeyword("_EMISSION");
                m.globalIlluminationFlags = MaterialGlobalIlluminationFlags.RealtimeEmissive;
                m.SetColor("_EmissionColor", (texture ? Color.white : colour) * glow);
                if (texture) m.SetTexture("_EmissionMap", texture);
            }
            return m;
        }

        static Material IntroMaterial(string part)
        {
            const string t = "Textures/Train/";
            switch (part)
            {
                case "In_Floor": return IntroLit("Floor", Color.white, .4f, 0f, t + "Train_Floor.jpg");
                case "In_Ceiling": return IntroLit("Ceiling", Linear(.60f, .61f, .60f), .45f);
                case "In_Wall": return IntroLit("Wall", Linear(.50f, .52f, .52f), .5f);
                case "In_Paint": return IntroLit("Paint", Linear(.012f, .05f, .16f), .8f);
                case "In_Stripe": return IntroLit("Stripe", Linear(.60f, .30f, .02f), .75f);
                case "In_Rubber": return IntroLit("Rubber", Linear(.012f, .012f, .014f), .4f);
                case "In_Trim": return IntroLit("Trim", Linear(.10f, .11f, .13f), .5f);
                case "In_Steel": return IntroLit("Steel", Linear(.55f, .56f, .57f), .7f, .9f);
                case "In_Light": return IntroLit("Light", new Color(1f, .97f, .9f), .3f, 0f, null, 4.5f);
                case "In_Dark": return IntroLit("Dark", Linear(.012f, .012f, .014f), .7f);
                case "In_Rail": return IntroLit("Rail", Linear(.62f, .36f, .02f), .6f);
                case "In_Board": return IntroLit("Board", Color.black, .3f, 0f, t + "Train_Board.png", 2.4f);
                case "In_Seat": return IntroLit("Seat", Color.white, .06f, 0f, t + "Seat_Fabric.jpg");
                case "In_Head": return IntroLit("Headrest", Linear(.03f, .05f, .11f), .3f);
                case "In_Table": return IntroLit("Table", Linear(.34f, .35f, .35f), .62f);
                case "In_Cup": return IntroLit("Cup", Linear(.70f, .68f, .63f), .3f);
                case "In_Folder": return IntroLit("Folder", Linear(.48f, .33f, .16f), .2f);
                case "In_Paper": return IntroLit("Paper", Linear(.80f, .80f, .78f), .1f);
                case "Phone_Case": return IntroLit("PhoneCase", Linear(.015f, .016f, .02f), .8f);
                case "Mouth_Teeth": return IntroLit("Teeth", Linear(.50f, .46f, .39f), .7f);
                case "Mouth_Inside":
                    Material mouth = IntroLit("Mouth", Linear(.07f, .015f, .015f), .5f);
                    mouth.SetFloat("_Cull", (float)CullMode.Off);
                    return mouth;
                case "Gareth":
                    Material suit = IntroLit("Suit", Color.white, 1f, 0f, "Characters/Gareth/Suit_BaseColor.png");
                    suit.SetTexture("_BumpMap", AssetDatabase.LoadAssetAtPath<Texture2D>(Gareth + "Suit_Normal.png"));
                    suit.EnableKeyword("_NORMALMAP");
                    suit.SetTexture("_MetallicGlossMap", AssetDatabase.LoadAssetAtPath<Texture2D>(Gareth + "Suit_MetallicSmoothness.png"));
                    suit.EnableKeyword("_METALLICSPECGLOSSMAP");
                    return suit;
                case "In_Glass":
                    Material glass = IntroLit("Glass", new Color(.62f, .70f, .72f, .10f), .95f);
                    glass.SetFloat("_Surface", 1f);
                    glass.SetFloat("_Blend", 0f);
                    glass.SetFloat("_SrcBlend", (float)BlendMode.SrcAlpha);
                    glass.SetFloat("_DstBlend", (float)BlendMode.OneMinusSrcAlpha);
                    glass.SetFloat("_SrcBlendAlpha", (float)BlendMode.One);
                    glass.SetFloat("_DstBlendAlpha", (float)BlendMode.OneMinusSrcAlpha);
                    glass.SetFloat("_ZWrite", 0f);
                    glass.SetFloat("_Cull", (float)CullMode.Off);
                    glass.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
                    glass.renderQueue = (int)RenderQueue.Transparent;
                    glass.SetOverrideTag("RenderType", "Transparent");
                    return glass;
                // Outside. The buildings use the city's own materials.
                case "Out_Rail": return IntroLit("Track", Linear(.05f, .045f, .04f), .5f, .4f);
                case "Out_Ground": return IntroLit("Ground", Linear(.09f, .09f, .095f), .1f);
                case "Out_Concrete": return IntroLit("Concrete", Linear(.32f, .31f, .29f), .2f);
                case "Out_Brick": return CityMaterial("BrickStock", Linear(.20f, .14f, .09f));
                case "Out_Pot": return CityMaterial("ChimneyPot", Linear(.24f, .09f, .05f));
                case "Out_Metal": return CityMaterial("MetalGrey", Linear(.30f, .31f, .32f));
                case "Out_RoofSlate": return CityMaterial("CityRoofSlate", Linear(.05f, .055f, .065f));
                default: return CityMaterial(part.Substring(part.IndexOf('_') + 1), Linear(.30f, .28f, .25f));
            }
        }

        static Material CityMaterial(string name, Color fallback)
        {
            var found = AssetDatabase.LoadAssetAtPath<Material>(Materials + name + ".mat");
            return found ? found : IntroLit(name, fallback, .2f);
        }

        static void BuildIntroScene()
        {
            foreach (string folder in new[] { "Scenes", "Settings", "Materials" }) Directory.CreateDirectory(Root + folder);
            AssetDatabase.Refresh();
            BuildPanel();
            ImportIntro();

            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);

            Material sky = NewMaterial("TrainSky", "Skybox/Procedural");
            sky.SetFloat("_SunDisk", 2f);
            sky.SetFloat("_SunSize", 0.03f);
            sky.SetFloat("_AtmosphereThickness", 0.95f);
            sky.SetColor("_SkyTint", new Color(.50f, .53f, .58f));
            sky.SetColor("_GroundColor", new Color(.42f, .43f, .45f));
            sky.SetFloat("_Exposure", 1.15f);
            RenderSettings.skybox = sky;
            RenderSettings.ambientMode = AmbientMode.Trilight;
            RenderSettings.ambientSkyColor = Linear(.30f, .33f, .38f);
            RenderSettings.ambientEquatorColor = Linear(.25f, .26f, .28f);
            RenderSettings.ambientGroundColor = Linear(.12f, .12f, .12f);
            RenderSettings.fog = true;
            RenderSettings.fogMode = FogMode.Linear;
            RenderSettings.fogColor = Linear(.52f, .58f, .66f);
            RenderSettings.fogStartDistance = 30f;
            RenderSettings.fogEndDistance = 330f;

            // The carriage stays still and London moves. One stretch of trackside is laid three times on each side.
            var set = (GameObject)Object.Instantiate(AssetDatabase.LoadAssetAtPath<GameObject>(TrainModel));
            set.name = "Carriage";
            var scenery = new GameObject("London going by").transform;
            foreach (MeshRenderer part in set.GetComponentsInChildren<MeshRenderer>())
            {
                part.sharedMaterial = IntroMaterial(part.name);
                bool outside = part.name.StartsWith("Out_");
                part.shadowCastingMode = outside || part.name is "In_Glass" or "In_Light" or "In_Board" ? ShadowCastingMode.Off : ShadowCastingMode.TwoSided;
                if (outside) part.receiveShadows = false;
            }
            Transform stretch = new GameObject("Stretch").transform;
            foreach (MeshRenderer part in set.GetComponentsInChildren<MeshRenderer>().Where(p => p.name.StartsWith("Out_")).ToArray())
                part.transform.SetParent(stretch, true);
            for (int side = 0; side < 2; side++)
                for (int k = -1; k <= 2; k++)
                {
                    Transform copy = Object.Instantiate(stretch, scenery);
                    copy.name = side == 0 ? "Right-hand side" : "Left-hand side";
                    copy.localPosition = side == 0 ? new Vector3(0f, 0f, k * SceneryLength) : P(-1.96f, 0f, 0f) + new Vector3(0f, 0f, k * SceneryLength);
                    copy.localRotation = Quaternion.Euler(0f, 180f * side, 0f);
                }
            Object.DestroyImmediate(stretch.gameObject);

            // Gareth
            var gareth = (GameObject)PrefabUtility.InstantiatePrefab(AssetDatabase.LoadAssetAtPath<GameObject>(Gareth + "GarethTrain.fbx"));
            gareth.name = "Gareth";
            SkinnedMeshRenderer screen = null;
            var face = new System.Collections.Generic.List<SkinnedMeshRenderer>();
            foreach (SkinnedMeshRenderer part in gareth.GetComponentsInChildren<SkinnedMeshRenderer>())
            {
                part.quality = SkinQuality.Bone4;
                part.updateWhenOffscreen = true;
                if (part.name == "Phone_Screen") screen = part;
                else part.sharedMaterial = IntroMaterial(part.name);
                if (!part.name.StartsWith("Phone_")) face.Add(part);
            }
            var call = AssetDatabase.LoadAllAssetsAtPath(Gareth + "GarethTrain.fbx").OfType<AnimationClip>().First(c => c.name == "Call");
            string controllerPath = Gareth + "GarethTrain.controller";
            AssetDatabase.DeleteAsset(controllerPath);
            var animator = gareth.GetComponent<Animator>();
            if (!animator) animator = gareth.AddComponent<Animator>();
            animator.runtimeAnimatorController = AnimatorController.CreateAnimatorControllerAtPathWithClip(controllerPath, call);   // its state is called "Call" too
            animator.applyRootMotion = false;
            animator.cullingMode = AnimatorCullingMode.AlwaysAnimate;

            Material off = IntroLit("ScreenOff", Linear(.004f, .004f, .005f), .92f);
            Material calling = IntroLit("ScreenCalling", Color.black, .9f, 0f, "Textures/Train/Phone_Calling.png", 1.15f);
            Material ended = IntroLit("ScreenEnded", Color.black, .9f, 0f, "Textures/Train/Phone_Ended.png", 1.15f);
            screen.sharedMaterial = off;

            // Light: low winter sun through his window, and the carriage's own.
            var sun = new GameObject("Winter Sun").AddComponent<Light>();
            sun.type = LightType.Directional;
            sun.color = new Color(1f, .88f, .72f);
            sun.intensity = 2.1f;
            sun.shadows = LightShadows.Soft;
            sun.shadowStrength = 0.9f;
            sun.transform.rotation = Quaternion.LookRotation(P(-1f, .55f, -.52f));
            RenderSettings.sun = sun;
            var lights = new GameObject("Carriage Lights").transform;
            foreach (float y in new[] { -5.5f, -2.6f, 0.3f, 3.2f })
            {
                var lamp = new GameObject("Ceiling Light").AddComponent<Light>();
                lamp.transform.SetParent(lights);
                lamp.transform.position = P(-.98f, y, 2.0f);
                lamp.type = LightType.Point;
                lamp.color = new Color(1f, .96f, .88f);
                lamp.intensity = 1.5f;
                lamp.range = 4.5f;
            }
            Spot(lights, "Window Bounce", P(.36f, -1.5f, 1.55f), P(0f, 0f, 1.2f), 1.6f, new Color(.80f, .88f, 1f), 70f, false);

            var probe = new GameObject("Carriage Reflections").AddComponent<ReflectionProbe>();
            probe.transform.position = P(-.6f, -.8f, 1.45f);
            probe.mode = ReflectionProbeMode.Realtime;
            probe.refreshMode = ReflectionProbeRefreshMode.OnAwake;
            probe.timeSlicingMode = ReflectionProbeTimeSlicingMode.NoTimeSlicing;
            probe.resolution = 256;
            probe.hdr = true;
            probe.size = new Vector3(6f, 5f, 18f);
            probe.farClipPlane = 400f;

            // Camera
            Volume volume = PostProcessing("TrainLook");
            if (volume.sharedProfile.TryGet(out DepthOfField focus)) focus.aperture.Override(3.2f);
            if (volume.sharedProfile.TryGet(out ColorAdjustments colour)) colour.saturation.Override(-12f);
            EditorUtility.SetDirty(volume.sharedProfile);
            var cameraObject = new GameObject("Intro Camera") { tag = "MainCamera" };
            var camera = cameraObject.AddComponent<Camera>();
            camera.nearClipPlane = 0.03f;
            camera.farClipPlane = 600f;
            var extra = camera.GetUniversalAdditionalCameraData();
            extra.renderPostProcessing = true;
            extra.dithering = true;
            cameraObject.AddComponent<AudioListener>();

            // The scene itself
            var intro = new GameObject("Train Intro");
            var document = intro.AddComponent<UIDocument>();
            document.panelSettings = Panel();
            document.visualTreeAsset = AssetDatabase.LoadAssetAtPath<VisualTreeAsset>(Root + "UI/TrainIntro.uxml");
            AudioClip Clip(string file) => AssetDatabase.LoadAssetAtPath<AudioClip>(Root + "Intro/" + file);
            AudioSource score = Source(intro, "Score", "Intro/Score.ogg");
            AudioSource[] sources = { Source(intro, "Train", "Intro/Train.ogg"), score, Source(intro, "Gareth's Voice", null), Source(intro, "Josiah's Voice", null), Source(intro, "Effects", null) };
            AudioClip[] voices = Directory.GetFiles(Root + "Intro/Voice", "*.ogg").Select(Path.GetFileName).OrderBy(f => f, System.StringComparer.Ordinal).Select(f => Clip("Voice/" + f)).ToArray();
            intro.AddComponent<TrainIntro>().Configure(
                AssetDatabase.LoadAssetAtPath<TextAsset>(Root + "Intro/TrainIntro.json"), voices, Clip("Buzz.ogg"), Clip("LineDead.ogg"), Clip("TitleHit.ogg"), sources,
                camera, volume, animator, face.ToArray(), screen, new[] { calling, off, ended }, sun, scenery);

            EditorSceneManager.SaveScene(scene, IntroScene);
            File.WriteAllText(IntroVersionFile, IntroVersion + "\n");
            AssetDatabase.ImportAsset(IntroVersionFile);
        }
    }
}
