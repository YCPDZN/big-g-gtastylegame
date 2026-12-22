using System;
using System.Collections.Generic;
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
    /// The first city, Lundown, built round Threadneedless Street. The game now uses Westminster (WestminsterBuilder.cs);
    /// "BIG G > Rebuild Old Lundown" still makes this one.
    /// </summary>
    static partial class MenuSceneBuilder
    {
        const string StreetScene = Root + "Scenes/Lundown.unity";
        const int PropLayer = 10;

        // Lamp posts and shop fronts, in the coordinates the street was modelled in (x across, y along).
        static readonly Vector2[] StreetLamps =
        {
            new Vector2(4.15f, -24f), new Vector2(-4.15f, -39.5f), new Vector2(4.15f, -55f), new Vector2(-4.15f, -70.5f),
            new Vector2(4.15f, -86f), new Vector2(-4.15f, -101.5f), new Vector2(-12.5f, -11.2f), new Vector2(12.5f, -11.2f)
        };
        static readonly Vector2[] ShopFronts =
        {
            new Vector2(-5.3f, -98f), new Vector2(-5.3f, -91.6f), new Vector2(-5.3f, -74.5f), new Vector2(-5.3f, -68.3f), new Vector2(-5.3f, -62.1f),
            new Vector2(-5.3f, -38.9f), new Vector2(-5.3f, -32.3f), new Vector2(-5.3f, -15.9f), new Vector2(5.3f, -34f), new Vector2(5.3f, -40.4f),
            new Vector2(5.3f, -68.75f), new Vector2(5.3f, -75.05f), new Vector2(5.3f, -81.35f), new Vector2(5.3f, -98.95f), new Vector2(5.3f, -105.45f),
            new Vector2(0f, -116.5f), new Vector2(-21.4f, -12.5f), new Vector2(21.4f, -12.5f)
        };

        [MenuItem("BIG G/Rebuild Old Lundown", priority = 40)]
        static void RebuildLundown()
        {
            if (!EditorUtility.DisplayDialog("Rebuild old Lundown?", "This replaces the scene Lundown.unity with a fresh copy of the made-up city. Westminster is not touched.", "Rebuild", "Cancel")) return;
            if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            NameLayers();
            ImportSettings();
            BuildStreetScene(BuildMaterials(), BuildLocomotion());
            AssetDatabase.SaveAssets();
        }

        static void ListScenes() =>
            EditorBuildSettings.scenes = new[] { MenuScene, IntroScene, OfficeScenePath, WestminsterScene }.Where(System.IO.File.Exists).Select(path => new EditorBuildSettingsScene(path, true)).ToArray();

        static void ImportStreet()
        {
            foreach (string colour in new[] { "Brick_Stock.jpg", "Brick_Red.jpg", "Road_BaseColor.jpg", "Ghost_Signs.jpg", "Windows_Lit.png", "Shop_Interiors.png", "Shop_Signs.png", "Street_Name.png" })
                Texture(Root + "Textures/" + colour, TextureImporterType.Default, 2048);
            Texture(Root + "Textures/Brick_Normal.png", TextureImporterType.NormalMap, 1024);
            Texture(Root + "Textures/Road_Normal.png", TextureImporterType.NormalMap, 1024);
            Texture(Root + "Textures/Road_MetallicSmoothness.png", TextureImporterType.Default, 1024, linear: true);

            var street = (ModelImporter)AssetImporter.GetAtPath(Root + "Environment/Street/Street.fbx");
            street.materialImportMode = ModelImporterMaterialImportMode.None;
            street.animationType = ModelImporterAnimationType.None;
            street.importTangents = ModelImporterTangents.CalculateMikk;
            street.SaveAndReimport();
        }

        delegate Material LitMaker(string name, Color colour, float smoothness, float metallic = 0f, string albedo = null, string normal = null, string mask = null);
        delegate Material BackdropMaker(string name, Color facade, Color emission, string map = null);

        static void StreetMaterials(LitMaker lit, BackdropMaker glow)
        {
            const string t = "Textures/";
            lit("BrickStock", Color.white, 0.28f, 0f, t + "Brick_Stock.jpg", t + "Brick_Normal.png");
            lit("BrickRed", Color.white, 0.28f, 0f, t + "Brick_Red.jpg", t + "Brick_Normal.png");
            lit("GhostSign", Color.white, 0.22f, 0f, t + "Ghost_Signs.jpg");
            lit("Road", Color.white, 1f, 0f, t + "Road_BaseColor.jpg", t + "Road_Normal.png", t + "Road_MetallicSmoothness.png");
            lit("ShopSign", Color.white, 0.5f, 0f, t + "Shop_Signs.png");
            lit("StreetName", Color.white, 0.5f, 0f, t + "Street_Name.png");
            lit("Stucco", Linear(.42f, .40f, .36f), 0.25f);
            lit("TrimWhite", Linear(.62f, .61f, .57f), 0.5f);
            lit("WindowDark", Linear(.008f, .010f, .013f), 0.93f);
            lit("RoofSlate", Linear(.035f, .040f, .050f), 0.5f);
            lit("DoorBlue", Linear(.02f, .06f, .16f), 0.72f);
            lit("DoorRed", Linear(.24f, .012f, .012f), 0.72f);
            lit("DoorBlack", Linear(.012f, .012f, .014f), 0.75f);
            lit("DoorGreen", Linear(.012f, .07f, .045f), 0.72f);
            lit("ChimneyPot", Linear(.24f, .09f, .05f), 0.15f);
            lit("AwningRed", Linear(.35f, .02f, .02f), 0.3f);
            lit("AwningGreen", Linear(.03f, .16f, .10f), 0.3f);
            lit("PaintWhite", Linear(.55f, .55f, .53f), 0.55f);
            lit("PaintYellow", Linear(.55f, .36f, .02f), 0.55f);
            lit("BenchWood", Linear(.10f, .055f, .03f), 0.45f);
            glow("WindowLit", Color.black, new Color(1.25f, 1.2f, 1.15f), t + "Windows_Lit.png");
            glow("ShopInterior", Color.black, new Color(1.35f, 1.3f, 1.25f), t + "Shop_Interiors.png");
            glow("LanternGlow", Color.black, new Color(7f, 4.4f, 2.1f));
            glow("BeaconGlow", Color.black, new Color(5.5f, 2.4f, 0.25f));
        }

        static string StreetMaterialFor(string part) => part.Substring(3) switch
        {
            "Trim" => "TrimWhite",
            "WinLit" => "WindowLit",
            "WinDark" => "WindowDark",
            "ShopIn" => "ShopInterior",
            "Sign" => "ShopSign",
            "Slate" => "RoofSlate",
            "DoorA" => "DoorBlue",
            "DoorB" => "DoorRed",
            "DoorC" => "DoorBlack",
            "Pot" => "ChimneyPot",
            "AwnR" => "AwningRed",
            "AwnG" => "AwningGreen",
            "ShopFrameG" => "DoorGreen",
            "ShopFrameR" => "DoorRed",
            "ShopFrameB" => "DoorBlack",
            "GhostSigns" => "GhostSign",
            "Pavement" or "Kerb" => "Quay",
            "LinesWhite" => "PaintWhite",
            "LinesYellow" => "PaintYellow",
            "Lanterns" => "LanternGlow",
            "Beacons" => "BeaconGlow",
            "PillarBox" => "PhoneRed",
            "Benches" => "BenchWood",
            "Nameplates" => "StreetName",
            string same => same            // BrickStock, BrickRed, Stucco, Iron, Road
        };

        /// <summary>
        /// Idle; a walk-run-sprint blend (the gaits share a rhythm, so the feet stay matched between them);
        /// jump, fall and land; and sitting at the wheel.
        /// </summary>
        static RuntimeAnimatorController BuildLocomotion()
        {
            string path = Root + "Characters/BigG/Player.controller";
            AssetDatabase.DeleteAsset(path);
            var clips = AssetDatabase.LoadAllAssetsAtPath(Root + "Characters/BigG/BigG.fbx").OfType<AnimationClip>().Where(c => !c.name.StartsWith("__")).ToDictionary(c => c.name);

            AnimatorController controller = AnimatorController.CreateAnimatorControllerAtPath(path);
            controller.AddParameter("Speed", AnimatorControllerParameterType.Float);
            controller.AddParameter("Cadence", AnimatorControllerParameterType.Float);
            controller.AddParameter("Grounded", AnimatorControllerParameterType.Bool);
            controller.AddParameter("Jump", AnimatorControllerParameterType.Trigger);
            controller.AddParameter("Driving", AnimatorControllerParameterType.Bool);
            AnimatorControllerParameter[] parameters = controller.parameters;
            foreach (AnimatorControllerParameter p in parameters) if (p.name == "Grounded") p.defaultBool = true;
            controller.parameters = parameters;
            AnimatorStateMachine machine = controller.layers[0].stateMachine;

            AnimatorState idle = machine.AddState("Idle");
            idle.motion = clips["Idle"];
            machine.defaultState = idle;

            AnimatorState move = controller.CreateBlendTreeInController("Move", out BlendTree blend, 0);
            blend.blendParameter = "Speed";
            blend.useAutomaticThresholds = false;
            blend.AddChild(clips["Walk"], 1.5f);
            blend.AddChild(clips["Run"], 4.8f);
            blend.AddChild(clips["Sprint"], 7f);
            move.speedParameterActive = true;
            move.speedParameter = "Cadence";

            AnimatorState jump = machine.AddState("Jump");
            jump.motion = clips["Jump"];
            AnimatorState fall = machine.AddState("Fall");
            fall.motion = clips["Fall"];
            AnimatorState land = machine.AddState("Land");
            land.motion = clips["Land"];
            AnimatorState drive = machine.AddState("Drive");
            drive.motion = clips["Drive"];

            AnimatorStateTransition Link(AnimatorState from, AnimatorState to, float duration, float exitTime = -1f)
            {
                AnimatorStateTransition t = from.AddTransition(to);
                t.hasExitTime = exitTime >= 0f;
                if (exitTime >= 0f) t.exitTime = exitTime;
                t.duration = duration;
                return t;
            }
            AnimatorStateTransition Any(AnimatorState to, float duration)
            {
                AnimatorStateTransition t = machine.AddAnyStateTransition(to);
                t.hasExitTime = false;
                t.duration = duration;
                t.canTransitionToSelf = false;
                return t;
            }

            Link(idle, move, 0.14f).AddCondition(AnimatorConditionMode.Greater, 0.15f, "Speed");
            Link(move, idle, 0.22f).AddCondition(AnimatorConditionMode.Less, 0.15f, "Speed");
            Any(drive, 0.3f).AddCondition(AnimatorConditionMode.If, 0f, "Driving");
            Link(drive, idle, 0.25f).AddCondition(AnimatorConditionMode.IfNot, 0f, "Driving");
            Any(jump, 0.08f).AddCondition(AnimatorConditionMode.If, 0f, "Jump");
            Link(jump, fall, 0.15f, 0.85f);
            Link(jump, land, 0.08f, 0.6f).AddCondition(AnimatorConditionMode.If, 0f, "Grounded");
            foreach (AnimatorState state in new[] { idle, move })
                Link(state, fall, 0.2f).AddCondition(AnimatorConditionMode.IfNot, 0f, "Grounded");
            Link(fall, land, 0.06f).AddCondition(AnimatorConditionMode.If, 0f, "Grounded");
            Link(land, move, 0.15f, 0.3f).AddCondition(AnimatorConditionMode.Greater, 0.15f, "Speed");
            Link(land, idle, 0.2f, 0.75f);
            EditorUtility.SetDirty(controller);
            return controller;
        }

        static void BuildStreetScene(Dictionary<string, Material> materials, RuntimeAnimatorController locomotion)
        {
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            Ambient(materials["Sky"]);
            RenderSettings.ambientSkyColor = Linear(.062f, .076f, .100f);
            RenderSettings.ambientEquatorColor = Linear(.058f, .054f, .052f);
            RenderSettings.ambientGroundColor = Linear(.020f, .019f, .019f);

            Transform lights = BuildThames(materials);
            foreach (MeshRenderer part in GameObject.Find("Thames").GetComponentsInChildren<MeshRenderer>())
            {
                if (part.name is "Quay_Ground" or "Quay_Coping" or "Quay_Ironwork" or "PhoneBox_Frame") part.gameObject.AddComponent<MeshCollider>();
                if (part.name == "Quay_Ironwork") part.gameObject.layer = PropLayer;
            }

            var street = (GameObject)PrefabUtility.InstantiatePrefab(AssetDatabase.LoadAssetAtPath<GameObject>(Root + "Environment/Street/Street.fbx"));
            street.name = "Threadneedless Street";
            foreach (MeshRenderer part in street.GetComponentsInChildren<MeshRenderer>())
            {
                part.sharedMaterial = materials[StreetMaterialFor(part.name)];
                bool glows = part.name is "St_WinLit" or "St_ShopIn" or "St_Lanterns" or "St_Beacons";
                bool flat = part.name is "St_LinesWhite" or "St_LinesYellow" or "St_Road" or "St_Pavement" or "St_GhostSigns" or "St_Nameplates";
                part.shadowCastingMode = glows || flat ? ShadowCastingMode.Off : ShadowCastingMode.On;
                if (part.name is "St_Road" or "St_Pavement" or "St_Kerb" or "St_PillarBox" or "St_Iron" or "St_Benches") part.gameObject.AddComponent<MeshCollider>();
                if (part.name is "St_Iron" or "St_Benches") part.gameObject.layer = PropLayer;
            }

            // Simple blocks stand in for the buildings, and an invisible rail keeps him out of the river.
            var walls = new GameObject("Walls").transform;
            // The terraces either side, broken by the alleys through to the mews at 45-51 m.
            Wall(walls, "West terrace, south", -11.51f, -84.5f, 9.8f, 67f);
            Wall(walls, "West terrace, north", -11.51f, -29.5f, 9.8f, 31f);
            Wall(walls, "East terrace, south", 11.51f, -84.5f, 9.8f, 67f);
            Wall(walls, "East terrace, north", 11.51f, -29.5f, 9.8f, 31f);
            Wall(walls, "Pub", 0f, -122.6f, 20f, 9.6f);
            Wall(walls, "River front, west", -21.4f, -18.8f, 10.2f, 9.8f);
            Wall(walls, "River front, east", 21.4f, -18.8f, 10.2f, 9.8f);
            Wall(walls, "Wharf, west", -31.1f, -5f, 9.8f, 24f);
            Wall(walls, "Wharf, east", 31.1f, -5f, 9.8f, 24f);
            Wall(walls, "River rail", 0f, 3.4f, 56f, 1f);

            foreach (Vector2 lamp in StreetLamps)
            {
                // The light hangs just in front of the lantern so its frame doesn't block it.
                float inward = Mathf.Abs(lamp.x) < 6f ? -Mathf.Sign(lamp.x) * 0.35f : 0f;
                Vector3 at = P(lamp.x + inward, lamp.y + (inward == 0f ? 0.35f : 0f), 4.5f);
                Spot(lights, "Street Lamp", at, at + Vector3.down, 11f, new Color(1f, .68f, .37f), 152f, true);
                var glow = new GameObject("Street Lamp Glow").AddComponent<Light>();
                glow.transform.SetParent(lights);
                glow.transform.position = at + Vector3.up * 0.9f;
                glow.type = LightType.Point;
                glow.color = new Color(1f, .68f, .37f);
                glow.intensity = 2.6f;
                glow.range = 9f;

                GameObject halo = GameObject.CreatePrimitive(PrimitiveType.Quad);
                halo.name = "Halo";
                UnityEngine.Object.DestroyImmediate(halo.GetComponent<Collider>());
                halo.transform.SetParent(lights, false);
                halo.transform.position = P(lamp.x, lamp.y, 4.78f);
                halo.transform.localScale = Vector3.one * 3.2f;
                halo.GetComponent<MeshRenderer>().sharedMaterial = materials["LampHalo"];
                halo.AddComponent<Billboard>();
            }
            foreach (Vector2 shop in ShopFronts)
            {
                var spill = new GameObject("Shop Window Light").AddComponent<Light>();
                spill.transform.SetParent(lights);
                spill.transform.position = P(shop.x, shop.y, 2f);
                spill.type = LightType.Point;
                spill.color = new Color(1f, .86f, .68f);
                spill.intensity = 1.5f;
                spill.range = 6f;
            }

            var moon = new GameObject("Sky Glow").AddComponent<Light>();
            moon.transform.SetParent(lights);
            moon.transform.rotation = Quaternion.Euler(58f, 28f, 0f);
            moon.type = LightType.Directional;
            moon.color = new Color(.52f, .66f, 1f);
            moon.intensity = 0.16f;
            moon.shadows = LightShadows.Soft;

            foreach (float y in new[] { -100f, -66f, -32f }) Reflections($"Street Reflections {-y:0} m", P(0f, y, 1.6f), new Vector3(14f, 24f, 38f));
            Reflections("Riverside Reflections", P(0f, -5.5f, 1.5f), new Vector3(54f, 30f, 19f));

            // Player
            var player = new GameObject("Player") { layer = CharacterLayer, tag = "Player" };
            player.transform.SetPositionAndRotation(P(-1.2f, -103f, 0.05f), Quaternion.Euler(0f, 180f, 0f));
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
            camera.farClipPlane = 900f;
            camera.fieldOfView = 50f;
            var extra = camera.GetUniversalAdditionalCameraData();
            extra.renderPostProcessing = true;
            extra.dithering = true;
            view.AddComponent<AudioListener>();
            int solid = ~((1 << CharacterLayer) | (1 << PropLayer) | (1 << BackdropLayer) | (1 << VehicleLayer) | (1 << 4) | (1 << 2));
            view.AddComponent<ThirdPersonCamera>().Configure(controller, solid);
            view.transform.SetPositionAndRotation(P(-0.8f, -106.3f, 1.9f), Quaternion.Euler(7f, 180f, 0f));
            controller.Configure(animator, view.transform, 1 << VehicleLayer, ~((1 << CharacterLayer) | (1 << 4) | (1 << 2) | (1 << VehicleLayer)));
            WaterReflection(camera);
            PostProcessing("StreetLook", shallowFocus: false);
            ParticleSystem rain = Rain(materials["Rain"]);
            rain.gameObject.AddComponent<FollowPlayer>().Configure(player.transform);
            BuildOpenWorld(materials, locomotion, controller, camera, bigG, rain, lights, moon);

            // Sound and overlay
            AudioClip Clip(string file) => AssetDatabase.LoadAssetAtPath<AudioClip>(Root + "Audio/" + file);
            AudioSource steps = Source(player, "Footsteps", null);
            player.AddComponent<Footsteps>().Configure(animator, controller, steps, Enumerable.Range(1, 4).Select(i => Clip($"Step_{i}.wav")).ToArray());

            var hud = new GameObject("Game HUD");
            var document = hud.AddComponent<UIDocument>();
            document.panelSettings = Panel();
            document.visualTreeAsset = AssetDatabase.LoadAssetAtPath<VisualTreeAsset>(Root + "UI/Hud.uxml");
            hud.AddComponent<GameHud>().Configure(controller, Source(hud, "Rain", "Audio/Ambience_Rain.ogg"), Source(hud, "Effects", null), Clip("UI_Move.wav"), Clip("UI_Select.wav"));

            EditorSceneManager.SaveScene(scene, StreetScene);
        }

        static void Wall(Transform parent, string name, float x, float y, float width, float length)
        {
            var wall = new GameObject(name) { isStatic = true };
            wall.transform.SetParent(parent);
            wall.transform.position = P(x, y, 6f);
            wall.AddComponent<BoxCollider>().size = new Vector3(width, 13f, length);
        }

        static void Reflections(string name, Vector3 at, Vector3 size)
        {
            var probe = new GameObject(name).AddComponent<ReflectionProbe>();
            probe.transform.position = at;
            probe.mode = ReflectionProbeMode.Realtime;
            probe.refreshMode = ReflectionProbeRefreshMode.OnAwake;
            probe.timeSlicingMode = ReflectionProbeTimeSlicingMode.NoTimeSlicing;
            probe.boxProjection = true;
            probe.resolution = 256;
            probe.hdr = true;
            probe.farClipPlane = 600f;
            probe.size = size;
            probe.blendDistance = 2f;
            probe.cullingMask = ~((1 << CharacterLayer) | (1 << 4));
        }
    }
}
