using System;
using System.Collections.Generic;
using System.Linq;

namespace BigG
{
    /// <summary>
    /// How the Citizens get on with each other: friendships and feuds, guilds and the wars between them, who has been in how many
    /// fights and what level that makes them. Plain data and rules, with nothing from Unity in it; CitizenCrowd acts it out in the
    /// street, and the whole thing goes into the save.
    ///
    /// The player is not in here, except for how fond of him each of them is, and that never goes below nothing. No rule turns
    /// anybody against him.
    /// </summary>
    [Serializable]
    public sealed class Society
    {
        public const int FriendsAt = 40, EnemiesAt = -40, MostMembers = 12;
        const float GuildEvery = 12f, MeetEvery = 7f, WarMinutes = 12f;
        const int LogLength = 40;

        [Serializable] public sealed class Record { public string id, guild = ""; public int xp, wins, losses, fond; public bool met; }
        [Serializable] public sealed class Bond { public string a, b; public int score; }
        [Serializable] public sealed class Guild { public string id, name, tag, leader; public Side side; public int hue, warsWon; public List<string> members = new List<string>(); }
        [Serializable] public sealed class War { public string a, b; public float minutesLeft; public int pointsA, pointsB; }
        [Serializable] public sealed class Line { public float minute; public string text; }

        public enum Kind { Friends, Enemies, MadeUp, Joined, Left, Founded, Disbanded, War, Peace, Beaten, Mugged, Level }

        /// <summary>Something worth telling people about. b is empty when only one person is involved.</summary>
        public readonly struct Happening
        {
            public readonly Kind Kind;
            public readonly string Text, A, B;
            public Happening(Kind kind, string text, string a, string b) { Kind = kind; Text = text; A = a; B = b; }
        }

        public float minutes;
        public List<Record> people = new List<Record>();
        public List<Bond> bonds = new List<Bond>();
        public List<Guild> guilds = new List<Guild>();
        public List<War> wars = new List<War>();
        public List<Line> log = new List<Line>();

        [field: NonSerialized] public event Action<Happening> Happened;

        [NonSerialized] Random dice = new Random();
        [NonSerialized] Dictionary<string, Citizen> citizens = new Dictionary<string, Citizen>();
        [NonSerialized] Dictionary<string, Record> records = new Dictionary<string, Record>();
        [NonSerialized] Dictionary<(string, string), Bond> between = new Dictionary<(string, string), Bond>();
        [NonSerialized] float guildTimer, meetTimer;

        // ------------------------------------------------------------ who there is

        /// <summary>Matches what was saved to who lives here now: people deleted since are forgotten, new ones start with a clean slate.</summary>
        public void Settle(IEnumerable<Citizen> roster, Random random = null)
        {
            dice = random ?? new Random();
            citizens = roster.Where(c => !string.IsNullOrEmpty(c.id)).GroupBy(c => c.id).ToDictionary(g => g.Key, g => g.First());
            people.RemoveAll(p => p == null || p.id == null || !citizens.ContainsKey(p.id));
            records = new Dictionary<string, Record>();
            foreach (Record p in people) records[p.id] = p;
            people = records.Values.ToList();
            foreach (Citizen c in citizens.Values)
                if (!records.ContainsKey(c.id))
                {
                    // Somebody who has just moved in has still lived a bit.
                    var record = new Record { id = c.id, xp = (int)(Personality.Hash(c.id + "|xp") * 900f) };
                    people.Add(record);
                    records[c.id] = record;
                }

            between = new Dictionary<(string, string), Bond>();
            bonds.RemoveAll(b => b == null || b.a == null || b.b == null || b.a == b.b || !records.ContainsKey(b.a) || !records.ContainsKey(b.b));
            foreach (Bond b in bonds) between[Pair(b.a, b.b)] = b;
            bonds = between.Values.ToList();

            foreach (Guild g in guilds) g.members = g.members.Where(records.ContainsKey).Distinct().ToList();
            guilds.RemoveAll(g => g.members.Count == 0);
            foreach (Guild g in guilds) if (!g.members.Contains(g.leader)) g.leader = g.members[0];
            foreach (Record p in people) p.guild = "";
            foreach (Guild g in guilds)
                foreach (string id in g.members.ToArray())
                    if (records[id].guild == "") records[id].guild = g.id;
                    else g.members.Remove(id);
            guilds.RemoveAll(g => g.members.Count == 0);
            wars.RemoveAll(w => FindGuild(w.a) == null || FindGuild(w.b) == null || w.a == w.b);
        }

