using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

namespace BigG
{
    /// <summary>
    /// The bodies a Citizen can have and the colours they can wear. CitizenBuilder.cs makes the asset (Resources/CitizenLibrary.asset)
    /// from the models in Characters/Citizens. Everything that offers or picks a body goes through this list, so when the women's
    /// models arrive they are another line in the builder and nothing else has to change.
    /// </summary>
    public sealed class CitizenLibrary : ScriptableObject
    {
        [Serializable]
        public sealed class Body
        {
            [Tooltip("Kept in the player's files, so don't change it once people have been made with it.")]
            public string key;
            public string label;
            [Tooltip("Which list of first names suits it.")]
            public bool female;
            public GameObject prefab;
            public Material material;
            public Texture2D baseColour, attire;
            [Tooltip("What to call each piece of clothing: jacket, trousers, shirt, tie. Leave one empty if they don't wear it.")]
            public string[] garments = new string[4];
            [Tooltip("The colours it came in.")]
            public Color[] own = new Color[4];

            public bool Wears(Garment piece) => !string.IsNullOrEmpty(garments[(int)piece]);
        }

        [Serializable]
        public struct Swatch
        {
            public string name;
            public Color colour;
            public Swatch(string name, float r, float g, float b) { this.name = name; colour = new Color(r / 255f, g / 255f, b / 255f); }
        }

        /// <summary>Add colours at the end only: Citizens keep the number. The first stands for the colour the clothes came in.</summary>
        public static readonly Swatch[] Palette =
        {
            new Swatch("Original", 128, 128, 128), new Swatch("Black", 26, 26, 28), new Swatch("Charcoal", 58, 60, 64), new Swatch("Grey", 118, 120, 124),
            new Swatch("Silver", 176, 178, 182), new Swatch("White", 236, 236, 232), new Swatch("Cream", 226, 214, 184), new Swatch("Stone", 176, 160, 132),
            new Swatch("Camel", 168, 122, 72), new Swatch("Brown", 92, 60, 40), new Swatch("Navy", 30, 40, 76), new Swatch("Royal blue", 36, 74, 168),
            new Swatch("Sky blue", 126, 172, 214), new Swatch("Teal", 22, 110, 112), new Swatch("Forest green", 32, 78, 48), new Swatch("Olive", 100, 102, 54),
            new Swatch("Emerald", 20, 134, 84), new Swatch("Mustard", 206, 158, 40), new Swatch("Plate yellow", 250, 196, 0), new Swatch("Orange", 222, 108, 30),
            new Swatch("Rust", 150, 66, 34), new Swatch("Bus red", 190, 28, 30), new Swatch("Burgundy", 100, 22, 38), new Swatch("Pink", 226, 142, 166),
            new Swatch("Hot pink", 214, 44, 120), new Swatch("Lilac", 174, 152, 206), new Swatch("Purple", 88, 48, 124)
        };

        // What people actually wear on a weekday, for making them up at random. Numbers are places in the palette.
        static readonly int[][] Likely =
        {
            new[] { 0, 0, 1, 2, 2, 3, 7, 8, 9, 10, 10, 11, 14, 15, 20, 22, 21, 13 },
            new[] { 0, 0, 1, 2, 2, 3, 7, 7, 8, 9, 10, 10, 15 },
            new[] { 0, 0, 5, 5, 5, 6, 12, 12, 23, 25, 4, 1 },
            new[] { 0, 1, 10, 11, 13, 14, 17, 18, 21, 22, 24, 26, 19 }
        };

        [SerializeField] Body[] bodies = Array.Empty<Body>();

        static CitizenLibrary loaded;

        public IReadOnlyList<Body> Bodies => bodies;
        public void Configure(Body[] list) => bodies = list;

        /// <summary>The library, or null if the builder hasn't run yet or there is nobody in it.</summary>
        public static CitizenLibrary Load()
        {
            if (!loaded) loaded = Resources.Load<CitizenLibrary>("CitizenLibrary");
            return loaded && loaded.bodies.Any(b => b.prefab) ? loaded : null;
        }

        /// <summary>The body with this key. Somebody whose body has gone from the library gets the first one.</summary>
        public Body Find(string key) => Array.Find(bodies, b => b.key == key) ?? bodies[0];

        public Color Colour(Body body, Garment piece, int index) =>
            index > 0 && index < Palette.Length ? Palette[index].colour : body.own[(int)piece];

        public Citizen Random(System.Random dice)
        {
            Body body = bodies[dice.Next(bodies.Length)];
            double r = dice.NextDouble();
            var person = new Citizen
            {
                id = Citizen.NewId(), name = Names.Random(dice, body.female), body = body.key,
                side = r < 0.4 ? Side.Peace : r < 0.74 ? Side.Own : Side.Trouble,
                colours = RandomColours(dice)
            };
            return person;
        }

        public static int[] RandomColours(System.Random dice) => Likely.Select(list => list[dice.Next(list.Length)]).ToArray();
    }
}
