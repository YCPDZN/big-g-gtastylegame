using System;
using System.Collections.Generic;
using UnityEngine;
using Random = UnityEngine.Random;

namespace BigG
{
    /// <summary>
    /// Anybody in the street with a body to walk about in, get knocked over and throw a punch: a Citizen (CitizenAgent) or somebody
    /// passing by (Pedestrian).
    ///
    /// Big G is not one of these. A fight is always with a StreetPerson, so nobody can be made to attack the player: there is no way
    /// to write it.
    /// </summary>
    public abstract class StreetPerson : MonoBehaviour
    {
        protected const float WalkSpeed = 1.5f, RunSpeed = 4.8f, SprintSpeed = 7f;
        const float ArmsLength = 1.05f;

        static readonly List<StreetPerson> everyone = new List<StreetPerson>();
        public static IReadOnlyList<StreetPerson> Everyone => everyone;

        protected CitizenBody body;
        float groundY, punchTimer, landTimer, downTime, fightTime, blockedTime;
        int frame;
        bool blocked, getsUp;
        Vector3 knock;

        /// <summary>Who they are fighting.</summary>
        public StreetPerson Opponent { get; private set; }
        /// <summary>Only sparring, so nobody gets hurt.</summary>
        public bool Friendly { get; private set; }
        public bool Fighting => Opponent;
        public bool Down => downTime > 0f;
        public float Health { get; private set; } = 1f;   // 0 to 1
        public float Speed { get; private set; }
        /// <summary>1 is somebody ordinary. Hits land harder and hurt less as it goes up.</summary>
        protected virtual float Strength => 1f;
        protected bool Stuck => blockedTime > 1.2f;

        /// <summary>Somebody hit this one.</summary>
        protected virtual void Hurt(StreetPerson by) { }
        /// <summary>The fight is over: this one is on the floor, or has given up, and by is still standing.</summary>
        protected virtual void Lost(StreetPerson by) { }
        protected virtual void Won(StreetPerson over) { }
        protected virtual void SparringOver(StreetPerson with) { }
        protected virtual void HitByCar(VehicleController car) { }
        protected virtual void BackUp() { }

        protected static T Create<T>(string name, Vector3 at, Quaternion facing, Transform parent, CitizenLibrary library, CitizenLibrary.Body kind, int[] colours) where T : StreetPerson
        {
            var made = new GameObject(name) { layer = LayerMask.NameToLayer("Character") };
            made.transform.SetParent(parent, false);
            made.transform.SetPositionAndRotation(at, facing);
            var capsule = made.AddComponent<CapsuleCollider>();
            capsule.isTrigger = true;
            capsule.radius = 0.35f;
            capsule.height = 1.8f;
            capsule.center = new Vector3(0f, 0.9f, 0f);
            var rigid = made.AddComponent<Rigidbody>();
            rigid.isKinematic = true;
            rigid.useGravity = false;
            var person = made.AddComponent<T>();
            person.body = CitizenBody.Make(kind, made.transform);
            person.body.Dress(library, kind, colours);
            person.groundY = at.y;
            person.frame = Random.Range(0, 8);
            person.FindGround(at);
            return person;
        }

        protected virtual void OnEnable() => everyone.Add(this);
        protected virtual void OnDisable()
        {
            everyone.Remove(this);
            Opponent = null;
        }

        // ------------------------------------------------------------ getting about

        /// <summary>Walks towards a point. True once there.</summary>
        protected bool Head(Vector3 goal, float pace, float stop, float dt)
        {
            Vector3 way = goal - transform.position;
            way.y = 0f;
            float left = way.magnitude;
            bool there = left <= stop;
            Move(there ? Vector3.zero : way / left, there ? 0f : Mathf.Min(pace, Mathf.Max(0.8f, (left - stop) * 3f)), dt);
            return there;
        }

        protected void Stand(float dt) => Move(Vector3.zero, 0f, dt);

        void Move(Vector3 way, float pace, float dt)
        {
            Speed = Mathf.MoveTowards(Speed, pace, (pace > Speed ? 6f : 12f) * dt);
            if (way != Vector3.zero) Turn(way, dt, 7f);
            Vector3 at = transform.position;
            bool look = ++frame % 6 == 0;
            if (look && Speed > 0.2f) blocked = Physics.Raycast(at + Vector3.up * 0.9f, transform.forward, 0.55f, 1, QueryTriggerInteraction.Ignore);
            blockedTime = blocked && pace > 0f ? blockedTime + dt : 0f;
            if (blocked) Speed = Mathf.Min(Speed, 0.3f);
            else at += transform.forward * (Speed * dt);
            if (look) FindGround(at);
            at.y = Mathf.Lerp(at.y, groundY, 1f - Mathf.Exp(-12f * dt));
            transform.position = at;
            body.Speed = blocked ? 0f : Speed;
        }

        /// <summary>Kerbs, the park, the odd slope: keeps their feet on whatever is underneath.</summary>
        void FindGround(Vector3 at)
        {
            if (Physics.Raycast(at + Vector3.up * 1.2f, Vector3.down, out RaycastHit hit, 4f, 1, QueryTriggerInteraction.Ignore)) groundY = hit.point.y;
        }

        protected void Turn(Vector3 way, float dt, float rate = 8f)
        {
            way.y = 0f;
            if (way.sqrMagnitude > 0.0004f) transform.rotation = Quaternion.Slerp(transform.rotation, Quaternion.LookRotation(way), 1f - Mathf.Exp(-rate * dt));
        }

