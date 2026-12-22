using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.UIElements;
using Object = UnityEngine.Object;

namespace BigG.EditorTools
{
    /// <summary>
    /// Builds OfficeScene.unity, which follows the train: Josiah and Peter in Josiah's office at 70 Whitehall.
    /// The models come from Tools/Blender/office_set.py and office_cast.py; words, times and cameras from Intro/OfficeScene.json.
    /// </summary>
    static partial class MenuSceneBuilder
    {
        const string OfficeScenePath = Root + "Scenes/OfficeScene.unity";
        const string OfficeModel = Root + "Environment/Office/Office.fbx";

        static void ImportOffice()
        {
            foreach (string who in new[] { "Josiah", "Peter" })
            {
                string maps = Root + $"Characters/{who}/{who}";
                Texture(maps + "_BaseColor.png", TextureImporterType.Default, 2048);
                Texture(maps + "_Normal.png", TextureImporterType.NormalMap, 2048);
                Texture(maps + "_MetallicSmoothness.png", TextureImporterType.Default, 2048, linear: true);
                ImportActor(maps + ".fbx");
            }
            foreach (string picture in new[] { "Wood", "Floor", "Rug", "Painting" })
                Texture(Root + $"Textures/Office/Office_{picture}.jpg", TextureImporterType.Default, 1024);

            var set = (ModelImporter)AssetImporter.GetAtPath(OfficeModel);
            set.materialImportMode = ModelImporterMaterialImportMode.None;
            set.animationType = ModelImporterAnimationType.None;
            set.importTangents = ModelImporterTangents.CalculateMikk;
            set.SaveAndReimport();
            Audio(Root + "Intro/Room.ogg", AudioClipLoadType.CompressedInMemory);
        }

        static Material BothSides(Material m)
        {
            m.SetFloat("_Cull", (float)CullMode.Off);
            m.doubleSidedGI = true;
            return m;
        }

        static Material OfficeMaterial(string part)
        {
            const string t = "Textures/Office/Office_";
            switch (part)
            {
                case "Josiah": return ActorMaterial("OfficeJosiah", "Characters/Josiah/Josiah");
                case "Peter": return ActorMaterial("OfficePeter", "Characters/Peter/Peter");
                case "Note_Cover": return IntroLit("OfficeNotebook", Linear(.16f, .012f, .016f), .5f);
                case "Note_Pages": return IntroLit("OfficeNotePages", Linear(.80f, .78f, .70f), .15f);
                case "In_Floor": return IntroLit("OfficeFloor", Color.white, .6f, 0f, t + "Floor.jpg");
                case "In_Rug": return IntroLit("OfficeRug", Color.white, .05f, 0f, t + "Rug.jpg");
                case "In_RugEdge": return IntroLit("OfficeRugEdge", Linear(.03f, .035f, .06f), .05f);
                case "In_Wood": return IntroLit("OfficeWood", Color.white, .65f, 0f, t + "Wood.jpg");
                case "In_Wall": return IntroLit("OfficeWall", Linear(.33f, .38f, .32f), .35f);
                case "In_Trim": return IntroLit("OfficeTrim", Linear(.62f, .60f, .53f), .5f);
                case "In_Ceiling": return IntroLit("OfficeCeiling", Linear(.66f, .65f, .60f), .2f);
                case "In_Curtain": return BothSides(IntroLit("OfficeCurtain", Linear(.035f, .075f, .055f), .15f));
                case "In_Brass": return IntroLit("OfficeBrass", Linear(.55f, .38f, .14f), .7f, .9f);
                case "In_Gilt": return IntroLit("OfficeGilt", Linear(.42f, .28f, .09f), .5f, .7f);
                case "In_Shade": return BothSides(IntroLit("OfficeShade", new Color(1f, .82f, .58f), .1f, 0f, null, 1.7f));
                case "In_Leather": return IntroLit("OfficeLeather", Linear(.035f, .055f, .035f), .55f);
                case "In_RedBox": return IntroLit("OfficeRedBox", Linear(.36f, .012f, .016f), .55f);
                case "In_Paper": return BothSides(IntroLit("OfficePaper", Linear(.80f, .80f, .77f), .1f));
                case "In_Dark": return IntroLit("OfficeDark", Linear(.014f, .014f, .016f), .6f);
                case "In_Cup": return IntroLit("OfficeCup", Linear(.75f, .75f, .72f), .75f);
                case "In_Painting": return IntroLit("OfficePainting", Color.white, .45f, 0f, t + "Painting.jpg");
                case "In_BookRed": return IntroLit("OfficeBookRed", Linear(.16f, .02f, .02f), .4f);
                case "In_BookBlue": return IntroLit("OfficeBookBlue", Linear(.02f, .035f, .09f), .4f);
                case "In_BookGreen": return IntroLit("OfficeBookGreen", Linear(.02f, .06f, .03f), .4f);
                case "In_BookTan": return IntroLit("OfficeBookTan", Linear(.22f, .12f, .05f), .4f);
                case "In_BookBlack": return IntroLit("OfficeBookBlack", Linear(.018f, .018f, .02f), .4f);
                case "In_CardRed": return BothSides(IntroLit("OfficeCardRed", Linear(.50f, .03f, .03f), .3f));
                case "In_CardGreen": return BothSides(IntroLit("OfficeCardGreen", Linear(.03f, .22f, .07f), .3f));
                case "In_CardBlue": return BothSides(IntroLit("OfficeCardBlue", Linear(.10f, .22f, .42f), .3f));
                default: return IntroMaterial(part);          // glass, mouths and what is outside are the same as the train's
            }
        }

