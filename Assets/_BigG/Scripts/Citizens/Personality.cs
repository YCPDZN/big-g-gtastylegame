using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;

namespace BigG
{
    /// <summary>
    /// What a Citizen is like: temperament, something they love, how they talk, a job and perhaps a catchphrase. It is read from the
    /// player's own words. Whatever the words leave open comes from their id, so it never changes by itself. The way it works is from
    /// the residents of NOSTRAVECTOR; the people are from round here.
    /// </summary>
    public sealed class Personality
    {
        static readonly (string name, Regex words)[] TraitWords = Read(
            "shy", @"shy|quiet|timid|introvert\w*|reserved|nervous|awkward", "bold", @"bold|confident|brave|fearless|outgoing|extrovert\w*|daring",
            "funny", @"funny|joker|jokes?|humou?r\w*|silly|goofy|playful|witty|comedian", "grumpy", @"grump\w*|grouch\w*|cranky|moody|irritable|cynical|miserable",
            "kind", @"kind|gentle|caring|sweet|warm|friendly|helpful|nice|compassionate", "sarcastic", @"sarcas\w*|snark\w*|deadpan|dry",
            "cheerful", @"cheer\w*|happy|bubbly|optimis\w*|sunny|energetic|upbeat|positive", "calm", @"calm|stoic|patient|chill|relaxed|zen|serene",
            "curious", @"curious|nerd\w*|geek\w*|smart|clever|bookish|inquisitive|nosy", "dramatic", @"dramatic|theatrical|flamboyant|extra",
            "lazy", @"lazy|sleepy|slacker|tired|laid.back", "charming", @"charming|charismatic|smooth|suave",
            "proud", @"proud|arrogant|vain|cocky|smug|pompous|posh", "loyal", @"loyal|devoted|faithful|protective");

        static readonly (string name, Regex words)[] LikeWords = Read(
            "football", @"football\w*|sports?|gym|running|runs|cycling|boxing", "food", @"food|cook\w*|chef|baking|eat\w*|curry|kebabs?|coffee|tea",
            "music", @"music|sing\w*|danc\w*|grime|gigs?|dj|party|parties|clubs?", "history", @"history|museums?|architect\w*|buildings?|books?|reading",
            "money", @"money|business|trad\w*|deals?|crypto|work\w*", "walking", @"walk\w*|explor\w*|wander\w*|parks?|travel\w*",
            "scrapping", @"fight\w*|scrap\w*|brawl\w*|trouble", "cars", @"cars?|motors?|driving|bikes?|trains?|buses", "gossip", @"gossip\w*|chat\w*|talking|people");

        static readonly (string name, Regex words)[] StyleWords = Read(
            "formal", @"formal|polite|proper|eloquent|refined", "casual", @"slang|casual|gamer|internet", "terse", @"few words|terse|blunt|curt",
            "loud", @"loud|shouts?|yells?|booming");

        static readonly Dictionary<Side, string[]> Temperaments = new Dictionary<Side, string[]>
        {
            [Side.Peace] = new[] { "kind", "cheerful", "loyal", "calm", "charming", "curious", "funny", "bold", "shy" },
            [Side.Trouble] = new[] { "grumpy", "proud", "sarcastic", "bold", "dramatic", "charming", "lazy" },
            [Side.Own] = TraitWords.Select(t => t.name).ToArray()
        };
        static readonly (string, string)[] Clashes = { ("shy", "bold"), ("cheerful", "grumpy"), ("calm", "dramatic"), ("lazy", "bold"), ("shy", "proud"), ("shy", "dramatic") };
        static readonly (string id, string name)[] Jobs =
        {
            ("office", "in an office"), ("driver", "on the buses"), ("barista", "in a coffee shop"), ("builder", "on a building site"), ("nurse", "at St Thomas\u2019"),
            ("teacher", "in a school"), ("courier", "as a courier"), ("chef", "in a kitchen"), ("civil", "for the civil service"), ("security", "in security"),
            ("student", "very little, being a student"), ("sales", "in sales")
        };
        static readonly string[] Catchphrases =
        {
            "it is what it is", "steady on", "not today", "easy does it", "well, well", "mark my words", "no regrets", "can\u2019t complain", "you couldn\u2019t make it up",
            "mustn\u2019t grumble", "one of those days", "say no more"
        };

