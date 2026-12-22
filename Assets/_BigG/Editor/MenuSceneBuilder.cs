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

namespace BigG.EditorTools
{
    /// <summary>
    /// Sets the project up the first time it is opened: import settings, URP, materials, and the two scenes.
    /// After that the scenes are ordinary scenes, so edit them by hand. "BIG G > Rebuild All Scenes" starts over.
    /// </summary>
    [InitializeOnLoad]
    static partial class MenuSceneBuilder
    {
        const string Root = "Assets/_BigG/";
        const string MenuScene = Root + "Scenes/MainMenu.unity";
        const string Generated = Root + "Settings/";
        const string Materials = Root + "Materials/";
        const int BackdropLayer = 8;
        const int CharacterLayer = 9;
        const float WaterHeight = -2.2f;

        static MenuSceneBuilder()
        {
            EditorApplication.delayCall += FirstRun;
            EditorApplication.playModeStateChanged += change =>
            {
                if (change == PlayModeStateChange.EnteredEditMode) EditorApplication.delayCall += FirstRun;   // it can't run during Play
            };
        }

        static void FirstRun()
        {
            if (EditorApplication.isPlayingOrWillChangePlaymode) return;
            bool world = File.Exists(MenuScene) && File.Exists(WestminsterScene) && WorldIsCurrent;
            if (world && IntroIsCurrent && CitizensAreCurrent) return;
            if (EditorApplication.isCompiling || EditorApplication.isUpdating)
            {
                EditorApplication.delayCall += FirstRun;
                return;
            }
            // A first run builds every scene. After that a new version of the world or the intro only rebuilds that part.
            if (!File.Exists(MenuScene)) Build();
            else
            {
                if (!CitizensAreCurrent) BuildCitizens();
                if (!world) AddWestminster();
                if (!IntroIsCurrent && EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) AddIntro();
            }
        }

        [MenuItem("BIG G/Open Menu Scene", priority = 0)]
        static void Open()
        {
            if (EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) EditorSceneManager.OpenScene(MenuScene);
        }

        [MenuItem("BIG G/Rebuild All Scenes", priority = 20)]
        static void Rebuild()
        {
            if (EditorUtility.DisplayDialog("Rebuild the scenes?", "This replaces MainMenu, TrainIntro, OfficeScene, Westminster and the generated materials. Changes you made to them by hand will be lost.", "Rebuild", "Cancel"))
                Build();
        }

        static void Build()
        {
            foreach (string folder in new[] { "Scenes", "Settings", "Materials" }) Directory.CreateDirectory(Root + folder);
            AssetDatabase.Refresh();

            NameLayers();
            foreach (string old in new[] { "RingBoard", "RingOrange", "RingWhite", "CraneSteel" }) AssetDatabase.DeleteAsset(Materials + old + ".mat");
            ImportSettings();
            SetUpRendering();
            BuildCitizens();
            RuntimeAnimatorController idle = BuildAnimator();
            Dictionary<string, Material> materials = BuildMaterials();
            BuildPanel();

            BuildWestminsterScene(materials, BuildLocomotion());
            BuildMenuScene(materials, idle);

            BuildIntroScene();   // last, because opening its scene unloads the materials above
            BuildOfficeScene();
            MarkIntroCurrent();
            EditorSceneManager.OpenScene(MenuScene);
            ListScenes();
            MarkWorldCurrent();
            var icon = AssetDatabase.LoadAssetAtPath<Texture2D>(Root + "UI/Icon.png");
            PlayerSettings.SetIcons(UnityEditor.Build.NamedBuildTarget.Unknown, new[] { icon }, IconKind.Any);
            AssetDatabase.SaveAssets();
            Debug.Log("BIG G: ready. Press Play.");
        }

        // ------------------------------------------------------------------ project setup