        /// <summary>Stands someone in the room. `at` and `turn` are as modelled; `size` brings them from the rig's 1.83 m to their own height.</summary>
        static StoryScene.Performer Stand(string name, float x, float y, float turn, float size)
        {
            StoryScene.Performer who = PlaceActor(name, Root + $"Characters/{name}/{name}.fbx", "Talk", OfficeMaterial);
            var spot = new GameObject(name + "'s Spot").transform;
            who.body.transform.SetParent(spot, false);
            spot.SetPositionAndRotation(P(x, y, 0f), Quaternion.Euler(0f, -turn, 0f));
            spot.localScale = Vector3.one * size;
            return who;
        }

        static void BuildOfficeScene()
        {
            foreach (string folder in new[] { "Scenes", "Settings", "Materials" }) Directory.CreateDirectory(Root + folder);
            BuildPanel();
            ImportOffice();
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);

            Material sky = NewMaterial("OfficeSky", "Skybox/Procedural");
            sky.SetFloat("_SunDisk", 0f);
            sky.SetFloat("_AtmosphereThickness", 0.8f);
            sky.SetColor("_SkyTint", new Color(.52f, .54f, .57f));
            sky.SetColor("_GroundColor", new Color(.42f, .43f, .45f));
            sky.SetFloat("_Exposure", 1.25f);
            RenderSettings.skybox = sky;
            RenderSettings.ambientMode = AmbientMode.Trilight;
            RenderSettings.ambientSkyColor = Linear(.17f, .18f, .19f);
            RenderSettings.ambientEquatorColor = Linear(.15f, .15f, .145f);
            RenderSettings.ambientGroundColor = Linear(.10f, .08f, .065f);
            RenderSettings.fog = false;

            var room = (GameObject)Object.Instantiate(AssetDatabase.LoadAssetAtPath<GameObject>(OfficeModel));
            room.name = "Josiah's Office";
            foreach (MeshRenderer part in room.GetComponentsInChildren<MeshRenderer>())
            {
                part.sharedMaterial = OfficeMaterial(part.name);
                part.shadowCastingMode = part.name.StartsWith("Out_") || part.name is "In_Glass" or "In_Shade" ? ShadowCastingMode.Off : ShadowCastingMode.TwoSided;
            }

