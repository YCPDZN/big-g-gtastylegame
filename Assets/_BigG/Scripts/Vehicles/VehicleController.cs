using System;
using UnityEngine;

namespace BigG
{
    /// <summary>
    /// An arcade car on raycast wheels: a spring and damper under each corner, tyres that grip up to a
    /// limit and then slide, rear-wheel drive, a handbrake for turning hard. Traffic drives it as a
    /// kinematic body along its lane; the player, or a crash, hands it over to physics.
    /// </summary>
    [RequireComponent(typeof(Rigidbody))]
    public sealed class VehicleController : MonoBehaviour
    {
        static readonly int EmissionId = Shader.PropertyToID("_EmissionColor");
        static readonly int BaseColourId = Shader.PropertyToID("_BaseColor");
        static AudioClip engineClip, hornClip;

        [Serializable]
        public sealed class Wheel
        {
            public Transform visual;
            public float radius = 0.32f;
            public bool front;
            [NonSerialized] public Vector3 hub, mount;
            [NonSerialized] public Quaternion rest;
            [NonSerialized] public float compression, spin;
            [NonSerialized] public bool grounded;
        }

        [SerializeField] string displayName = "Car";
        [SerializeField] Wheel[] wheels = Array.Empty<Wheel>();
        [SerializeField] Renderer[] paint = Array.Empty<Renderer>();
        [SerializeField] Renderer[] headLamps = Array.Empty<Renderer>();
        [SerializeField] Renderer[] tailLamps = Array.Empty<Renderer>();
        [SerializeField] Renderer[] signs = Array.Empty<Renderer>();
        [SerializeField] Transform seat;
        [SerializeField] float halfWidth = 0.9f;
        [SerializeField] float halfLength = 2.2f;
        [SerializeField] LayerMask ground = 1;

        [Header("Engine and brakes")]
        [SerializeField] float topSpeed = 44f;
        [SerializeField] float acceleration = 7.5f;
        [SerializeField] float reverseSpeed = 9f;
        [SerializeField] float braking = 11f;
        [SerializeField] bool allWheelDrive;

        [Header("Suspension and tyres")]
        [SerializeField] float travel = 0.28f;
        [SerializeField] float springRate = 36000f;
        [SerializeField, Range(0f, 1f)] float dampingRatio = 0.42f;
        [SerializeField] float frontGrip = 0.62f;
        [SerializeField] float rearGrip = 0.55f;
        [SerializeField] float friction = 1.25f;
        [SerializeField] float downforce = 1.1f;
        [SerializeField] float maxSteer = 36f;
        [SerializeField] float highSpeedSteer = 9f;

        Rigidbody body;
        MaterialPropertyBlock block;
        [SerializeField] Color paintColour = Color.white;
        float throttle, steerInput, steerAngle, stuckTime, springDamper;
        bool handbrake, lightsOn, brakeLights, wasLit;
        Vector3 lastPosition, kinematicVelocity;
        AudioSource engine, horn;
        Light[] beams;

        public string DisplayName => displayName;
        public Transform Seat => seat;
        public Rigidbody Body => body;
        public float HalfWidth => halfWidth;
        public float HalfLength => halfLength;
        public bool PlayerDriven { get; private set; }
        public bool InTraffic => body && body.isKinematic;
        public Vector3 Velocity => body.isKinematic ? kinematicVelocity : body.Velocity();
        public float ForwardSpeed => Vector3.Dot(Velocity, transform.forward);
        public float SteerAngle => steerAngle;
        public Color Paint => paintColour;

        public void Configure(string title, Wheel[] wheelSet, Renderer[] bodywork, Renderer[] heads, Renderer[] tails, Renderer[] lit, Transform driverSeat,
                              float width, float length, LayerMask groundLayers, float speed, float accel, float mass, Color colour)
        {
            paintColour = colour;
            displayName = title;
            wheels = wheelSet;
            paint = bodywork;
            headLamps = heads;
            tailLamps = tails;
            signs = lit;
            seat = driverSeat;
            halfWidth = width * 0.5f;
            halfLength = length * 0.5f;
            ground = groundLayers;
            topSpeed = speed;
            acceleration = accel;
            GetComponent<Rigidbody>().mass = mass;
        }