        public Record Of(string id) => records.TryGetValue(id, out Record r) ? r : null;
        public string NameOf(string id) => citizens.TryGetValue(id, out Citizen c) ? c.name : "Somebody";
        public Guild GuildOf(string id) => records.TryGetValue(id, out Record r) && r.guild != "" ? FindGuild(r.guild) : null;
        Guild FindGuild(string id) => guilds.Find(g => g.id == id);
        Side SideOf(string id) => citizens.TryGetValue(id, out Citizen c) ? c.side : Side.Own;
        float Fierce(string id) => citizens.TryGetValue(id, out Citizen c) ? Mind(c).Fierce : 1f;

        [NonSerialized] Dictionary<string, Personality> minds = new Dictionary<string, Personality>();
        Personality Mind(Citizen c)
        {
            if (!minds.TryGetValue(c.id, out Personality mind)) minds[c.id] = mind = new Personality(c);
            return mind;
        }

        // ------------------------------------------------------------ level

        public static int LevelFor(int xp) => Math.Min(60, 1 + (int)Math.Sqrt(xp / 40f));
        public int Level(string id) => records.TryGetValue(id, out Record r) ? LevelFor(r.xp) : 1;

        public void Learn(string id, int xp)
        {
            if (!records.TryGetValue(id, out Record r)) return;
            int before = LevelFor(r.xp);
            r.xp += xp;
            if (LevelFor(r.xp) > before) Tell(Kind.Level, $"{NameOf(id)} reached level {LevelFor(r.xp)}", id, "", quiet: true);
        }

        // ------------------------------------------------------------ friends and enemies

        static (string, string) Pair(string a, string b) => string.CompareOrdinal(a, b) < 0 ? (a, b) : (b, a);

        public int Between(string a, string b) => between.TryGetValue(Pair(a, b), out Bond bond) ? bond.score : 0;
        public bool Friends(string a, string b) => Between(a, b) >= FriendsAt;
        public bool Enemies(string a, string b) => Between(a, b) <= EnemiesAt;
        public IEnumerable<string> FriendsOf(string id) => bonds.Where(b => b.score >= FriendsAt && (b.a == id || b.b == id)).Select(b => b.a == id ? b.b : b.a);
        public IEnumerable<string> EnemiesOf(string id) => bonds.Where(b => b.score <= EnemiesAt && (b.a == id || b.b == id)).Select(b => b.a == id ? b.b : b.a);

        public void Change(string a, string b, int by)
        {
            if (a == b || !records.ContainsKey(a) || !records.ContainsKey(b)) return;
            (string, string) pair = Pair(a, b);
            if (!between.TryGetValue(pair, out Bond bond))
            {
                bond = new Bond { a = pair.Item1, b = pair.Item2 };
                between[pair] = bond;
                bonds.Add(bond);
            }
            int before = bond.score;
            bond.score = Math.Max(-100, Math.Min(100, before + by));
            if (before < FriendsAt && bond.score >= FriendsAt) Tell(Kind.Friends, $"{NameOf(a)} and {NameOf(b)} are friends now", a, b);
            else if (before > EnemiesAt && bond.score <= EnemiesAt) Tell(Kind.Enemies, $"{NameOf(a)} and {NameOf(b)} have fallen out for good", a, b);
            else if (before <= EnemiesAt && bond.score > EnemiesAt) Tell(Kind.MadeUp, $"{NameOf(a)} and {NameOf(b)} have made up", a, b);
        }

