using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using Random = UnityEngine.Random;

namespace BigG
{
    /// <summary>
    /// The Citizens at large in the city. All of them are always somewhere: the ones near the player have bodies and act for
    /// themselves (CitizenAgent), the rest walk their routes as a point on the map. Every few seconds two of them who are close enough
    /// may decide on something together, and how that goes changes the Society they live in.
    ///
    /// They do it all to each other and to passers-by. None of it is ever aimed at the player.
    /// </summary>
    public sealed class CitizenCrowd : MonoBehaviour
    {
        const int MostBodies = 26, Company = 18;   // how many the city tries to keep around the player
        const float BodyWithin = 105f, GoneBeyond = 140f, NotInSightWithin = 45f, PickOnEvery = 20f;

        /// <summary>One of them, with or without a body.</summary>
        public sealed class Resident
        {
            public Citizen Citizen;
            public Personality Mind;
            public CitizenAgent Agent;
            public Vector3 At;
            public Quaternion Facing = Quaternion.identity;
            public int Node, Step;
            public readonly List<int> Route = new List<int>();
            internal float Pause, Pace;
            internal bool Queued;
        }

        /// <summary>Words over somebody's head.</summary>
        public sealed class Bubble { public StreetPerson Who; public string Text; public float Left; }

        public static CitizenCrowd Instance { get; private set; }

        /// <summary>A Citizen near the player said something.</summary>
        public event Action<CitizenAgent, string> Said;

        readonly List<Resident> residents = new List<Resident>();
        readonly List<CitizenAgent> agents = new List<CitizenAgent>();
        readonly List<Bubble> bubbles = new List<Bubble>();
        readonly Queue<Resident> routes = new Queue<Resident>();
        readonly List<(float at, Action what)> later = new List<(float, Action)>();
        readonly Dictionary<string, float> lastTalk = new Dictionary<string, float>();
        readonly HashSet<string> acting = new HashSet<string>();
        readonly List<int> landmarks = new List<int>();
        readonly List<int> choice = new List<int>();
        const float Stroll = 1200f;   // as far as anybody goes on foot
        CitizenLibrary library;
        Speech speech;
        CityData data;
        float clock, bodyTimer, socialTimer = 4f, pickOnTimer = 12f, checkTimer, nextTube;
        bool settled;

        public Society Society { get; private set; }
        public Pavements Pavements { get; private set; }   // the city's
        public IReadOnlyList<CitizenAgent> Agents => agents;
        public IReadOnlyList<Bubble> Bubbles => bubbles;

        /// <summary>Called by City once the world is there. saved is how things stood in the save being continued, or null.</summary>
        public static void Begin(City city, Society saved)
        {
            CitizenLibrary library = CitizenLibrary.Load();
            var lines = Resources.Load<TextAsset>("CitizenLines");
            if (!library || !lines || city.Data.WalkNodes.Length == 0)
            {
                Debug.LogWarning("BIG G: no Citizens, because Resources/CitizenLibrary.asset is missing. Run BIG G > Rebuild Citizens.");
                return;
            }
            var crowd = new GameObject("Citizens").AddComponent<CitizenCrowd>();
            Instance = crowd;
            crowd.library = library;
            crowd.data = city.Data;
            crowd.speech = new Speech(lines.text, new System.Random());
            crowd.Pavements = city.Pavements;
            foreach (CityData.PlaceData place in city.Data.places) crowd.landmarks.Add(crowd.Pavements.Nearest(new Vector3(place.p[0], 0f, place.p[1])));

            crowd.Society = saved ?? new Society();
            crowd.Society.Settle(Citizens.All);
            crowd.Society.Happened += crowd.OnHappened;
            foreach (Citizen c in Citizens.All) crowd.MoveIn(c, city.Focus);
        }

        void MoveIn(Citizen citizen, Vector3 focus)
        {
            if (Pavements.Reachable.Count == 0) return;
            // Most start somewhere near the player, so there is somebody about from the first minute.
            int node = Random.value < 0.6f ? Around(focus, 130f) : Pavements.Reachable[Random.Range(0, Pavements.Reachable.Count)];
            residents.Add(new Resident { Citizen = citizen, Mind = new Personality(citizen), At = Pavements[node], Node = node, Pause = Random.Range(0f, 8f), Pace = 1.5f });
        }

        void OnEnable()
        {
            Pedestrian.Said += Speak;
            Pedestrian.Floored += OnFloored;
        }

