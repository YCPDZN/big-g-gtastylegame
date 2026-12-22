using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Animations;
using UnityEngine;
using Object = UnityEngine.Object;

namespace BigG.EditorTools
{
    /// <summary>
    /// Makes the Citizens' bodies: a prefab for each model in Characters/Citizens, the animator they share, and the library the game
    /// picks from (Resources/CitizenLibrary.asset). The models come from Tools/Blender/citizens.py and citizen_attire.py.
    ///
    /// A new body, such as the first of the women, is another line in CitizenBodies and a new number in CitizensVersion.
    /// </summary>
    static partial class MenuSceneBuilder
    {
        const string CitizenFolder = Root + "Characters/Citizens/";
        const string CitizenLibraryPath = Root + "Resources/CitizenLibrary.asset";
        const string CitizensVersionFile = Generated + "Citizens.version";
        const string CitizensVersion = "citizens 1";

        sealed class CitizenSpec
        {
            public string key, label, story;   // story: where the original's normal and metallic maps are
            public bool female;
            public string[] garments;          // jacket, trousers, shirt, tie; empty if there isn't one
            public Color[] own;
        }

        static readonly CitizenSpec[] CitizenBodies =
        {
            new CitizenSpec
            {
                key = "Gareth", label = "Gareth", female = false, story = "Characters/Gareth/Suit", garments = new[] { "Jacket", "Trousers", "Shirt", "Tie" },
                own = new[] { Linear(.0168f, .0194f, .0296f), Linear(.0185f, .0194f, .0262f), Linear(.6240f, .6308f, .7529f), Linear(.0091f, .0110f, .0273f) }
            },
            new CitizenSpec
            {
                key = "Peter", label = "Peter", female = false, story = "Characters/Peter/Peter", garments = new[] { "Shirt", "Trousers", "", "" },
                own = new[] { Linear(.0091f, .0168f, .0437f), Linear(.0065f, .0086f, .0137f), Color.grey, Color.grey }
            },
            new CitizenSpec
            {
                key = "Josiah", label = "Josiah", female = false, story = "Characters/Josiah/Josiah", garments = new[] { "Jacket", "Trousers", "Shirt", "Tie" },
                own = new[] { Linear(.0097f, .0086f, .0222f), Linear(.0070f, .0060f, .0137f), Linear(.7454f, .7682f, .7913f), Linear(.0070f, .0482f, .0612f) }
            }
        };

        static readonly string[] CitizenLoops = { "Idle", "Walk", "Run", "Sprint", "Talk", "Phone", "Dance", "Guard", "Cower" };
        static readonly string[] CitizenOnce = { "Wave", "Shake", "Cheer", "Jab", "Cross", "Hook", "Hit", "GetUp" };

        static bool CitizensAreCurrent =>
            File.Exists(CitizenLibraryPath) && File.Exists(CitizensVersionFile) && File.ReadAllText(CitizensVersionFile).Trim() == CitizensVersion;

        [MenuItem("BIG G/Rebuild Citizens", priority = 22)]
        static void BuildCitizens()
        {
            foreach (string folder in new[] { "Settings", "Materials", "Resources" }) Directory.CreateDirectory(Root + folder);
            foreach (CitizenSpec spec in CitizenBodies)
            {
                Texture(CitizenFolder + spec.key + "_Citizen_BaseColor.png", TextureImporterType.Default, 1024);
                Texture(CitizenFolder + spec.key + "_Citizen_Attire.png", TextureImporterType.Default, 1024, linear: true);
                Texture(Root + spec.story + "_Normal.png", TextureImporterType.NormalMap, 2048);
                Texture(Root + spec.story + "_MetallicSmoothness.png", TextureImporterType.Default, 2048, linear: true);
                ImportCitizen(CitizenFolder + spec.key + "Citizen.fbx");
            }
            // The bodies share a skeleton, so one set of clips would do for all; but each has its own proportions, so each gets its own.
            var bodies = new List<CitizenLibrary.Body>();
            foreach (CitizenSpec spec in CitizenBodies)
            {
                Material material = ActorMaterial("Citizen" + spec.key, spec.story);
                var painted = AssetDatabase.LoadAssetAtPath<Texture2D>(CitizenFolder + spec.key + "_Citizen_BaseColor.png");
                material.SetTexture("_BaseMap", painted);
                bodies.Add(new CitizenLibrary.Body
                {
                    key = spec.key, label = spec.label, female = spec.female, garments = spec.garments, own = spec.own, material = material, baseColour = painted,
                    attire = AssetDatabase.LoadAssetAtPath<Texture2D>(CitizenFolder + spec.key + "_Citizen_Attire.png"),
                    prefab = BuildCitizen(spec, material)
                });
            }
            CitizenLibrary library = LoadOrCreate(CitizenLibraryPath, () => ScriptableObject.CreateInstance<CitizenLibrary>());
            library.Configure(bodies.ToArray());
            EditorUtility.SetDirty(library);
            AssetDatabase.SaveAssets();
            File.WriteAllText(CitizensVersionFile, CitizensVersion + "\n");
            AssetDatabase.ImportAsset(CitizensVersionFile);
            Debug.Log($"BIG G: {bodies.Count} Citizen bodies are ready.");
        }