        /// <summary>How warmly two people who meet are likely to get on: their sides, their guilds, and how it has gone so far.</summary>
        public float Warmth(string a, string b)
        {
            Side sa = SideOf(a), sb = SideOf(b);
            float warmth = Between(a, b) / 60f + (sa == sb ? 0.35f : Opposed(sa, sb) ? -0.75f : 0.1f);
            Guild ga = GuildOf(a), gb = GuildOf(b);
            if (ga != null && gb != null) warmth += ga == gb ? 1f : AtWar(ga, gb) ? -1.4f : -0.1f;
            return warmth;
        }

        /// <summary>The chance that meeting turns into a fight.</summary>
        public float Hostility(string a, string b)
        {
            if (SameGuild(a, b) || Friends(a, b)) return 0f;
            float chance = AtWar(GuildOf(a), GuildOf(b)) ? 0.7f : Enemies(a, b) ? 0.55f : Opposed(SideOf(a), SideOf(b)) ? 0.16f : SideOf(a) == Side.Trouble ? 0.10f : 0.015f;
            return Math.Min(0.9f, chance * (0.5f + 0.5f * Fierce(a)));
        }

        /// <summary>How fond somebody is of Big G. It only goes up to 100 and down to 0: they can lose interest, but not turn on him.</summary>
        public void Fonder(string id, int by)
        {
            Record r = Of(id);
            if (r == null) return;
            int before = r.fond;
            r.fond = Math.Max(0, Math.Min(100, r.fond + by));
            if (before < FriendsAt && r.fond >= FriendsAt) Tell(Kind.Friends, $"{NameOf(id)} and Big G are friends now", id, "");
        }

        public bool LikesPlayer(string id) => Of(id) is Record r && r.fond >= FriendsAt;

        /// <summary>The guild this one is at war with, if any.</summary>
        public Guild RivalsOf(string id)
        {
            Guild mine = GuildOf(id);
            War war = mine == null ? null : wars.Find(w => w.a == mine.id || w.b == mine.id);
            return war == null ? null : FindGuild(war.a == mine.id ? war.b : war.a);
        }

        public string WarText(War war)
        {
            Guild a = FindGuild(war.a), b = FindGuild(war.b);
            return a == null || b == null ? "" : $"{a.name} {war.pointsA} \u2013 {war.pointsB} {b.name}";
        }

        static bool Opposed(Side a, Side b) => (a == Side.Peace && b == Side.Trouble) || (a == Side.Trouble && b == Side.Peace);
        public bool SameGuild(string a, string b) => GuildOf(a) is Guild g && g == GuildOf(b);

        // ------------------------------------------------------------ fights

        /// <summary>One Citizen has put another on the floor.</summary>
        public void Beaten(string winner, string loser)
        {
            Record w = Of(winner), l = Of(loser);
            if (w == null || l == null || winner == loser) return;
            w.wins++;
            l.losses++;
            Tell(Kind.Beaten, $"{NameOf(winner)} floored {NameOf(loser)}", winner, loser);
            Learn(winner, 30 + 2 * Level(loser));
            Learn(loser, 8);
            Change(winner, loser, -18);

            Guild a = GuildOf(winner), b = GuildOf(loser);
            if (a == null || b == null || a == b) return;
            War war = Between(a, b);
            if (war != null)
            {
                if (war.a == a.id) war.pointsA++;
                else war.pointsB++;
            }
            else if (dice.NextDouble() < 0.3) Declare(a, b);
        }

        /// <summary>A Citizen has knocked down somebody who was only walking past.</summary>
        public void Mugged(string attacker)
        {
            Record r = Of(attacker);
            if (r == null) return;
            r.wins++;
            Tell(Kind.Mugged, $"{NameOf(attacker)} attacked a passer-by", attacker, "");
            Learn(attacker, 6);
        }

        // ------------------------------------------------------------ guilds