        /// <summary>Descriptions to step through when the player is stuck for words.</summary>
        public static readonly string[] Ideas =
        {
            "", "Shy, loves history", "Bold, loves football", "Funny, loves food", "Grumpy, few words", "Kind, loves walking", "Sarcastic, loves gossip", "Cheerful, loves music",
            "Calm, polite, loves trains", "Curious, loves museums", "Dramatic and loud", "Lazy, loves food", "Charming, loves money", "Proud, loves cars", "Loyal, loves football",
            "Bold, loves a fight"
        };

        public readonly string[] Traits, Likes, Styles;
        public readonly string Catchphrase, Job, JobName;

        public Personality(Citizen who) : this(who.id, who.side, who.about) { }

        public Personality(string id, Side side, string words)
        {
            float H(string key) => Hash(id + "|" + key);
            T Pick<T>(IReadOnlyList<T> from, string key) => from[Math.Min((int)(H(key) * from.Count), from.Count - 1)];

            string text = (words ?? "").ToLowerInvariant();
            Traits = Find(TraitWords, text);
            Likes = Find(LikeWords, text);
            Styles = Find(StyleWords, text);
            Match quoted = Regex.Match(words ?? "", "[\"\u201c\u201d]([^\"\u201c\u201d]{2,60})[\"\u201c\u201d]");
            Catchphrase = quoted.Success ? quoted.Groups[1].Value.Trim() : null;
            (Job, JobName) = Pick(Jobs, "job");

            if (Catchphrase == null && Traits.Length == 0 && H("cq") < 0.4f) Catchphrase = Pick(Catchphrases, "cq2");
            if (Traits.Length == 0)
            {
                string first = Pick(Temperaments[side], "t1"), second = Pick(Temperaments[Side.Own], "t2");
                bool clash = first == second || Clashes.Any(c => c == (first, second) || c == (second, first));
                Traits = H("t2n") < 0.45f && !clash ? new[] { first, second } : new[] { first };
            }
            if (Likes.Length == 0) Likes = new[] { Pick(LikeWords, "l1").name };
            if (text.Trim().Length == 0)
            {
                float s = H("st");
                string style = s < 0.08f ? "formal" : s < 0.2f ? "casual" : s < 0.25f ? "terse" : s < 0.28f ? "loud" : null;
                if (style != null) Styles = new[] { style };
            }
        }

        public bool Is(string trait) => Array.IndexOf(Traits, trait) >= 0;
        public bool Loves(string thing) => Array.IndexOf(Likes, thing) >= 0;
        public bool Talks(string style) => Array.IndexOf(Styles, style) >= 0;

        /// <summary>How sociable they are. 1 is ordinary.</summary>
        public float Friendly => Is("shy") ? 0.45f : Is("kind") || Is("charming") || Is("loyal") || Is("cheerful") ? 1.6f : Is("grumpy") ? 0.6f : 1f;
        /// <summary>How quickly they lose their temper. 1 is ordinary.</summary>
        public float Fierce => (Is("bold") || Is("proud") || Is("grumpy") ? 1.4f : Is("calm") || Is("shy") || Is("kind") ? 0.5f : 1f) * (Loves("scrapping") ? 1.6f : 1f);

        /// <summary>One sentence for the menu.</summary>
        public string Summary
        {
            get
            {
                IEnumerable<string> manner = Traits.Concat(Styles.Select(s => s == "terse" ? "a person of few words" : s == "formal" ? "polite" : s));
                string likes = string.Join(", ", Likes.Select(l => l == "scrapping" ? "a scrap" : l));
                string text = $"{string.Join(", ", manner)}. Loves {likes}. Works {JobName}.";
                if (Catchphrase != null) text += $" Says \u201c{Catchphrase}\u201d.";
                return char.ToUpperInvariant(text[0]) + text.Substring(1);
            }
        }

        /// <summary>The same number from 0 to 1 for the same words, always (FNV-1a).</summary>
        public static float Hash(string text)
        {
            uint h = 2166136261;
            foreach (char c in text) h = unchecked((h ^ c) * 16777619);
            h ^= h >> 15;
            h = unchecked(h * 2246822519);
            h ^= h >> 13;
            return h / 4294967296f;
        }

        static (string, Regex)[] Read(params string[] pairs)
        {
            var list = new (string, Regex)[pairs.Length / 2];
            for (int i = 0; i < list.Length; i++) list[i] = (pairs[i * 2], new Regex($@"\b(?:{pairs[i * 2 + 1]})\b"));
            return list;
        }

        static string[] Find((string name, Regex words)[] list, string text) => list.Where(e => e.words.IsMatch(text)).Select(e => e.name).ToArray();
    }
}
