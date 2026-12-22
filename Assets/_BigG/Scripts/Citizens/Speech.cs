using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using UnityEngine;

namespace BigG
{
    /// <summary>
    /// What people in the street say. The lines are in Resources/CitizenLines.json, so new ones need no code. This picks one that suits
    /// the speaker, fills in the names and puts their own way of talking on top. Text only: nobody has recorded any of it.
    /// </summary>
    public sealed class Speech
    {
        [Serializable] sealed class Set { public string key; public string[] lines; }
        [Serializable] sealed class Exchange { public string kind, first, second; }
        [Serializable] sealed class Pack { public Set[] sets; public Exchange[] pairs; }

        /// <summary>What a line might need to mention. Lines that mention something missing are not picked.</summary>
        public struct About
        {
            public string other, place, guild, rivals, friend, enemy;
            public int level;
        }

        readonly Dictionary<string, string[]> sets;
        readonly ILookup<string, Exchange> pairs;
        readonly System.Random dice;

        public Speech(string json, System.Random random)
        {
            var pack = JsonUtility.FromJson<Pack>(json);
            sets = pack.sets.ToDictionary(s => s.key, s => s.lines);
            pairs = pack.pairs.ToLookup(p => p.kind);
            dice = random;
        }

        /// <summary>A line of one kind, such as greet or attack: by temperament, then by side, then whatever suits anybody.</summary>
        public string Say(string kind, Citizen who, Personality mind, About about)
        {
            string[] own = mind.Traits.Concat(mind.Styles).Where(k => sets.ContainsKey(kind + "." + k)).ToArray();
            string side = kind + "." + who.side.ToString().ToLowerInvariant();
            double r = dice.NextDouble();
            string key = own.Length > 0 && r < 0.45 ? kind + "." + own[dice.Next(own.Length)] : sets.ContainsKey(side) && r < 0.65 ? side : kind + ".base";
            return Finish(Pick(key, who, about) ?? Pick(kind + ".base", who, about), who, mind, about);
        }

        /// <summary>A line from one particular set.</summary>
        public string From(string key, Citizen who, Personality mind, About about) => Finish(Pick(key, who, about), who, mind, about);

        /// <summary>Whatever is on their mind: the weather, their job, what they love, their friends and enemies, their guild.</summary>
        public string Muse(Citizen who, Personality mind, About about, bool raining, bool night)
        {
            double r = dice.NextDouble();
            string key = r < 0.12 && raining ? "muse.rain" : r < 0.2 && night ? "muse.night" : r < 0.32 ? "job." + mind.Job : r < 0.45 ? "likes." + mind.Likes[dice.Next(mind.Likes.Length)]
                : r < 0.55 ? "friend.base" : r < 0.65 ? "enemy.base" : r < 0.78 ? (about.guild == null ? "noguild.base" : about.rivals != null ? "war.base" : "guild.base") : null;
            string line = key == null ? null : From(key, who, mind, about);
            return line ?? Say("muse", who, mind, about);
        }

        /// <summary>Two people, back and forth.</summary>
        public (string first, string second) Exchanged(string kind, Citizen a, Personality mindA, About aboutA, Citizen b, Personality mindB, About aboutB)
        {
            Exchange[] options = pairs[kind].Where(e => Fits(e.first, aboutA) && Fits(e.second, aboutB)).ToArray();
            if (options.Length == 0) return (null, null);
            Exchange e = options[dice.Next(options.Length)];
            return (Finish(e.first, a, mindA, aboutA), Finish(e.second, b, mindB, aboutB));
        }

        /// <summary>For passers-by, who have no names and no opinions.</summary>
        public string Passerby(string key, string other = null)
        {
            var about = new About { other = other };
            return Fill(Pick(key, null, about), null, null, about);
        }

        string Pick(string key, Citizen who, About about)
        {
            if (!sets.TryGetValue(key, out string[] lines)) return null;
            string[] fit = lines.Where(l => Fits(l, about)).ToArray();
            return fit.Length > 0 ? fit[dice.Next(fit.Length)] : null;
        }

        static bool Fits(string line, About about) =>
            !(line.Contains("{b}") && about.other == null) && !(line.Contains("{guild}") && about.guild == null) && !(line.Contains("{rivals}") && about.rivals == null)
            && !(line.Contains("{friend}") && about.friend == null) && !(line.Contains("{enemy}") && about.enemy == null) && !(line.Contains("{place}") && about.place == null);

        string Finish(string line, Citizen who, Personality mind, About about)
        {
            line = Fill(line, who, mind, about);
            return line == null ? null : Voice(line, mind);
        }

        static string Fill(string line, Citizen who, Personality mind, About about)
        {
            if (line == null) return null;
            line = Regex.Replace(line, @"\{(\w+)\}", m => m.Groups[1].Value switch
            {
                "me" => who?.name ?? "",
                "b" => Names.First(about.other),
                "place" => about.place,
                "guild" => about.guild,
                "rivals" => about.rivals,
                "friend" => Names.First(about.friend),
                "enemy" => Names.First(about.enemy),
                "job" => mind?.JobName ?? "",
                "level" => about.level.ToString(),
                _ => ""
            });
            return char.ToUpperInvariant(line[0]) + Regex.Replace(line.Substring(1), @"(?<=[.!?] )\p{Ll}", m => m.Value.ToUpperInvariant());
        }

        static readonly (string from, string to)[] Proper =
        {
            ("I\u2019m", "I am"), ("don\u2019t", "do not"), ("can\u2019t", "cannot"), ("it\u2019s", "it is"), ("It\u2019s", "It is"), ("won\u2019t", "will not"),
            ("you\u2019re", "you are"), ("You\u2019re", "You are"), ("mate", "my friend"), ("Oi", "I say"), ("Hiya", "Hello")
        };

        string Voice(string s, Personality mind)
        {
            if (mind.Talks("terse")) s = Regex.Split(s, @"(?<=[.!?])\s")[0];
            if (mind.Talks("formal")) foreach ((string from, string to) in Proper) s = Regex.Replace(s, $@"\b{from}\b", to);
            if (mind.Talks("casual") && s.EndsWith(".") && dice.NextDouble() < 0.35) s = s.TrimEnd('.') + new[] { ", innit.", ", no lie.", ", trust me.", ", mate." }[dice.Next(4)];
            if (mind.Talks("loud"))
            {
                if (dice.NextDouble() < 0.35) s = s.ToUpperInvariant();
                if (s.EndsWith(".")) s = s.Substring(0, s.Length - 1) + "!";
            }
            if (mind.Catchphrase != null && dice.NextDouble() < 0.12)
                s += $" {char.ToUpperInvariant(mind.Catchphrase[0])}{mind.Catchphrase.Substring(1).TrimEnd('.', '!', '?')}.";
            return s;
        }
    }
}
