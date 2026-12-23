using System;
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
    /// The rest of London, round Westminster: Soho and the West End, the City and the East End, and south to Brixton. Tools/London makes it
    /// from OpenStreetMap as small files that CityCells loads during play. What goes into the scene is only the river and the walls round the edge.
    /// </summary>
    static partial class MenuSceneBuilder
    {
        const string LondonFolder = Root + "Environment/London/";
        const string LondonMapTiles = Root + "Resources/London/Map/";

        /// <summary>Every surface the files in Resources/London use.</summary>
        static readonly string[] LondonSurfaces =
        {
            "Road", "Paving", "Grass", "Gravel", "Concrete", "PaintWhite", "PaintYellow", "MetalGrey", "Shopfront", "RoofFlat", "RoofSlate", "LeadRoof", "DomeGreen", "TrimWhite",
            "Portland", "Limestone", "AbbeyStone", "Ashlar", "BrickStock", "BrickRed", "ChimneyPot", "CastIron", "Quay", "PaleBlue", "BridgeRed", "BridgeGreen", "WhiteSteel", "Bronze", "Gold",
            "WindowDark", "DoorGreen", "DoorBlue", "Screens", "FarCity"
        };

        static void ImportLondon()
        {
            Texture(LondonFolder + "FarCity_BaseColor.png", TextureImporterType.Default, 2048, clamp: true);
            Texture(LondonFolder + "FarCity_Emission.png", TextureImporterType.Default, 2048, clamp: true);
            Texture(LondonFolder + "LondonMap.png", TextureImporterType.Default, 4096, clamp: true, mips: false);
            Texture(Root + "Textures/City/PiccadillyScreens.png", TextureImporterType.Default, 1024, clamp: true);
            AssetDatabase.StartAssetEditing();
            try
            {
                foreach (string file in Directory.GetFiles(LondonMapTiles, "*.png")) Texture(file.Replace('\\', '/'), TextureImporterType.Default, 1024, clamp: true, mips: false);
            }
            finally
            {
                AssetDatabase.StopAssetEditing();
            }
        }

        static void LondonMaterials(LitMaker lit)
        {
            Texture2D Tex(string name) => AssetDatabase.LoadAssetAtPath<Texture2D>(Root + name);

            void Glow(Material m, string map, float strength)
            {
                m.SetTexture("_EmissionMap", Tex(map));
                m.SetColor("_EmissionColor", Color.white * strength);
                m.EnableKeyword("_EMISSION");
                m.globalIlluminationFlags = MaterialGlobalIlluminationFlags.None;
            }

            // Everything seen from far off is painted from one picture.
            Glow(lit("FarCity", Color.white, 0.25f, 0f, "Environment/London/FarCity_BaseColor.png"), "Environment/London/FarCity_Emission.png", 1.6f);
            // The advertisements at Piccadilly Circus, which are never off.
            Glow(lit("Screens", Linear(.1f, .1f, .1f), 0.6f, 0f, "Textures/City/PiccadillyScreens.png"), "Textures/City/PiccadillyScreens.png", 2.2f);
        }

        /// <summary>The Thames from Vauxhall to Wapping, and the ponds in the parks.</summary>
        static void BuildRiver(Dictionary<string, Material> materials)
        {
            var parent = new GameObject("Water").transform;
            foreach (string name in new[] { "River", "Ponds" })
            {
                CellFile file = CellFile.Read(File.ReadAllBytes(LondonFolder + name + ".bytes"));
                foreach (CellFile.Shape shape in file.Shapes)
                {
                    string path = LondonFolder + name + ".asset";
                    Mesh made = shape.Build(name);
                    var mesh = AssetDatabase.LoadAssetAtPath<Mesh>(path);
                    if (mesh)
                    {
                        EditorUtility.CopySerialized(made, mesh);
                        Object.DestroyImmediate(made);
                    }
                    else AssetDatabase.CreateAsset(mesh = made, path);
                    var water = new GameObject(name) { layer = 4 };
                    water.transform.SetParent(parent);
                    water.transform.position = file.Centre;
                    water.AddComponent<MeshFilter>().sharedMesh = mesh;
                    var look = water.AddComponent<MeshRenderer>();
                    look.sharedMaterials = shape.Materials.Select(m => materials[WestminsterMaterialFor("_" + m)]).ToArray();
                    look.shadowCastingMode = ShadowCastingMode.Off;
                }
            }
        }

        /// <summary>What loads the city round the player. Westminster is put away when he is a long way from it, except for what stands along the river.</summary>
        static void BuildCells(Transform parent, Dictionary<string, Material> materials, Dictionary<string, GameObject> prefabs)
        {
            CityCells.NamedMaterial[] surfaces = LondonSurfaces.Concat(Facades).Concat(WestminsterFacades).Distinct()
                .Select(n => new CityCells.NamedMaterial { name = n, material = materials[WestminsterMaterialFor("_" + n)] }).ToArray();
            CityCells.NamedProp[] furniture = CellFile.PropNames.Where(prefabs.ContainsKey).Select(n => new CityCells.NamedProp { name = n, prefab = prefabs[n] }).ToArray();
            foreach (string missing in CellFile.PropNames.Where(n => !prefabs.ContainsKey(n))) Debug.LogWarning($"BIG G: there is no {missing} for the streets of London.");

            var away = new List<GameObject>();
            foreach (MeshRenderer part in GameObject.Find("Westminster").GetComponentsInChildren<MeshRenderer>())
                if (part.name[0] == 'W' && part.enabled) away.Add(part.gameObject);
            foreach (Transform group in GameObject.Find("Props").transform)
                foreach (Transform prop in group) away.Add(prop.gameObject);

            var cells = new GameObject("City Cells").AddComponent<CityCells>();
            cells.transform.SetParent(parent);
            cells.Configure(surfaces, furniture, away.ToArray());
        }

        /// <summary>Invisible walls all the way round the outside, which isn't a rectangle.</summary>
        static void EdgeWalls(CityData data)
        {
            var bounds = new GameObject("World Edge").transform;
            for (int i = 0; i + 3 < data.edge.Length; i += 2)
            {
                var a = new Vector3(data.edge[i], 60f, data.edge[i + 1]);
                var b = new Vector3(data.edge[i + 2], 60f, data.edge[i + 3]);
                if ((a - b).sqrMagnitude < 0.01f) continue;
                Edge(bounds, "Edge " + (i / 2 + 1), (a + b) * 0.5f, new Vector3(2f, 200f, Vector3.Distance(a, b) + 2f));
                bounds.GetChild(bounds.childCount - 1).rotation = Quaternion.LookRotation(b - a);
            }
        }
    }
}