        static void NameLayers()
        {
            var tags = new SerializedObject(AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/TagManager.asset")[0]);
            SerializedProperty layers = tags.FindProperty("layers");
            layers.GetArrayElementAtIndex(BackdropLayer).stringValue = "Backdrop";
            layers.GetArrayElementAtIndex(CharacterLayer).stringValue = "Character";
            layers.GetArrayElementAtIndex(PropLayer).stringValue = "Props";
            layers.GetArrayElementAtIndex(VehicleLayer).stringValue = "Vehicles";
            layers.GetArrayElementAtIndex(RiversideLayer).stringValue = "Riverside";
            tags.ApplyModifiedPropertiesWithoutUndo();
        }

        static void ImportSettings()
        {
            Texture(Root + "Characters/BigG/BigG_Normal.png", TextureImporterType.NormalMap, 4096);
            Texture(Root + "Characters/BigG/BigG_BaseColor.png", TextureImporterType.Default, 4096);
            Texture(Root + "Characters/BigG/BigG_MetallicSmoothness.png", TextureImporterType.Default, 2048, linear: true);
            Texture(Root + "Textures/Quay_Normal.png", TextureImporterType.NormalMap, 2048);
            Texture(Root + "Textures/Water_Normal.png", TextureImporterType.NormalMap, 1024);
            Texture(Root + "Textures/Quay_MetallicSmoothness.png", TextureImporterType.Default, 1024, linear: true);
            Texture(Root + "Textures/Glow.png", TextureImporterType.Default, 256, clamp: true);
            Texture(Root + "Textures/RainStreak.png", TextureImporterType.Default, 128, clamp: true);
            Texture(Root + "Textures/Sky.png", TextureImporterType.Default, 2048, mips: false);
            Texture(Root + "Textures/Clock_Face.png", TextureImporterType.Default, 512, clamp: true);
            Texture(Root + "Textures/Phone_Sign.png", TextureImporterType.Default, 1024, clamp: true);
            Texture(Root + "Textures/Phone_Interior.png", TextureImporterType.Default, 512, clamp: true);
            foreach (string image in new[] { "Logo_Plate", "Scrim_Left", "Icon" })
                Texture(Root + $"UI/{image}.png", TextureImporterType.Default, 2048, clamp: true, mips: image == "Logo_Plate", compressed: false);

            var character = (ModelImporter)AssetImporter.GetAtPath(Root + "Characters/BigG/BigG.fbx");
            character.materialImportMode = ModelImporterMaterialImportMode.None;
            character.animationType = ModelImporterAnimationType.Generic;
            character.importTangents = ModelImporterTangents.CalculateMikk;
            ModelImporterClipAnimation[] clips = character.defaultClipAnimations;
            foreach (ModelImporterClipAnimation clip in clips)
            {
                clip.name = clip.takeName.Substring(clip.takeName.LastIndexOf('|') + 1);   // Idle, Walk, Run, Sprint, Jump, Fall, Land, Drive
                clip.loopTime = clip.name is not ("Jump" or "Land");
            }
            character.clipAnimations = clips;
            character.SaveAndReimport();

            var harbour = (ModelImporter)AssetImporter.GetAtPath(Root + "Environment/Harbour/Harbour.fbx");
            harbour.materialImportMode = ModelImporterMaterialImportMode.None;
            harbour.animationType = ModelImporterAnimationType.None;
            harbour.importTangents = ModelImporterTangents.CalculateMikk;
            harbour.SaveAndReimport();

            ImportStreet();
            ImportCity();
            ImportWestminster();
            Audio(Root + "Audio/Music_Harbour.ogg", AudioClipLoadType.Streaming);
            Audio(Root + "Audio/Ambience_Rain.ogg", AudioClipLoadType.CompressedInMemory);
        }

        static void Texture(string path, TextureImporterType type, int size, bool linear = false, bool clamp = false, bool mips = true, bool compressed = true)
        {
            var importer = (TextureImporter)AssetImporter.GetAtPath(path);
            importer.textureType = type;
            importer.sRGBTexture = !linear && type != TextureImporterType.NormalMap;
            importer.maxTextureSize = size;
            importer.mipmapEnabled = mips;
            importer.alphaIsTransparency = clamp;
            importer.wrapMode = clamp ? TextureWrapMode.Clamp : TextureWrapMode.Repeat;
            importer.npotScale = TextureImporterNPOTScale.None;
            importer.anisoLevel = 8;
            importer.textureCompression = compressed ? TextureImporterCompression.CompressedHQ : TextureImporterCompression.Uncompressed;
            importer.SaveAndReimport();
        }

        static void Audio(string path, AudioClipLoadType load)
        {
            var importer = (AudioImporter)AssetImporter.GetAtPath(path);
            AudioImporterSampleSettings settings = importer.defaultSampleSettings;
            settings.loadType = load;
            settings.compressionFormat = AudioCompressionFormat.Vorbis;
            settings.quality = 0.8f;
            importer.defaultSampleSettings = settings;
            importer.SaveAndReimport();
        }

        static void SetUpRendering()
        {
            PlayerSettings.colorSpace = ColorSpace.Linear;

            var renderer = LoadOrCreate(Generated + "URP_Renderer.asset", () => ScriptableObject.CreateInstance<UniversalRendererData>());
            renderer.postProcessData = AssetDatabase.LoadAssetAtPath<PostProcessData>("Packages/com.unity.render-pipelines.universal/Runtime/Data/PostProcessData.asset");
            renderer.renderingMode = RenderingMode.ForwardPlus;
            EditorUtility.SetDirty(renderer);

            string[] names = { "Low", "Medium", "High" };
            var pipelines = new UniversalRenderPipelineAsset[3];
            for (int i = 0; i < 3; i++)
            {
                pipelines[i] = LoadOrCreate(Generated + $"URP_{names[i]}.asset", () => UniversalRenderPipelineAsset.Create(renderer));
                var so = new SerializedObject(pipelines[i]);
                so.FindProperty("m_SupportsHDR").boolValue = true;
                so.FindProperty("m_RequireDepthTexture").boolValue = true;
                so.FindProperty("m_MSAA").intValue = new[] { 1, 2, 4 }[i];
                so.FindProperty("m_RenderScale").floatValue = new[] { 0.75f, 1f, 1f }[i];
                so.FindProperty("m_AdditionalLightShadowsSupported").boolValue = true;
                so.FindProperty("m_AdditionalLightsShadowmapResolution").intValue = new[] { 1024, 2048, 4096 }[i];
                so.FindProperty("m_AdditionalLightsPerObjectLimit").intValue = 8;
                so.FindProperty("m_SoftShadowsSupported").boolValue = i > 0;
                so.FindProperty("m_ShadowDistance").floatValue = new[] { 25f, 40f, 60f }[i];
                so.FindProperty("m_ReflectionProbeBlending").boolValue = true;
                so.FindProperty("m_ReflectionProbeBoxProjection").boolValue = true;
                so.ApplyModifiedPropertiesWithoutUndo();
                EditorUtility.SetDirty(pipelines[i]);
            }
            GraphicsSettings.defaultRenderPipeline = pipelines[2];

            var quality = new SerializedObject(AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/QualitySettings.asset")[0]);
            SerializedProperty levels = quality.FindProperty("m_QualitySettings");
            levels.arraySize = 3;
            for (int i = 0; i < 3; i++)
            {
                SerializedProperty level = levels.GetArrayElementAtIndex(i);
                level.FindPropertyRelative("name").stringValue = names[i];
                level.FindPropertyRelative("customRenderPipeline").objectReferenceValue = pipelines[i];
                level.FindPropertyRelative("realtimeReflectionProbes").boolValue = true;
                level.FindPropertyRelative("globalTextureMipmapLimit").intValue = i == 0 ? 1 : 0;
                level.FindPropertyRelative("anisotropicTextures").intValue = i == 0 ? 1 : 2;
                level.FindPropertyRelative("skinWeights").intValue = 4;
            }
            quality.FindProperty("m_CurrentQuality").intValue = 2;
            SerializedProperty defaults = quality.FindProperty("m_PerPlatformDefaultQuality");
            for (int i = 0; defaults != null && i < defaults.arraySize; i++)
                defaults.GetArrayElementAtIndex(i).FindPropertyRelative("second").intValue = 2;
            quality.ApplyModifiedPropertiesWithoutUndo();
            QualitySettings.SetQualityLevel(2, true);
        }

        static RuntimeAnimatorController BuildAnimator()
        {
            string path = Root + "Characters/BigG/BigG.controller";
            AssetDatabase.DeleteAsset(path);
            AnimationClip clip = AssetDatabase.LoadAllAssetsAtPath(Root + "Characters/BigG/BigG.fbx").OfType<AnimationClip>().First(c => c.name == "Idle");
            return AnimatorController.CreateAnimatorControllerAtPathWithClip(path, clip);
        }

        static void BuildPanel()
        {
            var panel = LoadOrCreate(Generated + "MenuPanel.asset", () => ScriptableObject.CreateInstance<PanelSettings>());
            panel.themeStyleSheet = AssetDatabase.LoadAssetAtPath<ThemeStyleSheet>(Root + "UI/Theme.tss");
            panel.scaleMode = PanelScaleMode.ScaleWithScreenSize;
            panel.referenceResolution = new Vector2Int(1920, 1080);
            panel.screenMatchMode = PanelScreenMatchMode.Expand;
            EditorUtility.SetDirty(panel);
        }

        /// <summary>Loaded from disk each time, because opening a new scene unloads anything the old one wasn't using.</summary>
        static PanelSettings Panel()
        {
            var panel = AssetDatabase.LoadAssetAtPath<PanelSettings>(Generated + "MenuPanel.asset");
            if (!panel) throw new System.InvalidOperationException("BIG G: MenuPanel.asset is missing.");
            return panel;
        }

        // ------------------------------------------------------------------ materials

        static Dictionary<string, Material> BuildMaterials()
        {
            var all = new Dictionary<string, Material>();
            Texture2D Tex(string name) => AssetDatabase.LoadAssetAtPath<Texture2D>(Root + name);

            Material Lit(string name, Color colour, float smoothness, float metallic = 0f, string albedo = null, string normal = null, string mask = null)
            {
                Material m = NewMaterial(name, "Universal Render Pipeline/Lit");
                m.SetColor("_BaseColor", colour);
                m.SetFloat("_Smoothness", smoothness);
                m.SetFloat("_Metallic", metallic);
                if (albedo != null) m.SetTexture("_BaseMap", Tex(albedo));
                if (normal != null) { m.SetTexture("_BumpMap", Tex(normal)); m.EnableKeyword("_NORMALMAP"); }
                if (mask != null) { m.SetTexture("_MetallicGlossMap", Tex(mask)); m.EnableKeyword("_METALLICSPECGLOSSMAP"); }
                return all[name] = m;
            }

            Material Backdrop(string name, Color facade, Color emission, string map = null)
            {
                Material m = NewMaterial(name, "BigG/Backdrop");
                m.SetColor("_BaseColor", facade);
                m.SetColor("_Emission", emission);
                m.SetTexture("_MainTex", map != null ? Tex(map) : null);   // null falls back to the shader's plain white
                return all[name] = m;
            }

            Lit("BigG", Color.white, 0.8f, 0f, "Characters/BigG/BigG_BaseColor.png", "Characters/BigG/BigG_Normal.png", "Characters/BigG/BigG_MetallicSmoothness.png");
            Lit("Quay", Color.white, 1f, 0f, "Textures/Quay_BaseColor.jpg", "Textures/Quay_Normal.png", "Textures/Quay_MetallicSmoothness.png");
            Lit("Iron", Linear(.012f, .016f, .018f), 0.74f, 0.1f);
            Lit("PhoneRed", Linear(.50f, .010f, .008f), 0.70f);

            Backdrop("City", Linear(.022f, .025f, .031f), new Color(3.2f, 3.0f, 2.8f), "Textures/City_Windows.png");
            Backdrop("CityDark", Linear(.012f, .015f, .020f), Color.black);
            Backdrop("Glass", Linear(.012f, .018f, .026f), new Color(2.3f, 2.4f, 2.6f), "Textures/Glass_Tower.png");
            Backdrop("Stone", Color.black, new Color(1.15f, 1.02f, 0.92f), "Textures/Landmark_Stone.png");
            Backdrop("ClockFace", Color.black, new Color(3.4f, 3.2f, 2.8f), "Textures/Clock_Face.png");
            Backdrop("Slate", Linear(.040f, .050f, .066f), Color.black);
            Backdrop("DomeLead", Linear(.105f, .125f, .150f), Color.black);
            Backdrop("BridgeSteel", Linear(.045f, .110f, .185f), Color.black);
            Backdrop("WheelGlow", Color.black, new Color(1.5f, 2.1f, 3.6f));
            Backdrop("WheelSpoke", Linear(.045f, .055f, .080f), Color.black);
            Backdrop("PhoneGlow", Color.black, new Color(1.45f, 1.25f, 0.95f), "Textures/Phone_Interior.png");
            Backdrop("PhoneSign", Color.black, new Color(1.35f, 1.25f, 1.05f), "Textures/Phone_Sign.png");
            Backdrop("BusRed", new Color(.82f, .13f, .11f), Color.black);
            Backdrop("BusWindows", Color.black, new Color(.75f, .55f, .30f));
            Backdrop("LampGlow", Color.black, new Color(7f, 4.4f, 2.1f));
            Backdrop("DotAmber", Color.black, new Color(16f, 8f, 2.6f));
            Backdrop("DotWhite", Color.black, new Color(12f, 13f, 14f));
            Backdrop("DotWheel", Color.black, new Color(5f, 7f, 12f));
            Backdrop("DotRed", Color.black, new Color(16f, 0.9f, 0.5f));

            Material water = NewMaterial("Water", "BigG/Harbour Water");
            water.SetTexture("_NormalMap", Tex("Textures/Water_Normal.png"));
            all["Water"] = water;

            Material rain = NewMaterial("Rain", "BigG/Additive");
            rain.SetTexture("_MainTex", Tex("Textures/RainStreak.png"));
            rain.SetColor("_Color", new Color(0.75f, 0.82f, 0.95f, 1f));
            all["Rain"] = rain;

            Material halo = NewMaterial("LampHalo", "BigG/Additive");
            halo.SetTexture("_MainTex", Tex("Textures/Glow.png"));
            halo.SetColor("_Color", new Color(1f, 0.6f, 0.28f, 0.30f));
            all["LampHalo"] = halo;

            Material sky = NewMaterial("Sky", "Skybox/Panoramic");
            sky.SetTexture("_MainTex", Tex("Textures/Sky.png"));
            sky.SetFloat("_Mapping", 1f);
            sky.SetFloat("_ImageType", 0f);
            sky.SetFloat("_Exposure", 0.8f);
            sky.SetColor("_Tint", new Color(0.5f, 0.5f, 0.5f, 0.5f));
            all["Sky"] = sky;
            StreetMaterials(Lit, Backdrop);
            CityMaterials(all, Lit);
            WestminsterMaterials(all, Lit);
            return all;
        }

        static Material NewMaterial(string name, string shader)
        {
            Shader found = Shader.Find(shader);
            if (!found) throw new System.InvalidOperationException($"BIG G: shader '{shader}' is missing.");
            string path = Materials + name + ".mat";
            var material = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (!material)
            {
                material = new Material(found);
                AssetDatabase.CreateAsset(material, path);
            }
            material.shader = found;
            EditorUtility.SetDirty(material);
            return material;
        }

        // ------------------------------------------------------------------ scenes

        static void BuildMenuScene(Dictionary<string, Material> materials, RuntimeAnimatorController idle)
        {
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            Ambient(materials["Sky"]);

            Transform lights = BuildThames(materials);
            GameObject bigG = PlaceCharacter(materials["BigG"], idle);
            Transform head = bigG.GetComponentsInChildren<Transform>().FirstOrDefault(t => t.name == "Head") ?? bigG.transform;

            // Lights. Positions go through P(), which takes the coordinates the set was modelled in.
            Spot(lights, "Key (street lamp)", P(2.3f, -3f, 3.6f), P(0, 0, 1.35f), 17f, new Color(1f, .74f, .46f), 46f, true);
            Spot(lights, "Rim (cool)", P(-3.2f, 2f, 2.7f), P(0, 0, 1.45f), 15f, new Color(.45f, .67f, 1f), 50f, false);
            Spot(lights, "Fill", P(-2.6f, -4.2f, 1.7f), P(0, 0, 1.2f), 2.4f, new Color(.5f, .66f, .92f), 50f, false);
            var probe = new GameObject("Wet Ground Reflections").AddComponent<ReflectionProbe>();
            probe.transform.position = P(-1f, -1.5f, 1.1f);
            probe.mode = ReflectionProbeMode.Realtime;
            probe.refreshMode = ReflectionProbeRefreshMode.OnAwake;
            probe.timeSlicingMode = ReflectionProbeTimeSlicingMode.NoTimeSlicing;
            probe.resolution = 512;
            probe.hdr = true;
            probe.farClipPlane = 900f;
            probe.size = new Vector3(60f, 40f, 40f);
            probe.cullingMask = ~((1 << CharacterLayer) | (1 << 4));

            Rain(materials["Rain"]);

            // Camera
            Volume volume = PostProcessing();
            var cameraObject = new GameObject("Menu Camera") { tag = "MainCamera" };
            var camera = cameraObject.AddComponent<Camera>();
            camera.nearClipPlane = 0.1f;
            camera.farClipPlane = 900f;
            var extra = camera.GetUniversalAdditionalCameraData();
            extra.renderPostProcessing = true;
            extra.dithering = true;
            cameraObject.AddComponent<AudioListener>();
            var rig = cameraObject.AddComponent<MenuCameraRig>();
            var title = new MenuCameraRig.Shot { position = P(-.9f, -6.4f, .85f), lookAt = P(-1.35f, 0, 1.5f), focalLength = 38f };
            var main = new MenuCameraRig.Shot { position = P(-.50f, -3.55f, 1.42f), lookAt = P(-.66f, 0, 1.36f), focalLength = 50f };
            var close = new MenuCameraRig.Shot { position = P(-.42f, -3.05f, 1.50f), lookAt = P(-.68f, 0, 1.44f), focalLength = 50f };
            rig.Configure(title, main, close, head, volume);
            cameraObject.transform.position = title.position;
            cameraObject.transform.rotation = Quaternion.LookRotation(title.lookAt - title.position);
            camera.fieldOfView = 29.8f;

            WaterReflection(camera);

            // Menu
            var menu = new GameObject("Main Menu");
            var document = menu.AddComponent<UIDocument>();
            document.panelSettings = Panel();
            document.visualTreeAsset = AssetDatabase.LoadAssetAtPath<VisualTreeAsset>(Root + "UI/MainMenu.uxml");
            AudioSource music = Source(menu, "Music", "Audio/Music_Harbour.ogg");
            AudioSource rain = Source(menu, "Rain", "Audio/Ambience_Rain.ogg");
            AudioSource effects = Source(menu, "Effects", null);
            AudioClip Clip(string file) => AssetDatabase.LoadAssetAtPath<AudioClip>(Root + "Audio/" + file);
            menu.AddComponent<MainMenuController>().Configure(rig, music, rain, effects, Clip("UI_Move.wav"), Clip("UI_Select.wav"), Clip("UI_Back.wav"));

            EditorSceneManager.SaveScene(scene, MenuScene);
        }

        static void WaterReflection(Camera camera)
        {
            var mirrorObject = new GameObject("Water Reflection Camera");
            var mirror = mirrorObject.AddComponent<Camera>();
            mirror.cullingMask = 1 << BackdropLayer;
            mirror.farClipPlane = 900f;
            mirror.allowMSAA = false;
            mirror.depth = -10;
            mirrorObject.AddComponent<HarbourReflection>().Configure(camera, WaterHeight);
        }

        /// <summary>The river, the skyline, the quay with its lamps and phone box, and the traffic. Shared by the menu and the game.</summary>
        static Transform BuildThames(Dictionary<string, Material> materials)
        {
            var harbour = (GameObject)PrefabUtility.InstantiatePrefab(AssetDatabase.LoadAssetAtPath<GameObject>(Root + "Environment/Harbour/Harbour.fbx"));
            harbour.name = "Thames";
            foreach (MeshRenderer part in harbour.GetComponentsInChildren<MeshRenderer>())
            {
                part.sharedMaterial = materials[MaterialFor(part.name)];
                bool near = part.name.StartsWith("Quay") || part.name.StartsWith("PhoneBox");
                part.shadowCastingMode = near ? ShadowCastingMode.On : ShadowCastingMode.Off;
                if (part.name == "Water") part.gameObject.layer = 4;
                else if (!near && !part.name.StartsWith("Lamp")) part.gameObject.layer = BackdropLayer;
            }

            var lights = new GameObject("Lights").transform;
            foreach (float x in new[] { -6.2f, 2.35f, 10.9f })
            {
                var lamp = new GameObject("Lamp").AddComponent<Light>();
                lamp.transform.SetParent(lights);
                lamp.transform.position = P(x, 2.3f, 3.5f);
                lamp.type = LightType.Point;
                lamp.color = new Color(1f, .64f, .32f);
                lamp.intensity = 4f;
                lamp.range = 12f;

                GameObject halo = GameObject.CreatePrimitive(PrimitiveType.Quad);
                halo.name = "Halo";
                Object.DestroyImmediate(halo.GetComponent<Collider>());
                halo.transform.SetParent(lamp.transform, false);
                halo.transform.localScale = Vector3.one * 3.4f;
                halo.GetComponent<MeshRenderer>().sharedMaterial = materials["LampHalo"];
                halo.AddComponent<Billboard>();
            }

            var phone = new GameObject("Phone Box Light").AddComponent<Light>();
            phone.transform.SetParent(lights);
            phone.transform.position = P(1.3f, 2.05f, 1.6f);   // inside the box, spilling out over the paving
            phone.type = LightType.Point;
            phone.color = new Color(1f, .74f, .46f);
            phone.intensity = 2.2f;
            phone.range = 4.5f;

            // Traffic, driving on the left. The bridge deck is 9.5 m up; the Embankment runs along the north bank.
            Traffic("Bridge Cars (oncoming)", materials["DotWhite"], 9, P(-250, 235.5f, 10.6f), P(-22, 235.5f, 10.6f), .55f);
            Traffic("Bridge Cars (leaving)", materials["DotRed"], 9, P(-22, 240.5f, 10.6f), P(-250, 240.5f, 10.6f), .5f);
            Traffic("Embankment (oncoming)", materials["DotWhite"], 12, P(-34, 230.6f, 1.1f), P(290, 230.6f, 1.1f), .55f);
            Traffic("Embankment (leaving)", materials["DotRed"], 10, P(290, 229.6f, 1.1f), P(-34, 229.6f, 1.1f), .5f);
            Buses("Bridge Buses", materials, 3, P(-250, 232.6f, 9.7f), P(-22, 232.6f, 9.7f));
            Buses("Embankment Buses", materials, 2, P(290, 228.6f, 0.1f), P(-34, 228.6f, 0.1f));
            return lights;
        }

        // ------------------------------------------------------------------ helpers

        /// <summary>Converts the set's modelling coordinates (x right, y away, z up) to Unity's.</summary>
        static Vector3 P(float x, float y, float z) => new Vector3(-x, z, -y);

        static Color Linear(float r, float g, float b) => new Color(r, g, b).gamma;

        static string MaterialFor(string part) => part switch
        {
            "Quay_Ground" or "Quay_Coping" => "Quay",
            "Quay_Ironwork" => "Iron",
            "Lamp_Globes" => "LampGlow",
            "PhoneBox_Frame" => "PhoneRed",
            "PhoneBox_Glass" => "PhoneGlow",
            "PhoneBox_Sign" => "PhoneSign",
            "City_Buildings" => "City",
            "City_Towers" => "Glass",
            "Landmark_Stone" => "Stone",
            "Landmark_Roofs" => "Slate",
            "London_Dome" => "DomeLead",
            "Clock_Faces" => "ClockFace",
            "Bridge_Steel" => "BridgeSteel",
            "Wheel_Rim" => "WheelGlow",
            "Wheel_Spokes" => "WheelSpoke",
            "Dots_Wheel" => "DotWheel",
            "Dots_Amber" => "DotAmber",
            "Dots_White" => "DotWhite",
            "Dots_Red" => "DotRed",
            "Water" => "Water",
            _ => "CityDark"
        };

        static void Ambient(Material sky)
        {
            RenderSettings.skybox = sky;
            RenderSettings.ambientMode = AmbientMode.Trilight;
            RenderSettings.ambientSkyColor = Linear(.040f, .050f, .066f);
            RenderSettings.ambientEquatorColor = Linear(.044f, .040f, .038f);
            RenderSettings.ambientGroundColor = Linear(.012f, .012f, .013f);
            RenderSettings.fog = false;
        }

        static GameObject PlaceCharacter(Material material, RuntimeAnimatorController idle)
        {
            var bigG = (GameObject)PrefabUtility.InstantiatePrefab(AssetDatabase.LoadAssetAtPath<GameObject>(Root + "Characters/BigG/BigG.fbx"));
            bigG.name = "Big G";
            foreach (Transform t in bigG.GetComponentsInChildren<Transform>()) t.gameObject.layer = CharacterLayer;
            foreach (SkinnedMeshRenderer body in bigG.GetComponentsInChildren<SkinnedMeshRenderer>())
            {
                body.sharedMaterial = material;
                body.quality = SkinQuality.Bone4;
                body.updateWhenOffscreen = true;
            }
            var animator = bigG.GetComponent<Animator>();
            if (!animator) animator = bigG.AddComponent<Animator>();
            animator.runtimeAnimatorController = idle;
            animator.applyRootMotion = false;
            return bigG;
        }

        static void Spot(Transform parent, string name, Vector3 from, Vector3 to, float intensity, Color colour, float angle, bool shadows)
        {
            var light = new GameObject(name).AddComponent<Light>();
            light.transform.SetParent(parent);
            light.transform.position = from;
            light.transform.rotation = Quaternion.LookRotation(to - from);
            light.type = LightType.Spot;
            light.spotAngle = angle;
            light.innerSpotAngle = angle * 0.45f;
            light.range = 16f;
            light.intensity = intensity;
            light.color = colour;
            light.shadows = shadows ? LightShadows.Soft : LightShadows.None;
            light.shadowBias = 0.02f;
            light.shadowNormalBias = 0.2f;
        }

        static void Traffic(string name, Material material, int count, Vector3 from, Vector3 to, float size)
        {
            var lane = new GameObject(name);
            for (int i = 0; i < count; i++)
            {
                GameObject car = GameObject.CreatePrimitive(PrimitiveType.Sphere);
                car.name = "Car";
                car.layer = BackdropLayer;
                Object.DestroyImmediate(car.GetComponent<Collider>());
                car.transform.SetParent(lane.transform);
                car.transform.position = Vector3.Lerp(from, to, (i + 0.5f) / count);
                car.transform.localScale = Vector3.one * size;
                var renderer = car.GetComponent<MeshRenderer>();
                renderer.sharedMaterial = material;
                renderer.shadowCastingMode = ShadowCastingMode.Off;
            }
            lane.AddComponent<TrafficLights>().Configure(from, to);
        }

        /// <summary>Red double-deckers with both decks lit.</summary>
        static void Buses(string name, Dictionary<string, Material> materials, int count, Vector3 from, Vector3 to)
        {
            var lane = new GameObject(name);
            for (int i = 0; i < count; i++)
            {
                var bus = new GameObject("Bus").transform;
                bus.SetParent(lane.transform);
                bus.position = Vector3.Lerp(from, to, (i + 0.5f) / count);
                Block(bus, "Body", materials["BusRed"], new Vector3(0f, 2.35f, 0f), new Vector3(10.8f, 4.1f, 2.5f));
                Block(bus, "Lower deck", materials["BusWindows"], new Vector3(0f, 1.75f, 0f), new Vector3(9.8f, 0.85f, 2.56f));
                Block(bus, "Upper deck", materials["BusWindows"], new Vector3(0f, 3.45f, 0f), new Vector3(10.3f, 0.75f, 2.56f));
            }
            var traffic = lane.AddComponent<TrafficLights>();
            traffic.Configure(from, to, 7f, 9f);
        }

        static void Block(Transform parent, string name, Material material, Vector3 position, Vector3 size)
        {
            GameObject block = GameObject.CreatePrimitive(PrimitiveType.Cube);
            block.name = name;
            block.layer = BackdropLayer;
            Object.DestroyImmediate(block.GetComponent<Collider>());
            block.transform.SetParent(parent, false);
            block.transform.localPosition = position;
            block.transform.localScale = size;
            var renderer = block.GetComponent<MeshRenderer>();
            renderer.sharedMaterial = material;
            renderer.shadowCastingMode = ShadowCastingMode.Off;
        }

        static ParticleSystem Rain(Material material)
        {
            var rain = new GameObject("Rain").AddComponent<ParticleSystem>();
            rain.transform.position = P(-1f, 2f, 6.5f);
            rain.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);

            ParticleSystem.MainModule main = rain.main;
            main.prewarm = true;
            main.loop = true;
            main.startLifetime = 0.95f;
            main.startSpeed = 0f;
            main.startSize = new ParticleSystem.MinMaxCurve(0.006f, 0.011f);
            main.startColor = new ParticleSystem.MinMaxGradient(new Color(1, 1, 1, 0.10f), new Color(1, 1, 1, 0.26f));
            main.maxParticles = 4000;
            main.simulationSpace = ParticleSystemSimulationSpace.World;

            ParticleSystem.EmissionModule emission = rain.emission;
            emission.rateOverTime = 2600f;
            ParticleSystem.ShapeModule shape = rain.shape;
            shape.shapeType = ParticleSystemShapeType.Box;
            shape.scale = new Vector3(14f, 0.1f, 12f);
            ParticleSystem.VelocityOverLifetimeModule velocity = rain.velocityOverLifetime;
            velocity.enabled = true;
            velocity.space = ParticleSystemSimulationSpace.World;
            velocity.x = new ParticleSystem.MinMaxCurve(0.7f, 1.1f);
            velocity.y = new ParticleSystem.MinMaxCurve(-9.5f, -8f);
            velocity.z = new ParticleSystem.MinMaxCurve(-0.1f, 0.1f);

            var renderer = rain.GetComponent<ParticleSystemRenderer>();
            renderer.sharedMaterial = material;
            renderer.renderMode = ParticleSystemRenderMode.Stretch;
            renderer.lengthScale = 1f;
            renderer.velocityScale = 0.022f;
            renderer.shadowCastingMode = ShadowCastingMode.Off;
            rain.Play();
            return rain;
        }

        static Volume PostProcessing(string look = "MenuLook", bool shallowFocus = true)
        {
            string path = Generated + look + ".asset";
            AssetDatabase.DeleteAsset(path);
            var profile = ScriptableObject.CreateInstance<VolumeProfile>();
            AssetDatabase.CreateAsset(profile, path);

            T Add<T>() where T : VolumeComponent
            {
                T component = profile.Add<T>();
                component.hideFlags = HideFlags.HideInInspector | HideFlags.HideInHierarchy;
                AssetDatabase.AddObjectToAsset(component, profile);
                return component;
            }

            var tone = Add<Tonemapping>();
            tone.mode.Override(TonemappingMode.Neutral);
            var bloom = Add<Bloom>();
            bloom.threshold.Override(1.05f);
            bloom.intensity.Override(0.38f);
            bloom.scatter.Override(0.66f);
            if (shallowFocus)
            {
                var focus = Add<DepthOfField>();
                focus.mode.Override(DepthOfFieldMode.Bokeh);
                focus.focusDistance.Override(6.4f);
                focus.focalLength.Override(52f);
                focus.aperture.Override(1.8f);
                focus.bladeCount.Override(7);
            }
            var colour = Add<ColorAdjustments>();
            colour.postExposure.Override(0.15f);
            colour.contrast.Override(12f);
            colour.saturation.Override(-4f);
            var vignette = Add<Vignette>();
            vignette.intensity.Override(0.26f);
            vignette.smoothness.Override(0.5f);
            var grain = Add<FilmGrain>();
            grain.type.Override(FilmGrainLookup.Medium2);
            grain.intensity.Override(0.16f);
            EditorUtility.SetDirty(profile);
            AssetDatabase.SaveAssets();

            var volume = new GameObject("Post Processing").AddComponent<Volume>();
            volume.isGlobal = true;
            volume.sharedProfile = profile;
            return volume;
        }

        static AudioSource Source(GameObject parent, string name, string clip)
        {
            var source = new GameObject(name).AddComponent<AudioSource>();
            source.transform.SetParent(parent.transform);
            source.playOnAwake = false;
            source.spatialBlend = 0f;
            source.loop = clip != null;
            if (clip != null) source.clip = AssetDatabase.LoadAssetAtPath<AudioClip>(Root + clip);
            return source;
        }

        static T LoadOrCreate<T>(string path, System.Func<T> create) where T : Object
        {
            var asset = AssetDatabase.LoadAssetAtPath<T>(path);
            if (asset) return asset;
            asset = create();
            AssetDatabase.CreateAsset(asset, path);
            return asset;
        }
    }
}