        void OnDisable()
        {
            Pedestrian.Said -= Speak;
            Pedestrian.Floored -= OnFloored;
            if (Instance == this) Instance = null;
        }

        // ------------------------------------------------------------ every frame

        void Update()
        {
            float dt = Time.deltaTime;
            if (dt <= 0f) return;
            clock += dt;
            Vector3 focus = City.Instance.Focus;

            for (int i = 0; i < 2 && routes.Count > 0; i++) FindRoute(routes.Dequeue(), focus);
            foreach (Resident r in residents) if (!r.Agent) Drift(r, dt);
            bodyTimer -= dt;
            if (bodyTimer <= 0f)
            {
                bodyTimer = 0.4f;
                ComeAndGo(focus);
            }
            for (int i = later.Count - 1; i >= 0; i--)
            {
                if (clock < later[i].at) continue;
                Action what = later[i].what;
                later.RemoveAt(i);
                what();
            }
            for (int i = bubbles.Count - 1; i >= 0; i--)
                if (!bubbles[i].Who || (bubbles[i].Left -= dt) <= 0f) bubbles.RemoveAt(i);
            pickOnTimer -= dt;
            socialTimer -= dt;
            if (socialTimer <= 0f)
            {
                socialTimer = Random.Range(3.5f, 7f);
                Socialise();
            }
            Society.Tick(dt, acting.Contains);
            checkTimer -= dt;
            if (checkTimer <= 0f)
            {
                checkTimer = 2f;
                Wardrobe.Check();
            }
        }

        void LateUpdate()
        {
            if (Time.deltaTime > 0f) KeepApart();
        }

        /// <summary>Somebody with no body, moving along the map.</summary>
        void Drift(Resident r, float dt)
        {
            if (r.Step >= r.Route.Count)
            {
                r.Pause -= dt;
                if (r.Pause > 0f) return;
                r.Pause = Random.Range(5f, 25f);
                WantsRoute(r);
                return;
            }
            Vector3 goal = Pavements[r.Route[r.Step]];
            Vector3 way = goal - r.At;
            float left = way.magnitude, step = r.Pace * dt;
            if (left > step)
            {
                r.At += way / left * step;
                way.y = 0f;
                if (way.sqrMagnitude > 0.01f) r.Facing = Quaternion.LookRotation(way);
                return;
            }
            r.At = goal;
            r.Node = r.Route[r.Step++];
        }

        void ComeAndGo(Vector3 focus)
        {
            for (int i = agents.Count - 1; i >= 0; i--)
            {
                CitizenAgent a = agents[i];
                a.Who.At = a.transform.position;
                a.Who.Facing = a.transform.rotation;
                if (a.DistanceTo(focus) < GoneBeyond) continue;
                agents.RemoveAt(i);
                acting.Remove(a.Citizen.id);
                a.Who.Agent = null;
                Destroy(a.gameObject);
            }
            Camera view = Camera.main;
            while (agents.Count < MostBodies)
            {
                Resident next = null;
                float nearest = BodyWithin * BodyWithin;
                foreach (Resident r in residents)
                {
                    if (r.Agent || !CityCells.Solid(r.At)) continue;
                    Vector3 d = r.At - focus;
                    d.y = 0f;
                    if (d.sqrMagnitude >= nearest || (settled && d.magnitude < NotInSightWithin && InSight(view, r.At))) continue;
                    nearest = d.sqrMagnitude;
                    next = r;
                }
                if (next == null) break;
                next.Agent = CitizenAgent.Make(this, next, transform, library);
                agents.Add(next.Agent);
                acting.Add(next.Citizen.id);
            }
            settled = true;
            if (agents.Count < Company && clock > nextTube) TakeTheTube(view, focus);
        }

        /// <summary>
        /// The city is miles wide and most of it is out of sight. When it is quiet around the player, somebody from the far
        /// side of town turns up a street or two away, as if they had come by Underground.
        /// </summary>
        void TakeTheTube(Camera view, Vector3 focus)
        {
            nextTube = clock + 3f;
            Resident far = null;
            float furthest = 260f;
            foreach (Resident r in residents)
            {
                float d = Vector3.Distance(r.At, focus);
                if (r.Agent || d < furthest) continue;
                furthest = d;
                far = r;
            }
            if (far == null) return;
            int node = Around(focus, BodyWithin - 5f);
            if (Vector3.Distance(Pavements[node], focus) < 40f || InSight(view, Pavements[node])) return;
            far.At = Pavements[node];
            far.Node = node;
            far.Step = 0;
            far.Route.Clear();
            WantsRoute(far);
        }

