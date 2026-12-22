using System;
using System.Collections.Generic;
using UnityEngine;
using Random = UnityEngine.Random;

namespace BigG
{
    /// <summary>
    /// Somebody walking along the pavement, minding their own business. Runs from cars driven at them, and gets knocked flat (and back
    /// up, grumbling) by one that doesn't stop. Now and then a Citizen picks on one: most run for it, a few hit back.
    /// </summary>
    public sealed class Pedestrian : StreetPerson
    {
        Pavements paths;
        int from, to;
        float pace, side, scared, cowering, looking, phoning, legTime = 30f;
        StreetPerson threat;
        Speech speech;

        /// <summary>They said something: who, and what.</summary>
        public static event Action<StreetPerson, string> Said;
        /// <summary>A Citizen has left one of them on the floor.</summary>
        public static event Action<StreetPerson, Pedestrian> Floored;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void Reset()
        {
            Said = null;
            Floored = null;
        }

        protected override float Strength => 0.55f;
        public bool Bothered => Fighting || Down || threat || scared > 0f;

        public static Pedestrian Make(Pavements paths, int node, Transform parent, CitizenLibrary library, CitizenLibrary.Body kind, int[] colours, Speech speech)
        {
            var person = Create<Pedestrian>("Londoner", paths[node], Quaternion.identity, parent, library, kind, colours);
            person.speech = speech;
            person.paths = paths;
            person.from = node;
            person.to = person.NextFrom(node, -1);
            person.pace = Random.Range(1.2f, 1.65f);
            person.side = Random.Range(-0.9f, 0.9f);
            person.transform.position = person.Target(node);
            person.transform.localScale = Vector3.one * Random.Range(0.95f, 1.04f);
            Vector3 way = Flat(person.Target(person.to) - person.transform.position);
            if (way.sqrMagnitude > 0.01f) person.transform.rotation = Quaternion.LookRotation(way);
            return person;
        }

        protected override void Live(float dt)
        {
            if (cowering > 0f)
            {
                cowering -= dt;
                Stand(dt);
                if (cowering <= 0f) body.Rest();
                return;
            }
            if (phoning > 0f && !threat && scared <= 0f)
            {
                phoning -= dt;
                Stand(dt);
                if (phoning <= 0f) body.Rest();
                return;
            }

            // Cars coming at them fast: run.
            PlayerController player = City.Instance ? City.Instance.Player : null;
            if (player && player.Vehicle && player.Vehicle.Velocity.sqrMagnitude > 30f && DistanceTo(player.Vehicle.transform.position) < 10f) scared = 3.5f;
            scared -= dt;
            if (threat && (scared <= 0f || DistanceTo(threat.transform.position) > 30f)) threat = null;

            looking -= dt;
            if (looking <= 0f)
            {
                looking = Random.Range(8f, 25f);
                if (scared <= 0f && Random.value < 0.12f)
                {
                    phoning = Random.Range(6f, 14f);
                    body.Play("Phone", 0.4f);
                    return;
                }
            }

            legTime -= dt;
            if (Head(Target(to), scared > 0f ? RunSpeed : pace, 0.5f, dt) || Stuck || legTime < 0f)
            {
                int was = from;
                from = to;
                to = Stuck ? was : NextFrom(to, was);
                legTime = Vector3.Distance(paths[from], paths[to]) / pace + 4f;   // if it takes longer, somebody is in the way: leave it
            }
        }

        protected override void Challenged(StreetPerson by, bool friendly)
        {
            if (Down || Opponent) return;
            float r = Random.value;
            if (r < 0.18f)
            {
                Say("civ.fight");
                Attack(by);
            }
            else RunFrom(by, r < 0.5f);
        }

        protected override void Hurt(StreetPerson by)
        {
            Say(Random.value < 0.5f ? "civ.hit" : "civ.flee");
            if (Opponent && Health > 0.35f) return;
            StopFighting();
            RunFrom(by, Random.value < 0.3f);
        }

        void RunFrom(StreetPerson by, bool freezes)
        {
            threat = by;
            scared = 8f;
            phoning = 0f;
            if (freezes)
            {
                cowering = Random.Range(1.5f, 3.5f);
                body.Play("Cower", 0.2f);
            }
            else if (cowering <= 0f) body.Rest(0.15f);
            // Away from whoever it is, whichever end of this bit of pavement that means.
            Vector3 away = Flat(transform.position - by.transform.position);
            if (Vector3.Dot(away, Flat(paths[to] - transform.position)) < 0f) (from, to) = (to, from);
        }

        protected override void Lost(StreetPerson by)
        {
            threat = null;
            cowering = phoning = 0f;
            Say("civ.hit");
            Floored?.Invoke(by, this);
        }

        protected override void HitByCar(VehicleController car)
        {
            cowering = phoning = 0f;
            Say("car.base");
        }

        protected override void BackUp() => Say("civ.up");

        public void Thank(string who) => Say("civ.thanks", who);

        void Say(string kind, string other = null) => Said?.Invoke(this, speech?.Passerby(kind, other));

        Vector3 Target(int node)
        {
            Vector3 p = paths[node], along = Flat(p - paths[node == to ? from : to]);
            Vector3 across = along.sqrMagnitude > 0.01f ? Vector3.Cross(Vector3.up, along.normalized) : Vector3.zero;
            return p + across * side;
        }

        int NextFrom(int node, int previous)
        {
            IReadOnlyList<int> links = paths.From(node);
            if (links.Count == 0) return node;
            if (links.Count == 1) return links[0];
            int pick;
            do pick = links[Random.Range(0, links.Count)]; while (pick == previous);
            return pick;
        }
    }
}