        static void ImportCitizen(string path)
        {
            var model = (ModelImporter)AssetImporter.GetAtPath(path);
            model.materialImportMode = ModelImporterMaterialImportMode.None;
            model.animationType = ModelImporterAnimationType.Generic;
            model.importTangents = ModelImporterTangents.CalculateMikk;
            model.importBlendShapes = false;
            ModelImporterClipAnimation[] clips = model.defaultClipAnimations;
            foreach (ModelImporterClipAnimation clip in clips)
            {
                clip.name = clip.takeName.Substring(clip.takeName.LastIndexOf('|') + 1);
                clip.loopTime = CitizenLoops.Contains(clip.name);
            }
            model.clipAnimations = clips;
            model.SaveAndReimport();
        }

        static GameObject BuildCitizen(CitizenSpec spec, Material material)
        {
            string path = CitizenFolder + spec.key + "Citizen.fbx";
            var body = (GameObject)PrefabUtility.InstantiatePrefab(AssetDatabase.LoadAssetAtPath<GameObject>(path));
            body.name = spec.key + "Citizen";
            foreach (Transform t in body.GetComponentsInChildren<Transform>()) t.gameObject.layer = CharacterLayer;
            SkinnedMeshRenderer[] skins = body.GetComponentsInChildren<SkinnedMeshRenderer>();
            foreach (SkinnedMeshRenderer skin in skins)
            {
                skin.sharedMaterial = material;
                skin.quality = SkinQuality.Bone4;
                skin.updateWhenOffscreen = false;
                Bounds reach = skin.localBounds;   // room for lying down and throwing punches
                reach.extents *= 1.8f;
                skin.localBounds = reach;
            }
            var animator = body.GetComponent<Animator>();
            if (!animator) animator = body.AddComponent<Animator>();
            animator.runtimeAnimatorController = BuildCitizenAnimator(path);
            animator.applyRootMotion = false;
            animator.cullingMode = AnimatorCullingMode.CullUpdateTransforms;

            var detail = body.GetComponent<LODGroup>();
            if (!detail) detail = body.AddComponent<LODGroup>();
            Renderer[] Level(string end) => skins.Where(s => s.name.EndsWith(end)).ToArray<Renderer>();
            detail.SetLODs(new[] { new LOD(0.18f, Level("_LOD0")), new LOD(0.008f, Level("_LOD1")) });
            detail.RecalculateBounds();

            body.AddComponent<CitizenBody>().Configure(animator, skins);
            GameObject prefab = PrefabUtility.SaveAsPrefabAsset(body, CitizenFolder + spec.key + "Citizen.prefab");
            Object.DestroyImmediate(body);
            return prefab;
        }

        /// <summary>
        /// Standing and walking are one blend on Speed. Everything else is a state the code asks for by name; the ones that play once
        /// go back to walking, or to their guard if there is a fight on.
        /// </summary>
        static RuntimeAnimatorController BuildCitizenAnimator(string model)
        {
            Dictionary<string, AnimationClip> clips = AssetDatabase.LoadAllAssetsAtPath(model).OfType<AnimationClip>().Where(c => !c.name.StartsWith("__preview")).ToDictionary(c => c.name);
            string path = Path.ChangeExtension(model, ".controller");
            AssetDatabase.DeleteAsset(path);
            AnimatorController controller = AnimatorController.CreateAnimatorControllerAtPath(path);
            controller.AddParameter("Speed", AnimatorControllerParameterType.Float);
            controller.AddParameter("Fighting", AnimatorControllerParameterType.Bool);
            AnimatorState move = controller.CreateBlendTreeInController("Move", out BlendTree gait);
            gait.blendParameter = "Speed";
            gait.useAutomaticThresholds = false;
            gait.AddChild(clips["Idle"], 0f);
            gait.AddChild(clips["Walk"], 1.5f);
            gait.AddChild(clips["Run"], 4.8f);
            gait.AddChild(clips["Sprint"], 7f);

            AnimatorStateMachine states = controller.layers[0].stateMachine;
            states.defaultState = move;
            AnimatorState State(string clip)
            {
                AnimatorState state = states.AddState(clip);
                state.motion = clips[clip];
                return state;
            }
            AnimatorStateTransition Go(AnimatorState from, AnimatorState to, float seconds, float exit = -1f)
            {
                AnimatorStateTransition way = from.AddTransition(to);
                way.hasExitTime = exit >= 0f;
                if (exit >= 0f) way.exitTime = exit;
                way.hasFixedDuration = true;
                way.duration = seconds;
                return way;
            }

            AnimatorState guard = State("Guard");
            AnimatorStateTransition up = Go(move, guard, 0.15f);
            up.AddCondition(AnimatorConditionMode.If, 0f, "Fighting");
            up.AddCondition(AnimatorConditionMode.Less, 0.3f, "Speed");
            Go(guard, move, 0.2f).AddCondition(AnimatorConditionMode.IfNot, 0f, "Fighting");
            Go(guard, move, 0.12f).AddCondition(AnimatorConditionMode.Greater, 0.5f, "Speed");
            foreach (string loop in new[] { "Talk", "Phone", "Dance", "Cower" }) State(loop);
            State("Knockdown");   // stays down until told to get up
            foreach (string once in CitizenOnce)
            {
                AnimatorState state = State(once);
                Go(state, guard, 0.12f, 0.85f).AddCondition(AnimatorConditionMode.If, 0f, "Fighting");
                Go(state, move, 0.2f, 0.85f).AddCondition(AnimatorConditionMode.IfNot, 0f, "Fighting");
            }
            EditorUtility.SetDirty(controller);
            return controller;
        }
    }
}