        static bool InSight(Camera view, Vector3 at)
        {
            if (!view) return false;
            Vector3 v = view.WorldToViewportPoint(at + Vector3.up);
            return v.z > 0f && v.x > -0.05f && v.x < 1.05f && v.y > -0.1f && v.y < 1.1f;
        }

        void KeepApart()
        {
            const float personal = 0.75f;
            IReadOnlyList<StreetPerson> all = StreetPerson.Everyone;
            PlayerController player = City.Instance.Player;
            for (int i = 0; i < all.Count; i++)
            {
                Vector3 at = all[i].transform.position;
                for (int j = i + 1; j < all.Count; j++)
                {
                    Vector3 d = all[j].transform.position - at;
                    d.y = 0f;
                    float apart = d.sqrMagnitude;
                    if (apart > personal * personal || all[i].Down || all[j].Down) continue;
                    apart = Mathf.Sqrt(apart);
                    Vector3 push = apart > 0.01f ? d / apart : Vector3.right;
                    if (all[i].Speed > 0.3f || all[j].Speed > 0.3f) push += Vector3.Cross(Vector3.up, push) * 0.8f;   // round, not just back
                    push *= (personal - apart) * Mathf.Min(0.3f, 5f * Time.deltaTime);
                    all[j].Nudge(push);
                    all[i].Nudge(-push);
                }
                if (!player || player.Vehicle) continue;
                Vector3 p = at - player.transform.position;
                p.y = 0f;
                if (p.sqrMagnitude < personal * personal) all[i].Nudge((p.sqrMagnitude > 0.0001f ? p.normalized : Vector3.right) * ((personal - p.magnitude) * 0.5f));
            }
        }

        // ------------------------------------------------------------ where they go

        public void WantsRoute(Resident r)
        {
            if (r.Queued) return;
            r.Queued = true;
            routes.Enqueue(r);
        }

        void FindRoute(Resident r, Vector3 focus)
        {
            r.Queued = false;
            if (r.Agent) r.Node = Pavements.Nearest(r.Agent.transform.position);
            // Landmarks draw people, and so does wherever the player is: that is where things happen.
            float roll = Random.value;
            Vector3 at = Pavements[r.Node];
            int goal = roll < 0.55f && Vector3.Distance(at, focus) < Stroll ? Around(focus, 75f) : roll < 0.8f ? Landmark(at) : Around(at, 350f);
            if (r.Agent && Vector3.Distance(Pavements[goal], focus) > GoneBeyond && Random.value < 0.6f) goal = Around(focus, 90f);
            r.Step = 0;
            r.Pace = Random.value < 0.25f ? 4.8f : 1.5f;
            if (!Pavements.Route(r.Node, goal, r.Route)) r.Route.Clear();
        }

        int Around(Vector3 at, float within)
        {
            Pavements.Around(at, within, choice);
            return choice.Count > 0 ? choice[Random.Range(0, choice.Count)] : Pavements.Nearest(at);
        }

        /// <summary>One of the sights within a walk, or just somewhere up the road if there are none.</summary>
        int Landmark(Vector3 at)
        {
            choice.Clear();
            foreach (int node in landmarks) if ((Pavements[node] - at).sqrMagnitude < Stroll * Stroll) choice.Add(node);
            return choice.Count > 0 ? choice[Random.Range(0, choice.Count)] : Around(at, 350f);
        }

        /// <summary>Got where they were going. Seeing the sights counts for something.</summary>
        public void Arrived(CitizenAgent a) => Society.Learn(a.Citizen.id, landmarks.Contains(a.Who.Node) ? 12 : 3);

        // ------------------------------------------------------------ what they say

        Speech.About About(CitizenAgent a, CitizenAgent other = null)
        {
            string id = a.Citizen.id;
            string OneOf(IEnumerable<string> ids)
            {
                string[] list = ids.ToArray();
                return list.Length == 0 ? null : Society.NameOf(list[Random.Range(0, list.Length)]);
            }
            return new Speech.About
            {
                other = other ? other.Citizen.name : null, place = data.StreetAt(a.transform.position) ?? data.DistrictAt(a.transform.position),
                guild = Society.GuildOf(id)?.name, rivals = Society.RivalsOf(id)?.name,
                friend = OneOf(Society.FriendsOf(id)), enemy = OneOf(Society.EnemiesOf(id)), level = Society.Level(id)
            };
        }