        void Awake()
        {
            body = GetComponent<Rigidbody>();
            body.interpolation = RigidbodyInterpolation.Interpolate;
            body.collisionDetectionMode = CollisionDetectionMode.ContinuousDynamic;
            body.centerOfMass = new Vector3(0f, 0.42f, 0.05f);
            body.SetDrag(0.02f, 0.6f);
            block = new MaterialPropertyBlock();

            float perWheel = body.mass / Mathf.Max(1, wheels.Length);
            float sag = perWheel * -Physics.gravity.y / springRate;
            springDamper = dampingRatio * 2f * Mathf.Sqrt(springRate * perWheel);
            foreach (Wheel w in wheels)
            {
                w.hub = transform.InverseTransformPoint(w.visual.position);
                w.mount = w.hub + Vector3.up * (travel - sag);
                w.rest = w.visual.localRotation;
                w.compression = sag;
            }
            lastPosition = transform.position;
            Repaint(paintColour);
            SetLights(false, false);
        }

        /// <summary>Gives the car a colour of its own. Taxis and vans keep theirs.</summary>
        public void Repaint(Color colour)
        {
            paintColour = colour;
            block.Clear();
            block.SetColor(BaseColourId, colour);
            foreach (Renderer r in paint) r.SetPropertyBlock(block);
        }

        /// <summary>throttle: forward is positive; pulling back brakes, then reverses once stopped.</summary>
        public void Drive(float throttleInput, float steer, bool handbrakeOn)
        {
            throttle = Mathf.Clamp(throttleInput, -1f, 1f);
            steerInput = Mathf.Clamp(steer, -1f, 1f);
            handbrake = handbrakeOn;
        }

        /// <summary>Traffic moves it along the lane; physics stays out of the way until something hits it.</summary>
        public void SetTraffic(bool traffic)
        {
            if (traffic == body.isKinematic) return;
            if (!traffic) body.isKinematic = false;
            if (!traffic) body.SetVelocity(kinematicVelocity);
            else
            {
                body.SetVelocity(Vector3.zero);
                body.angularVelocity = Vector3.zero;
                body.isKinematic = true;
            }
        }

        public void MoveTraffic(Vector3 position, Quaternion rotation, float speed, float steer, bool brakingNow)
        {
            body.MovePosition(position);
            body.MoveRotation(rotation);
            steerAngle = steer;
            brakeLights = brakingNow;
        }

        public void SetPlayerDriven(bool driven)
        {
            PlayerDriven = driven;
            if (driven)
            {
                SetTraffic(false);
                body.WakeUp();
                EnsureSound();
            }
            else
            {
                Drive(0f, 0f, true);
                if (engine) engine.Stop();
            }
        }

        public void Horn(bool on)
        {
            EnsureSound();
            if (on && !horn.isPlaying) horn.Play();
            else if (!on && horn.isPlaying) horn.Stop();
        }

