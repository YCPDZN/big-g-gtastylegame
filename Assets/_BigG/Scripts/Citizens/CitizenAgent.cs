using System.Collections.Generic;
using UnityEngine;
using Random = UnityEngine.Random;

namespace BigG
{
    /// <summary>
    /// A Citizen who is near enough to be seen. Picks things to do that suit them and sees each one through: going somewhere, standing
    /// about, coming over to say hello, stopping with somebody they know, picking a fight. CitizenCrowd decides who meets whom.
    /// </summary>
    public sealed class CitizenAgent : StreetPerson
    {
        public enum Doing { Walk, Idle, Phone, Wave, Cheer, Dance, Visit, Listen, Together, PickOn }

        CitizenCrowd crowd;
        Doing doing;
        float length, time, waited, legTime;   // length: how long to stay at it once there
        Vector3? spot;
        bool run, playing;
        string kind;                  // for Together: chat, shake, guild, argue, spar, dance, race, walk
        CitizenAgent with;
        Pedestrian picked, defending;
        float side;

        public CitizenCrowd.Resident Who { get; private set; }
        public Citizen Citizen => Who.Citizen;
        /// <summary>Has nothing on that can't be dropped.</summary>
        public bool Free => !Fighting && !Down && !with && doing is not (Doing.Listen or Doing.Visit or Doing.PickOn);
        public bool Talking => doing == Doing.Listen;
        public bool Visiting => doing == Doing.Visit;

        protected override float Strength => 0.9f + 0.02f * crowd.Society.Level(Citizen.id);

        public static CitizenAgent Make(CitizenCrowd crowd, CitizenCrowd.Resident who, Transform parent, CitizenLibrary library)
        {
            var agent = Create<CitizenAgent>(who.Citizen.name, who.At, who.Facing, parent, library, library.Find(who.Citizen.body), who.Citizen.colours);
            agent.crowd = crowd;
            agent.Who = who;
            agent.side = Random.Range(-0.9f, 0.9f);
            agent.Go(Doing.Walk, Random.Range(1f, 4f));
            return agent;
        }

        // ------------------------------------------------------------ choosing

        void Choose()
        {
            Personality mind = Who.Mind;
            bool visit = crowd.CanVisit(this);
            Pedestrian mark = crowd.SomebodyToPickOn(this);
            var options = new (Doing what, float weight)[]
            {
                (Doing.Walk, mind.Loves("walking") ? 6f : 4f),
                (Doing.Idle, mind.Is("lazy") || mind.Is("calm") ? 2.4f : 1f),
                (Doing.Phone, 0.8f), (Doing.Wave, 0.15f), (Doing.Cheer, 0.15f), (Doing.Dance, mind.Loves("music") ? 1.1f : 0.2f),
                (Doing.Visit, visit ? mind.Friendly * (crowd.Society.LikesPlayer(Citizen.id) ? 1.4f : 0.5f) : 0f),
                (Doing.PickOn, !mark ? 0f : Citizen.side == Side.Trouble ? 3.5f * mind.Fierce : Citizen.side == Side.Own ? 0.12f * mind.Fierce : 0f)
            };
            float total = 0f;
            foreach ((Doing _, float weight) in options) total += weight;
            float r = Random.value * total;
            Doing pick = Doing.Walk;
            foreach ((Doing what, float weight) in options)
            {
                r -= weight;
                if (r > 0f) continue;
                pick = what;
                break;
            }

            switch (pick)
            {
                case Doing.Walk:
                    Go(pick, Random.Range(1f, 5f)).run = Random.value < (mind.Is("lazy") ? 0.05f : 0.3f);   // players never walk anywhere either
                    if (Who.Step >= Who.Route.Count) crowd.WantsRoute(Who);
                    if (Random.value < 0.3f) crowd.Mutter(this);
                    break;
                case Doing.PickOn:
                    Go(pick, 0f);
                    picked = mark;
                    break;
                case Doing.Visit:
                    Go(pick, 4f);
                    break;
                default:
                    Go(pick, pick == Doing.Idle ? Random.Range(4f, 10f) : pick == Doing.Phone ? Random.Range(6f, 14f) : pick == Doing.Dance ? 6f : 1.9f);
                    if (pick == Doing.Idle && Random.value < 0.5f) crowd.Mutter(this);
                    break;
            }
        }