        War Between(Guild a, Guild b) => a == null || b == null ? null : wars.Find(w => (w.a == a.id && w.b == b.id) || (w.a == b.id && w.b == a.id));
        public bool AtWar(Guild a, Guild b) => Between(a, b) != null;
        public bool AtWar(string a, string b) => AtWar(GuildOf(a), GuildOf(b));

        void Declare(Guild a, Guild b)
        {
            if (AtWar(a, b) || a.members.Count < 2 || b.members.Count < 2) return;
            wars.Add(new War { a = a.id, b = b.id, minutesLeft = WarMinutes });
            Tell(Kind.War, $"{a.name} and {b.name} are at war", a.leader, b.leader);
        }

        static readonly string[] Places =
        {
            "Soho", "Camden", "Southwark", "Embankment", "Westminster", "Lambeth", "Whitehall", "Brixton", "Shoreditch", "Waterloo", "Strand", "Pimlico", "Covent Garden",
            "Vauxhall", "Night Bus", "Zone One", "Last Orders", "Northern Line", "Bank Holiday", "Thames Path", "Side Street", "Early Doors"
        };
        static readonly string[] Sorts =
        {
            "Regulars", "Irregulars", "Wanderers", "Collective", "Lot", "Rovers", "Crew", "Club", "Runners", "Social", "Union", "Company", "Athletic", "Strollers", "Alliance", "Mob"
        };

        /// <summary>Starts a guild. Anyone they are friends with who is free to join comes too.</summary>
        public Guild Found(string leader)
        {
            if (Of(leader) == null || GuildOf(leader) != null) return null;
            string name = null;
            for (int i = 0; i < 60 && (name == null || guilds.Any(g => g.name == name)); i++) name = $"The {Places[dice.Next(Places.Length)]} {Sorts[dice.Next(Sorts.Length)]}";
            if (guilds.Any(g => g.name == name)) return null;
            string tag = string.Concat(name.Split(' ').Skip(1).Select(w => char.ToUpperInvariant(w[0])));
            for (int extra = 2; guilds.Any(g => g.tag == tag); extra++) tag = tag.TrimEnd('2', '3', '4', '5', '6', '7', '8', '9') + extra;
            var guild = new Guild { id = Citizen.NewId(), name = name, tag = tag, leader = leader, side = SideOf(leader), hue = dice.Next(360) };
            guilds.Add(guild);
            guild.members.Add(leader);
            Of(leader).guild = guild.id;
            Tell(Kind.Founded, $"{NameOf(leader)} founded {name}", leader, "");
            foreach (string friend in FriendsOf(leader).ToArray())
                if (GuildOf(friend) == null && Suits(friend, guild)) Join(friend, guild);
            return guild;
        }

        bool Suits(string id, Guild guild) =>
            guild.members.Count < MostMembers && !Opposed(SideOf(id), guild.side) && !guild.members.Any(m => Opposed(SideOf(id), SideOf(m)) || Enemies(id, m));

        void Join(string id, Guild guild)
        {
            guild.members.Add(id);
            Of(id).guild = guild.id;
            Tell(Kind.Joined, $"{NameOf(id)} joined {guild.name}", id, guild.leader);
        }

        void Leave(string id)
        {
            Guild guild = GuildOf(id);
            if (guild == null) return;
            guild.members.Remove(id);
            Of(id).guild = "";
            if (guild.members.Count < 2)
            {
                foreach (string last in guild.members) Of(last).guild = "";
                guilds.Remove(guild);
                wars.RemoveAll(w => w.a == guild.id || w.b == guild.id);
                Tell(Kind.Disbanded, $"{guild.name} have packed it in", id, "");
                return;
            }
            if (guild.leader == id) guild.leader = guild.members.OrderByDescending(m => Of(m).xp).First();
            Tell(Kind.Left, $"{NameOf(id)} left {guild.name}", id, guild.leader);
        }

        // ------------------------------------------------------------ as time goes by