        void FixedUpdate()
        {
            float dt = Time.fixedDeltaTime;
            kinematicVelocity = (transform.position - lastPosition) / dt;
            lastPosition = transform.position;
            if (body.isKinematic) return;

            Vector3 up = transform.up, forward = transform.forward;
            Vector3 velocity = body.Velocity();
            float speed = Vector3.Dot(velocity, forward);

            float limit = Mathf.Lerp(maxSteer, highSpeedSteer, Mathf.InverseLerp(4f, 38f, Mathf.Abs(speed)));
            steerAngle = Mathf.MoveTowards(steerAngle, steerInput * limit, 140f * dt);

            float drive = 0f, brake = 0f;
            if (throttle > 0.02f)
            {
                if (speed < -0.8f) brake = throttle;
                else drive = throttle * Mathf.Max(0f, 1f - Mathf.Pow(Mathf.Clamp01(speed / topSpeed), 1.7f));
            }
            else if (throttle < -0.02f)
            {
                if (speed > 0.8f) brake = -throttle;
                else drive = throttle * 0.6f * Mathf.Clamp01(1f + speed / reverseSpeed);
            }
            bool parked = Mathf.Abs(throttle) < 0.02f && Mathf.Abs(speed) < 0.6f;
            brakeLights = brake > 0.1f || (PlayerDriven && handbrake);

            float perWheel = body.mass / wheels.Length;
            int driven = 0, grounded = 0;
            foreach (Wheel w in wheels) if (allWheelDrive || !w.front) driven++;

            foreach (Wheel w in wheels)
            {
                Vector3 mount = transform.TransformPoint(w.mount);
                float reach = travel + w.radius;
                w.grounded = Physics.Raycast(mount, -up, out RaycastHit hit, reach, ground, QueryTriggerInteraction.Ignore);
                if (!w.grounded)
                {
                    w.compression = 0f;
                    continue;
                }
                grounded++;

                float compression = travel - (hit.distance - w.radius);
                float load = Mathf.Max(0f, springRate * compression + springDamper * (compression - w.compression) / dt);
                w.compression = compression;
                body.AddForceAtPosition(up * load, mount);

                Quaternion steer = w.front ? Quaternion.AngleAxis(steerAngle, up) : Quaternion.identity;
                Vector3 along = Vector3.ProjectOnPlane(steer * forward, hit.normal).normalized;
                Vector3 across = Vector3.Cross(hit.normal, along);
                Vector3 pointVelocity = body.GetPointVelocity(hit.point);
                float vLong = Vector3.Dot(pointVelocity, along), vLat = Vector3.Dot(pointVelocity, across);
                float stopLong = Mathf.Abs(vLong) * perWheel / dt;

                float grip = w.front ? frontGrip : rearGrip;
                if (handbrake && !w.front) grip *= 0.28f;
                float side = -vLat * grip * perWheel / dt;

                float push = 0f;
                if (allWheelDrive || !w.front) push += drive * acceleration * body.mass / driven;
                if (brake > 0f) push -= Mathf.Sign(vLong) * Mathf.Min(brake * braking * perWheel, stopLong);
                if ((handbrake && !w.front) || parked) push -= Mathf.Sign(vLong) * Mathf.Min(braking * perWheel, stopLong);
                push -= vLong * 18f;   // rolling resistance

                var tyre = new Vector2(push, side);
                float most = friction * load;
                if (tyre.sqrMagnitude > most * most) tyre = tyre.normalized * most;
                // Applying the force a little above the road keeps the body from rolling over in hard corners.
                body.AddForceAtPosition(along * tyre.x + across * tyre.y, hit.point + up * 0.25f);
                w.spin += vLong / w.radius * Mathf.Rad2Deg * dt;
            }

            if (grounded > 0) body.AddForce(-up * (downforce * velocity.sqrMagnitude), ForceMode.Force);
            else
            {
                // In the air: gently level out so jumps land on the wheels.
                Vector3 level = Vector3.Cross(up, Vector3.up);
                body.AddTorque(level * (body.mass * 2.2f), ForceMode.Force);
            }

            // Upside down and stuck: put it back on its wheels.
            stuckTime = Vector3.Dot(up, Vector3.up) < 0.3f && velocity.magnitude < 2f ? stuckTime + dt : 0f;
            if (stuckTime > 2.5f)
            {
                stuckTime = 0f;
                transform.SetPositionAndRotation(transform.position + Vector3.up * 1.2f, Quaternion.Euler(0f, transform.eulerAngles.y, 0f));
                body.SetVelocity(Vector3.zero);
                body.angularVelocity = Vector3.zero;
            }
        }