        CitizenAgent Go(Doing what, float forLong, Vector3? to = null)
        {
            if (playing) body.Rest();
            playing = false;
            doing = what;
            length = forLong;
            time = waited = 0f;
            spot = to;
            run = false;
            picked = null;
            with = null;
            return this;
        }

        // ------------------------------------------------------------ what the crowd asks of them

        /// <summary>Big G wants a word.</summary>
        public void Attend()
        {
            Part();
            Go(Doing.Listen, 7f);
        }

        /// <summary>Two of them stop to do something together. Each is given their own place to stand.</summary>
        public void Meet(CitizenAgent other, string what, Vector3 to, float forLong, bool hurry = false)
        {
            Go(Doing.Together, forLong, to);
            with = other;
            kind = what;
            run = hurry;
        }

        public void Gather(Vector3 to, bool dancing)
        {
            Go(dancing ? Doing.Dance : Doing.Cheer, dancing ? 7f : 4f, to);
            run = DistanceTo(to) > 8f;
        }

        public void Celebrate()
        {
            if (Free) Go(Doing.Cheer, 1.9f);
        }

        /// <summary>Goes for somebody who is attacking a passer-by.</summary>
        public void Defend(Pedestrian victim, StreetPerson attacker)
        {
            StartOn(attacker);
            defending = victim;
        }

        /// <summary>Ends whatever two of them were doing. finished is false if it was cut short.</summary>
        void Part(bool finished = false)
        {
            CitizenAgent other = with;
            string what = kind;
            with = null;
            kind = null;
            if (!other) return;
            if (other.with == this)
            {
                other.with = null;
                other.length = 0f;
            }
            if (finished) crowd.Parted(this, other, what);
        }

        // ------------------------------------------------------------ doing it

        protected override void Live(float dt)
        {
            time += dt;
            PlayerController player = City.Instance.Player;
            switch (doing)
            {
                case Doing.Walk:
                    if (FollowRoute(dt))
                    {
                        waited += dt;
                        if (waited > length) Choose();
                    }
                    if (Stuck) Who.Route.Clear();
                    return;

                case Doing.Visit:
                    if (player.Vehicle || time > 25f || Stuck)
                    {
                        Choose();
                        return;
                    }
                    if (waited <= 0f && !Head(player.transform.position, DistanceTo(player.transform.position) > 8f ? RunSpeed : WalkSpeed, 2.1f, dt)) return;
                    if (waited <= 0f)
                    {
                        Once("Wave");
                        crowd.Greet(this);
                    }
                    waited += dt;
                    Stand(dt);
                    Turn(player.transform.position - transform.position, dt);
                    if (waited > length) Choose();
                    return;

                case Doing.Listen:
                    waited += dt;
                    Stand(dt);
                    Turn(player.transform.position - transform.position, dt);
                    Loop("Talk", waited < length - 1.5f);
                    if (waited > length || DistanceTo(player.transform.position) > 7f) Choose();
                    return;

                case Doing.PickOn:
                    if (!picked || picked.Down || time > 18f || Stuck)
                    {
                        Choose();
                        return;
                    }
                    if (!Head(picked.transform.position, DistanceTo(picked.transform.position) > 4f ? RunSpeed : WalkSpeed, 1.2f, dt)) return;
                    Pedestrian mark = picked;
                    Go(Doing.Idle, 1f);
                    crowd.PickOn(this, mark);
                    return;

                default:
                    if (spot.HasValue && waited <= 0f && !Stuck && time < 25f && !Head(spot.Value, run ? RunSpeed : WalkSpeed, 0.25f, dt)) return;
                    waited += dt;
                    Stand(dt);
                    if (with) Turn(with.transform.position - transform.position, dt);
                    Gesture();
                    if (waited <= length) return;
                    if (with) Part(finished: true);
                    if (Free && waited > length) Choose();
                    return;
            }
        }

