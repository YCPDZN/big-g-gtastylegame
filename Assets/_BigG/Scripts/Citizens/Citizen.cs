using System;

namespace BigG
{
    /// <summary>What someone is like when there is trouble about.</summary>
    public enum Side { Peace, Own, Trouble }

    /// <summary>The pieces of clothing that can be recoloured, in the order of the attire textures' R, G, B and A.</summary>
    public enum Garment { Jacket, Trousers, Shirt, Tie }

    /// <summary>
    /// Someone who lives in the city, as made on the CITIZENS page: a name, one of the bodies in the library, the colours they wear
    /// and what they are like. Who they are friends with and how they are getting on belongs to a save, so that is in Society.
    /// </summary>
    [Serializable]
    public sealed class Citizen
    {
        public const int NameLength = 24, AboutLength = 160;

        public string id;
        public string name;
        public string body;
        /// <summary>One index into CitizenLibrary.Palette for each Garment. 0 is the colour the body came in.</summary>
        public int[] colours = new int[4];
        public Side side = Side.Own;
        /// <summary>The player's own words. Personality reads them.</summary>
        public string about = "";

        public static string NewId() => Guid.NewGuid().ToString("N").Substring(0, 12);

        public Citizen Copy() => new Citizen { id = id, name = name, body = body, colours = (int[])colours.Clone(), side = side, about = about };

        /// <summary>Text from outside (the player, or a file somebody edited), made safe to show: no markup, one line, not too long.</summary>
        public static string Clean(string text, int length)
        {
            text = (text ?? "").Replace("<", "").Replace(">", "").Replace('\n', ' ').Replace('\r', ' ').Trim();
            return text.Length > length ? text.Substring(0, length).Trim() : text;
        }

        public static string SideName(Side side) => side switch
        {
            Side.Peace => "Keeps the peace",
            Side.Trouble => "Looks for trouble",
            _ => "Goes their own way"
        };
    }

    /// <summary>Names to give people. A body in the library says which list suits it.</summary>
    public static class Names
    {
        static readonly string[] Men =
        {
            "Aaron", "Abdi", "Adeel", "Alfie", "Amir", "Archie", "Ben", "Callum", "Charlie", "Curtis", "Daniel", "Darius", "Dev", "Dominic", "Eddie", "Elliot",
            "Emeka", "Felix", "Frank", "George", "Hamza", "Harry", "Hugo", "Ibrahim", "Isaac", "Jamal", "Jay", "Joe", "Kai", "Karim", "Kieran", "Kofi", "Kwame",
            "Lee", "Leon", "Louis", "Luca", "Marcus", "Mateusz", "Max", "Mo", "Nathan", "Nikhil", "Ollie", "Omar", "Oscar", "Pavel", "Ravi", "Reece", "Ronnie",
            "Sam", "Sanjay", "Stefan", "Teddy", "Theo", "Tobi", "Tom", "Tunde", "Vikram", "Will", "Yusuf", "Zane"
        };
        static readonly string[] Women =
        {
            "Aaliyah", "Abi", "Aisha", "Alice", "Amara", "Amy", "Anika", "Beth", "Bronte", "Carla", "Chloe", "Daisy", "Devika", "Ella", "Elif", "Esme", "Farah",
            "Freya", "Gemma", "Grace", "Hannah", "Imani", "Iris", "Jade", "Jess", "Kasia", "Keisha", "Leila", "Lola", "Maya", "Megan", "Mina", "Nadia", "Nia",
            "Olivia", "Paige", "Poppy", "Priya", "Rosa", "Ruby", "Sade", "Saffron", "Shanice", "Sofia", "Tanya", "Tess", "Yasmin", "Zara"
        };
        static readonly string[] Last =
        {
            "Abbott", "Adeyemi", "Ahmed", "Akhtar", "Baker", "Banerjee", "Bennett", "Boateng", "Brown", "Campbell", "Carter", "Chen", "Clarke", "Cole", "Cooper",
            "Costa", "Davies", "Doyle", "Edwards", "Ellis", "Evans", "Fisher", "Fox", "Francis", "Gill", "Grant", "Hall", "Harris", "Hassan", "Hughes", "Hussain",
            "Iqbal", "Jackson", "James", "Kaur", "Kelly", "Khan", "King", "Kowalski", "Lam", "Lewis", "Marsh", "Mensah", "Mistry", "Morgan", "Murphy", "Ncube",
            "Nguyen", "Novak", "Nwosu", "Okafor", "Osei", "Owen", "Parker", "Patel", "Pearce", "Quinn", "Reid", "Rossi", "Shah", "Silva", "Singh", "Smith",
            "Stone", "Taylor", "Turner", "Walker", "Ward", "West", "Wong", "Wright", "Yilmaz", "Young"
        };

        public static string Random(System.Random dice, bool female)
        {
            string[] first = female ? Women : Men;
            return first[dice.Next(first.Length)] + " " + Last[dice.Next(Last.Length)];
        }

        public static string First(string name)
        {
            int space = name.IndexOf(' ');
            return space > 0 ? name.Substring(0, space) : name;
        }
    }
}