        void Speak(StreetPerson who, string text)
        {
            if (!who || string.IsNullOrEmpty(text) || bubbles.Any(b => b.Text == text)) return;
            bubbles.RemoveAll(b => b.Who == who);
            bubbles.Add(new Bubble { Who = who, Text = text, Left = Mathf.Clamp(2.2f + text.Length * 0.055f, 3f, 8f) });
            if (who is CitizenAgent a && a.DistanceTo(City.Instance.Focus) < 32f) Said?.Invoke(a, text);
        }

        void Say(CitizenAgent a, string kind, CitizenAgent to = null) => Speak(a, speech.Say(kind, a.Citizen, a.Who.Mind, About(a, to)));
        public bool IsSaying(StreetPerson who) => bubbles.Any(b => b.Who == who);

        /// <summary>Thinking aloud waits until nobody else is talking.</summary>
        public void Mutter(CitizenAgent a)
        {
            if (bubbles.Count < 2) Speak(a, speech.Muse(a.Citizen, a.Who.Mind, About(a), Weather.Rain > 0.3f, DayNight.Darkness > 0.6f));
        }

        void Later(float seconds, Action what) => later.Add((clock + seconds, what));

        // ------------------------------------------------------------ Big G

        /// <summary>One of them at a time may come over to say hello.</summary>
        public bool CanVisit(CitizenAgent a)
        {
            PlayerController player = City.Instance.Player;
            return player && !player.Vehicle && a.DistanceTo(player.transform.position) < 20f && !agents.Any(o => o.Visiting || o.Talking);
        }

        public void Greet(CitizenAgent a)
        {
            bool friend = Society.LikesPlayer(a.Citizen.id);
            Speak(a, friend && Random.value < 0.7f ? speech.From("greet.friend", a.Citizen, a.Who.Mind, About(a)) : speech.Say("greet", a.Citizen, a.Who.Mind, About(a)));
            Society.Fonder(a.Citizen.id, 2);
        }

        /// <summary>Whoever the player could talk to from here, or null.</summary>
        public CitizenAgent Nearest(Vector3 at, float within)
        {
            CitizenAgent best = null;
            foreach (CitizenAgent a in agents)
            {
                float d = a.DistanceTo(at);
                if (d >= within || a.Fighting || a.Down) continue;
                within = d;
                best = a;
            }
            return best;
        }

        public void Talk(CitizenAgent a)
        {
            string id = a.Citizen.id;
            Society.Record record = Society.Of(id);
            a.Attend();
            if (record != null && !record.met)
            {
                record.met = true;
                Say(a, "intro");
            }
            else Speak(a, speech.Muse(a.Citizen, a.Who.Mind, About(a), Weather.Rain > 0.3f, DayNight.Darkness > 0.6f));
            // Pestering somebody doesn't make them any fonder.
            if (lastTalk.TryGetValue(id, out float last) && clock - last < 45f) return;
            lastTalk[id] = clock;
            Society.Fonder(id, 12);
        }

        // ------------------------------------------------------------ each other

        void Socialise()
        {
            List<CitizenAgent> free = agents.Where(a => a.Free).OrderBy(_ => Random.value).ToList();
            foreach (CitizenAgent a in free)
            {
                // A guild that finds itself in one place makes a noise about it.
                List<CitizenAgent> crew = free.Where(o => Society.SameGuild(a.Citizen.id, o.Citizen.id) && o.DistanceTo(a.transform.position) < 28f).ToList();
                if (crew.Count >= 3 && Random.value < 0.15f)
                {
                    Vector3 middle = a.transform.position;
                    bool dancing = Random.value < 0.5f;
                    for (int i = 0; i < crew.Count; i++)
                    {
                        float angle = i * Mathf.PI * 2f / crew.Count;
                        crew[i].Gather(middle + new Vector3(Mathf.Cos(angle), 0f, Mathf.Sin(angle)) * 1.6f, dancing);
                    }
                    Speak(a, speech.From("guild.base", a.Citizen, a.Who.Mind, About(a)));
                    return;
                }
                foreach (CitizenAgent b in free)
                {
                    if (a == b || a.DistanceTo(b.transform.position) > 17f || Random.value > 0.6f) continue;
                    if (Random.value < Society.Hostility(a.Citizen.id, b.Citizen.id)) StartFight(a, b);
                    else Pair(a, b);
                    return;
                }
            }
        }