        void Gesture()
        {
            switch (doing)
            {
                case Doing.Phone: Loop("Phone", waited < length - 0.4f); break;
                case Doing.Dance: Loop("Dance", waited < length - 0.3f); break;
                case Doing.Wave: Once("Wave"); break;
                case Doing.Cheer: Once("Cheer"); break;
                case Doing.Together:
                    bool close = with && DistanceTo(with.transform.position) < 2.2f;   // the other one may still be on their way
                    if (!close && kind is not ("race" or "walk")) break;
                    if (kind == "dance") Loop("Dance", waited < length - 0.3f);
                    else if (kind == "shake") Once("Shake");
                    else if (kind == "race") Once("Cheer");
                    else if (kind != "walk") Loop("Talk", crowd.IsSaying(this));
                    break;
            }
        }

        void Loop(string clip, bool on)
        {
            if (on == playing) return;
            playing = on;
            if (on) body.Play(clip, 0.3f);
            else body.Rest();
        }

        void Once(string clip)
        {
            if (playing) return;
            playing = true;
            body.Play(clip, 0.2f);
        }

        /// <summary>Along the pavements to wherever they were going. True once there.</summary>
        bool FollowRoute(float dt)
        {
            List<int> route = Who.Route;
            if (Who.Step >= route.Count)
            {
                Stand(dt);
                if (Who.Queued) return false;   // still working out the way
                if (route.Count > 0) crowd.Arrived(this);
                route.Clear();
                Who.Step = 0;
                return true;
            }
            Vector3 goal = crowd.Pavements[route[Who.Step]];
            Vector3 along = Who.Step > 0 ? Flat(goal - crowd.Pavements[route[Who.Step - 1]]) : Vector3.zero;   // keep to their side of the path once on it
            if (along.sqrMagnitude > 0.01f) goal += Vector3.Cross(Vector3.up, along.normalized) * side;
            // Look past the point rather than slow down at it, unless it is the last one.
            Vector3 way = Flat(goal - transform.position);
            bool last = Who.Step == route.Count - 1;
            if (!Head(last ? goal : goal + way.normalized * 3f, run ? RunSpeed : WalkSpeed, 0.3f, dt) && way.magnitude > 0.8f && (legTime += dt) < 25f + way.magnitude) return false;
            Who.Node = route[Who.Step];
            Who.Step++;
            waited = legTime = 0f;
            return false;
        }

        // ------------------------------------------------------------ trouble

        protected override void Challenged(StreetPerson by, bool friendly)
        {
            Part();
            Go(Doing.Idle, 2f);
            base.Challenged(by, friendly);
        }

        /// <summary>Drops everything and goes for somebody.</summary>
        public void StartOn(StreetPerson other, bool friendly = false)
        {
            Part();
            Go(Doing.Idle, 2f);
            Attack(other, friendly);
        }

        protected override void Hurt(StreetPerson by)
        {
            if (!Opponent)
            {
                Attack(by);   // hit by somebody else while busy with nobody: turn round
                return;
            }
            float nerve = Who.Mind.Is("shy") || Who.Mind.Is("lazy") ? 0.35f : Who.Mind.Is("bold") || Who.Mind.Is("proud") ? 0f : 0.12f;
            if (Health > 0.25f || Random.value > nerve) return;
            // Thinks better of it.
            StopFighting();
            by.StopFighting();
            crowd.GaveUp(this, by);
            Go(Doing.Walk, 2f).run = true;
            Who.Route.Clear();
            crowd.WantsRoute(Who);
        }

        protected override void Won(StreetPerson over)
        {
            crowd.Won(this, over, defending);
            defending = null;
            // Anybody else still after them?
            foreach (StreetPerson other in Everyone)
                if (other.Opponent == this && !other.Down && other != over)
                {
                    Attack(other);
                    return;
                }
            Go(Doing.Cheer, 1.9f);
        }

        protected override void Lost(StreetPerson by)
        {
            defending = null;
            Part();
            Go(Doing.Idle, 1f);
            crowd.LostFight(this);
        }

        protected override void SparringOver(StreetPerson other) => crowd.Sparred(this, other as CitizenAgent);

        protected override void HitByCar(VehicleController car)
        {
            Part();
            Go(Doing.Idle, 2f);
            crowd.HitByCar(this, car);
        }

        protected override void BackUp() => Go(Doing.Idle, 1.5f);
    }
}