        void Update()
        {
            float speed = ForwardSpeed;
            foreach (Wheel w in wheels)
            {
                if (body.isKinematic)
                {
                    w.spin += speed / w.radius * Mathf.Rad2Deg * Time.deltaTime;
                    w.compression = travel - (w.mount.y - w.hub.y);
                }
                w.spin = Mathf.Repeat(w.spin, 360f);
                Vector3 hub = w.mount - Vector3.up * (travel - w.compression);
                w.visual.localPosition = Vector3.Lerp(w.visual.localPosition, hub, 0.6f);
                Quaternion steer = Quaternion.AngleAxis(w.front ? steerAngle : 0f, Vector3.up);
                w.visual.localRotation = steer * Quaternion.AngleAxis(w.spin, Vector3.right) * w.rest;
            }

            bool dark = DayNight.Darkness > 0.35f || (PlayerDriven && DayNight.Darkness > 0.15f);
            SetLights(dark, brakeLights);

            if (PlayerDriven && engine)
            {
                // Five gears: the note climbs through each one and drops at the change.
                float fraction = Mathf.Clamp01(Mathf.Abs(speed) / topSpeed);
                float gear = Mathf.Min(fraction * 5f, 4.99f);
                float rev = Mathf.Lerp(0.35f, 1f, gear - Mathf.Floor(gear)) * Mathf.Lerp(0.75f, 1f, gear / 5f);
                float load = Mathf.Abs(throttle);
                engine.pitch = Mathf.Lerp(engine.pitch, 0.55f + rev * 1.25f + load * 0.08f, 1f - Mathf.Exp(-10f * Time.deltaTime));
                engine.volume = (0.22f + load * 0.25f) * GameSettings.EffectsGain;
            }
        }

        void SetLights(bool on, bool brakes)
        {
            if (on == lightsOn && brakes == wasLit && block != null) return;
            lightsOn = on;
            wasLit = brakes;
            block ??= new MaterialPropertyBlock();
            Tint(headLamps, on ? new Color(9f, 8.6f, 7.6f) : Color.black);
            Tint(tailLamps, brakes ? new Color(9f, 0.25f, 0.15f) : on ? new Color(2.4f, 0.06f, 0.04f) : Color.black);
            Tint(signs, on ? new Color(4f, 2.4f, 0.4f) : new Color(0.4f, 0.24f, 0.04f));

            if (on && PlayerDriven && beams == null) beams = MakeBeams();
            if (beams != null) foreach (Light beam in beams) beam.enabled = on && PlayerDriven;
        }

        void Tint(Renderer[] renderers, Color emission)
        {
            foreach (Renderer r in renderers)
            {
                r.GetPropertyBlock(block);
                block.SetColor(EmissionId, emission);
                r.SetPropertyBlock(block);
            }
        }

        Light[] MakeBeams()
        {
            var made = new Light[2];
            for (int i = 0; i < 2; i++)
            {
                var beam = new GameObject("Headlight").AddComponent<Light>();
                beam.transform.SetParent(transform, false);
                beam.transform.localPosition = new Vector3((i == 0 ? -1f : 1f) * (halfWidth - 0.3f), 0.72f, halfLength - 0.1f);
                beam.transform.localRotation = Quaternion.Euler(7f, 0f, 0f);
                beam.type = LightType.Spot;
                beam.spotAngle = 70f;
                beam.innerSpotAngle = 30f;
                beam.range = 38f;
                beam.intensity = 26f;
                beam.color = new Color(1f, 0.95f, 0.86f);
                beam.shadows = i == 0 ? LightShadows.Soft : LightShadows.None;
                made[i] = beam;
            }
            return made;
        }

        void EnsureSound()
        {
            if (engine) return;
            engineClip ??= Synth.Engine();
            hornClip ??= Synth.Horn();
            engine = gameObject.AddComponent<AudioSource>();
            engine.clip = engineClip;
            engine.loop = true;
            engine.spatialBlend = 0.6f;
            engine.playOnAwake = false;
            horn = gameObject.AddComponent<AudioSource>();
            horn.clip = hornClip;
            horn.loop = true;
            horn.spatialBlend = 0.7f;
            horn.volume = 0.6f * GameSettings.EffectsGain;
            if (PlayerDriven) engine.Play();
        }

        void OnEnable()
        {
            if (PlayerDriven && engine) engine.Play();
        }

        void OnCollisionEnter(Collision hit)
        {
            // A knock from the player's car takes a traffic or parked car out of the flow and hands it to physics.
            if (!body.isKinematic || hit.relativeVelocity.magnitude < 2.5f) return;
            if (hit.rigidbody && hit.rigidbody.TryGetComponent(out VehicleController other) && !other.InTraffic)
            {
                SetTraffic(false);
                SendMessage("OnStruck", SendMessageOptions.DontRequireReceiver);
            }
        }
    }
}