        void Pair(CitizenAgent a, CitizenAgent b)
        {
            string x = a.Citizen.id, y = b.Citizen.id;
            float warmth = Society.Warmth(x, y);
            bool close = Society.Friends(x, y) || Society.SameGuild(x, y);
            bool scrappy = a.Who.Mind.Loves("scrapping") || b.Who.Mind.Loves("scrapping");
            var options = new (string kind, float weight)[]
            {
                ("chat", 2.5f), ("guild", Society.SameGuild(x, y) ? 2f : 0f), ("shake", warmth > 0.3f ? 0.6f : 0f), ("spar", scrappy ? 1.2f : 0.35f), ("dance", warmth > 0f ? 0.5f : 0f),
                ("race", close ? 0.8f : 0.25f), ("walk", close ? 2f : 0.3f), ("argue", warmth < 0f ? 3.5f : 0.25f)
            };
            float r = Random.value * options.Sum(o => o.weight);
            string kind = "chat";
            foreach ((string name, float weight) in options)
            {
                r -= weight;
                if (r > 0f) continue;
                kind = name;
                break;
            }

            (string first, string second) = speech.Exchanged(kind, a.Citizen, a.Who.Mind, About(a, b), b.Citizen, b.Who.Mind, About(b, a));
            Vector3 between = b.transform.position - a.transform.position;
            between.y = 0f;
            Vector3 middle = a.transform.position + between * 0.5f, apart = (between.sqrMagnitude > 0.01f ? between.normalized : Vector3.forward) * (kind == "shake" ? 0.47f : 0.62f);
            float seconds = kind == "shake" ? 2.6f : kind == "race" ? 2f : kind == "walk" ? 1.5f : 6f;
            if (kind is "race" or "walk")
            {
                // To the next corner but one, side by side.
                int from = Pavements.Nearest(a.transform.position), to = Around(a.transform.position, 45f);
                var route = new List<int>();
                Vector3 goal = Pavements.Route(from, to, route) && route.Count > 1 ? Pavements[route[Mathf.Min(route.Count - 1, 2)]] : middle;
                a.Meet(b, kind, goal, seconds, kind == "race");
                b.Meet(a, kind, goal + new Vector3(0.9f, 0f, 0.4f), seconds, kind == "race");
            }
            else if (kind == "spar") a.StartOn(b, friendly: true);
            else
            {
                a.Meet(b, kind, middle - apart, seconds);
                b.Meet(a, kind, middle + apart, seconds);
            }
            Speak(a, first);
            Later(Random.Range(2f, 3f), () => { if (b && !b.Fighting && !b.Down) Speak(b, second); });
        }

        /// <summary>Two of them have finished whatever it was. How it went goes on the record.</summary>
        public void Parted(CitizenAgent a, CitizenAgent b, string kind)
        {
            string x = a.Citizen.id, y = b.Citizen.id;
            switch (kind)
            {
                case "argue":
                    Society.Change(x, y, -Random.Range(9, 20));
                    if (Random.value < 0.35f * a.Who.Mind.Fierce) StartFight(a, b);
                    break;
                case "chat":
                    Society.Talked(x, y);
                    break;
                case "race":
                    Society.Change(x, y, 5);
                    Reply(a, b, "raceEnd");
                    break;
                default:
                    Society.Change(x, y, Random.Range(6, 13));
                    break;
            }
        }

        void Reply(CitizenAgent a, CitizenAgent b, string kind)
        {
            (string first, string second) = speech.Exchanged(kind, a.Citizen, a.Who.Mind, About(a, b), b.Citizen, b.Who.Mind, About(b, a));
            Speak(a, first);
            Later(1.9f, () => { if (b) Speak(b, second); });
        }

        public void Sparred(CitizenAgent a, CitizenAgent b)
        {
            if (!b) return;
            Society.Change(a.Citizen.id, b.Citizen.id, 8);
            Society.Learn(a.Citizen.id, 10);
            Society.Learn(b.Citizen.id, 10);
            Reply(a, b, "sparEnd");
        }

        // ------------------------------------------------------------ trouble

        void StartFight(CitizenAgent a, CitizenAgent b)
        {
            string x = a.Citizen.id, y = b.Citizen.id;
            string kind = Society.AtWar(x, y) ? "attack.war" : Society.Enemies(x, y) ? "attack.enemy" : "attack.base";
            Speak(a, speech.From(kind, a.Citizen, a.Who.Mind, About(a, b)) ?? speech.From("attack.base", a.Citizen, a.Who.Mind, About(a, b)));
            a.StartOn(b);
            Society.Change(x, y, -6);
            CallForHelp(a, b);
        }