            StoryScene.Performer josiah = Stand("Josiah", -.60f, .90f, 68f, 1.80f / 1.83f);
            StoryScene.Performer peter = Stand("Peter", .75f, .60f, -93f, 1.77f / 1.83f);

            // Light: a pale winter morning through two tall windows, and the lamps on the desk and the sideboard.
            var sun = new GameObject("Winter Sun").AddComponent<Light>();
            sun.type = LightType.Directional;
            sun.color = new Color(1f, .94f, .86f);
            sun.intensity = 1.7f;
            sun.shadows = LightShadows.Soft;
            sun.shadowStrength = 0.95f;
            sun.transform.rotation = Quaternion.LookRotation(P(.42f, -1f, -.62f));
            RenderSettings.sun = sun;
            var lights = new GameObject("Office Lights").transform;
            foreach (float x in new[] { -1.15f, 1.15f })
                Spot(lights, "Window Light", P(x, 3.1f, 2.5f), P(x * .3f, -.8f, 1.1f), 9f, new Color(.80f, .88f, 1f), 80f, true);   // outside, so the frames cast shadows
            Spot(lights, "Fill", P(.3f, -2.3f, 2.6f), P(.1f, .7f, 1.4f), 4.5f, new Color(1f, .90f, .78f), 80f, false);
            foreach (Vector3 at in new[] { P(-2.14f, .90f, 1.24f), P(2.75f, -1.50f, 1.32f) })
            {
                var lamp = new GameObject("Table Lamp").AddComponent<Light>();
                lamp.transform.SetParent(lights);
                lamp.transform.position = at;
                lamp.type = LightType.Point;
                lamp.color = new Color(1f, .70f, .40f);
                lamp.intensity = 1.1f;
                lamp.range = 4f;
            }

            var probe = new GameObject("Office Reflections").AddComponent<ReflectionProbe>();
            probe.transform.position = P(0f, -.3f, 1.6f);
            probe.mode = ReflectionProbeMode.Realtime;
            probe.refreshMode = ReflectionProbeRefreshMode.OnAwake;
            probe.timeSlicingMode = ReflectionProbeTimeSlicingMode.NoTimeSlicing;
            probe.resolution = 256;
            probe.hdr = true;
            probe.boxProjection = true;
            probe.size = new Vector3(7f, 4f, 6f);
            probe.farClipPlane = 100f;

            Volume volume = PostProcessing("OfficeLook");
            if (volume.sharedProfile.TryGet(out DepthOfField focus)) focus.aperture.Override(3.2f);
            if (volume.sharedProfile.TryGet(out ColorAdjustments colour)) colour.saturation.Override(-8f);
            EditorUtility.SetDirty(volume.sharedProfile);

            var office = new GameObject("Office Scene");
            var document = office.AddComponent<UIDocument>();
            document.panelSettings = Panel();
            document.visualTreeAsset = AssetDatabase.LoadAssetAtPath<VisualTreeAsset>(Root + "UI/OfficeScene.uxml");
            josiah.voice = Source(office, "Josiah's Voice", null);
            peter.voice = Source(office, "Peter's Voice", null);
            var player = office.AddComponent<OfficeScene>();
            player.Configure(AssetDatabase.LoadAssetAtPath<TextAsset>(Root + "Intro/OfficeScene.json"), Voices("OfficeVoice"), 16, new[] { josiah, peter },
                Source(office, "Room", "Intro/Room.ogg"), Source(office, "Score", "Intro/Score.ogg"), Source(office, "Effects", null), StoryCamera("Office Camera"), volume, "Westminster");
            player.ConfigureOffice(AssetDatabase.LoadAssetAtPath<AudioClip>(Root + "Intro/Door.ogg"));

            EditorSceneManager.SaveScene(scene, OfficeScenePath);
        }
    }
}