        /// <summary>
        /// Moves everything on. acting says who is being acted out in the street at the moment: what they do to each other is up to the
        /// crowd. The rest get on with it out of sight.
        /// </summary>
        public void Tick(float seconds, Func<string, bool> acting)
        {
            minutes += seconds / 60f;
            for (int i = wars.Count - 1; i >= 0; i--)
            {
                wars[i].minutesLeft -= seconds / 60f;
                if (wars[i].minutesLeft <= 0f) End(wars[i]);
            }
            guildTimer += seconds;
            if (guildTimer >= GuildEvery)
            {
                guildTimer = 0f;
                GuildRound();
            }
            meetTimer += seconds;
            if (meetTimer >= MeetEvery)
            {
                meetTimer = 0f;
                Meet(acting);
            }
        }

        void End(War war)
        {
            wars.Remove(war);
            Guild a = FindGuild(war.a), b = FindGuild(war.b);
            if (a == null || b == null) return;
            Guild won = war.pointsA > war.pointsB ? a : war.pointsB > war.pointsA ? b : null;
            if (won != null) won.warsWon++;
            Tell(Kind.Peace, won == null ? $"{a.name} and {b.name} have called it a draw" : $"{won.name} beat {(won == a ? b : a).name}, {Math.Max(war.pointsA, war.pointsB)} to {Math.Min(war.pointsA, war.pointsB)}", a.leader, b.leader);
        }

        void GuildRound()
        {
            if (people.Count < 3) return;
            int most = Math.Max(2, (people.Count + 9) / 10);
            Record someone = people[dice.Next(people.Count)];
            if (GuildOf(someone.id) == null)
            {
                Guild best = guilds.Where(g => Suits(someone.id, g)).OrderByDescending(g => g.members.Sum(m => Between(someone.id, m)) + dice.Next(20)).FirstOrDefault();
                double r = dice.NextDouble();
                bool knows = best != null && best.members.Any(m => Friends(someone.id, m));
                if (best != null && r < (knows ? 0.5 : 0.12)) Join(someone.id, best);
                else if (guilds.Count < most && r > (FriendsOf(someone.id).Any() ? 0.7 : 0.97)) Found(someone.id);
            }
            else if (dice.NextDouble() < 0.02) Leave(someone.id);
        }

        /// <summary>Two people out of sight run into each other.</summary>
        void Meet(Func<string, bool> acting)
        {
            List<Record> away = people.Where(p => !acting(p.id)).ToList();
            if (away.Count < 2) return;
            string a = away[dice.Next(away.Count)].id, b = away[dice.Next(away.Count)].id;
            // People look up those they get on with more often than they run into strangers.
            List<string> known = away.Where(p => p.id != a && (Between(a, p.id) > 0 || SameGuild(a, p.id))).Select(p => p.id).ToList();
            if (known.Count > 0 && dice.NextDouble() < 0.55) b = known[dice.Next(known.Count)];
            if (a == b) return;
            if (dice.NextDouble() < Hostility(a, b))
            {
                bool wins = dice.NextDouble() < 0.5 + 0.03 * (Level(a) - Level(b));
                Beaten(wins ? a : b, wins ? b : a);
            }
            else Talked(a, b);
        }

        /// <summary>How a conversation went. True if it went well.</summary>
        public bool Talked(string a, string b)
        {
            bool well = dice.NextDouble() < 0.72 + 0.35 * Warmth(a, b);
            Change(a, b, well ? dice.Next(6, 15) : -dice.Next(8, 18));
            Learn(a, 4);
            Learn(b, 4);
            return well;
        }

        void Tell(Kind kind, string text, string a, string b, bool quiet = false)
        {
            if (!quiet)
            {
                log.Add(new Line { minute = minutes, text = text });
                if (log.Count > LogLength) log.RemoveRange(0, log.Count - LogLength);
            }
            Happened?.Invoke(new Happening(kind, text, a, b));
        }
    }
}