        /// <summary>Friends and guildmates close by may pile in, on either side. It has to be somebody they have nothing to do with themselves.</summary>
        void CallForHelp(CitizenAgent a, CitizenAgent b)
        {
            int helpers = 0;
            foreach (CitizenAgent o in agents.Where(o => o.Free && o != a && o != b && o.DistanceTo(b.transform.position) < 18f).OrderBy(_ => Random.value))
            {
                string id = o.Citizen.id;
                bool withA = Close(id, a.Citizen.id), withB = Close(id, b.Citizen.id);
                if (withA == withB || Random.value > (withB ? 0.7f : 0.4f)) continue;
                CitizenAgent friend = withB ? b : a, foe = withB ? a : b;
                if (++helpers > 3) return;
                Later(Random.Range(0.8f, 2.2f), () =>
                {
                    if (!o || !friend || !foe || !o.Free || foe.Down || !foe.Fighting) return;
                    Say(o, "help", friend);
                    o.StartOn(foe);
                });
            }
        }

        bool Close(string a, string b) => Society.SameGuild(a, b) || Society.Friends(a, b);

        /// <summary>A passer-by within reach who isn't already having a bad day. Not too often, or there would be nobody left.</summary>
        public Pedestrian SomebodyToPickOn(CitizenAgent a)
        {
            if (pickOnTimer > 0f || a.Citizen.side == Side.Peace) return null;
            Pedestrian best = null;
            float nearest = 24f;
            foreach (StreetPerson person in StreetPerson.Everyone)
            {
                if (person is not Pedestrian p || p.Bothered) continue;
                float d = p.DistanceTo(a.transform.position);
                if (d >= nearest) continue;
                nearest = d;
                best = p;
            }
            return best;
        }

        public void PickOn(CitizenAgent a, Pedestrian victim)
        {
            pickOnTimer = PickOnEvery * Random.Range(0.8f, 1.6f);
            Speak(a, speech.From("attack.civ", a.Citizen, a.Who.Mind, About(a)));
            a.StartOn(victim);
            // The ones who keep the peace don't stand for it.
            CitizenAgent hero = agents.Where(o => o.Free && o.Citizen.side == Side.Peace && !Close(o.Citizen.id, a.Citizen.id) && o.DistanceTo(a.transform.position) < 24f)
                .OrderBy(o => o.DistanceTo(a.transform.position)).FirstOrDefault();
            if (!hero || Random.value > 0.65f) return;
            Later(Random.Range(0.8f, 1.8f), () =>
            {
                if (!hero || !a || !hero.Free || a.Down) return;
                Say(hero, "defend");
                hero.Defend(victim, a);
                Society.Change(hero.Citizen.id, a.Citizen.id, -10);
                CallForHelp(hero, a);
            });
        }

        void OnFloored(StreetPerson by, Pedestrian victim)
        {
            if (by is CitizenAgent a) Society.Mugged(a.Citizen.id);
        }

        public void Won(CitizenAgent a, StreetPerson over, Pedestrian defended)
        {
            if (over is CitizenAgent b) Society.Beaten(a.Citizen.id, b.Citizen.id);
            Later(0.6f, () => { if (a && !a.Fighting && !a.Down) Say(a, "win"); });
            if (!defended) return;
            Society.Learn(a.Citizen.id, 15);
            Later(1.8f, () => { if (defended && !defended.Down && a) defended.Thank(a.Citizen.name); });
        }

        public void LostFight(CitizenAgent a) => Say(a, "lose");

        public void GaveUp(CitizenAgent a, StreetPerson to)
        {
            Say(a, "flee");
            if (to is CitizenAgent b) Society.Beaten(b.Citizen.id, a.Citizen.id);
        }

        /// <summary>They mind, but they don't come after anybody for it.</summary>
        public void HitByCar(CitizenAgent a, VehicleController car)
        {
            Say(a, "car");
            if (car.PlayerDriven) Society.Fonder(a.Citizen.id, -25);
        }

        void OnHappened(Society.Happening h)
        {
            if (h.Kind != Society.Kind.Level) return;
            CitizenAgent a = agents.Find(o => o && o.Citizen.id == h.A);
            if (!a || a.Fighting || a.Down) return;
            Say(a, "ding");
            a.Celebrate();
        }
    }
}