        /// <summary>Eases them aside so that nobody stands inside anybody else, Big G included.</summary>
        public void Nudge(Vector3 by)
        {
            by.y = 0f;
            if (!Down && !Physics.Raycast(transform.position + Vector3.up * 0.9f, by, by.magnitude + 0.3f, 1, QueryTriggerInteraction.Ignore)) transform.position += by;
        }

        // ------------------------------------------------------------ fighting

        /// <summary>Starts on somebody. They square up in return unless they are busy or have other ideas.</summary>
        public void Attack(StreetPerson other, bool friendly = false)
        {
            if (!other || other == this || Down || other.Down) return;
            Opponent = other;
            Friendly = friendly;
            fightTime = 0f;
            punchTimer = Random.Range(0.3f, 0.8f);
            body.Rest();
            body.Fighting = true;
            other.Challenged(this, friendly);
        }

        /// <summary>Somebody has started on this one. Most people defend themselves.</summary>
        protected virtual void Challenged(StreetPerson by, bool friendly)
        {
            if (!Opponent && !Down) Attack(by, friendly);
        }

        public void StopFighting()
        {
            if (Opponent) body.Fighting = false;
            Opponent = null;
            Friendly = false;
        }

        void Fight(float dt)
        {
            fightTime += dt;
            StreetPerson other = Opponent;
            if (Friendly && fightTime > 9f)
            {
                bool still = other.Opponent == this;
                StopFighting();
                if (!still) return;
                other.StopFighting();
                SparringOver(other);
                return;
            }
            float apart = Flat(other.transform.position - transform.position).magnitude;
            if (other.Down || apart > 25f || fightTime > 50f || Stuck)
            {
                StopFighting();
                return;
            }

            if (landTimer > 0f && (landTimer -= dt) <= 0f && apart < ArmsLength + 0.45f) other.TakeHit(this);
            if (other.Down || !Opponent) return;
            if (apart > ArmsLength + 0.15f)
            {
                Head(other.transform.position, apart > 5f ? SprintSpeed : apart > 2f ? RunSpeed : WalkSpeed, ArmsLength, dt);
                return;
            }
            Stand(dt);
            Turn(other.transform.position - transform.position, dt, 12f);
            punchTimer -= dt;
            if (punchTimer > 0f) return;
            punchTimer = Random.Range(0.75f, 1.6f);
            float r = Random.value;
            body.Play(r < 0.45f ? "Jab" : r < 0.8f ? "Cross" : "Hook", 0.06f);
            landTimer = r < 0.45f ? 0.25f : r < 0.8f ? 0.33f : 0.38f;   // when the clip has the fist at its furthest
        }

        void TakeHit(StreetPerson by)
        {
            if (Down) return;
            if (by.Friendly)
            {
                body.Play("Hit", 0.05f);
                return;
            }
            Health -= Random.Range(0.10f, 0.20f) * by.Strength / Strength;
            punchTimer = Mathf.Max(punchTimer, 0.35f);
            landTimer = 0f;
            if (Health > 0f)
            {
                body.Play("Hit", 0.05f);
                Hurt(by);
                return;
            }
            Turn(by.transform.position - transform.position, 1f, 50f);
            Fall(Flat(transform.position - by.transform.position).normalized * 1.2f, Random.Range(6f, 9f));
            Lost(by);
            if (by.Opponent == this) by.StopFighting();
            by.Won(this);
        }

        void Fall(Vector3 push, float seconds)
        {
            StopFighting();
            downTime = seconds;
            getsUp = false;
            knock = push;
            Speed = 0f;
            landTimer = 0f;
            body.Speed = 0f;
            body.Play("Knockdown", 0.08f);
        }

        /// <summary>On the floor, coming round, getting up.</summary>
        void Lie(float dt)
        {
            const float gettingUp = 1.6f;
            transform.position += knock * dt;
            knock = Vector3.Lerp(knock, Vector3.zero, 1f - Mathf.Exp(-5f * dt));
            downTime -= dt;
            if (!getsUp && downTime < gettingUp)
            {
                getsUp = true;
                body.Play("GetUp", 0.1f);
            }
            if (downTime > 0f) return;
            Health = Mathf.Max(Health, 0.5f);
            BackUp();
        }

        void OnTriggerEnter(Collider other)
        {
            if (Down || !other.attachedRigidbody || !other.attachedRigidbody.TryGetComponent(out VehicleController car)) return;
            Vector3 v = car.Velocity;
            v.y = 0f;
            if (v.magnitude < 3.5f) return;
            transform.rotation = Quaternion.LookRotation(-v);
            Health = Mathf.Max(0.05f, Health - v.magnitude * 0.05f);
            Fall(Vector3.ClampMagnitude(v * 0.8f, 9f), 5f);
            HitByCar(car);
        }

        // ------------------------------------------------------------ every frame

        void Update()
        {
            float dt = Time.deltaTime;
            if (dt <= 0f || !body) return;
            if (Down)
            {
                Lie(dt);
                return;
            }
            if (!Opponent)
            {
                if (Health < 1f) Health = Mathf.Min(1f, Health + dt * 0.03f);
                body.Fighting = false;
            }
            if (Opponent) Fight(dt);
            else Live(dt);
        }

        /// <summary>What they do when nobody is hitting them.</summary>
        protected abstract void Live(float dt);

        protected static Vector3 Flat(Vector3 v) => new Vector3(v.x, 0f, v.z);
        public float DistanceTo(Vector3 at) => Flat(transform.position - at).magnitude;
    }
}
