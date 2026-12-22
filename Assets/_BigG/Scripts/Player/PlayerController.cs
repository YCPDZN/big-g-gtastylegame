using UnityEngine;

namespace BigG
{
    /// <summary>
    /// Big G on foot (walk, run, sprint, jump) and at the wheel of whatever car he's climbed into.
    /// Moves relative to the camera, and keeps his feet in step with the ground.
    /// </summary>
    [RequireComponent(typeof(CharacterController))]
    [DefaultExecutionOrder(-10)]
    public sealed class PlayerController : MonoBehaviour
    {
        static readonly int SpeedId = Animator.StringToHash("Speed");
        static readonly int CadenceId = Animator.StringToHash("Cadence");
        static readonly int GroundedId = Animator.StringToHash("Grounded");
        static readonly int JumpId = Animator.StringToHash("Jump");
        static readonly int DrivingId = Animator.StringToHash("Driving");

        [SerializeField] Animator animator;
        [SerializeField] Transform view;
        [Header("Speed (metres per second). The animations were made for these, so change both together.")]
        [SerializeField] float walkSpeed = 1.5f;
        [SerializeField] float runSpeed = 4.8f;
        [SerializeField] float sprintSpeed = 7f;
        [Header("Feel")]
        [SerializeField] float acceleration = 9f;
        [SerializeField] float braking = 14f;
        [SerializeField] float turnTime = 0.11f;
        [SerializeField] float gravity = 20f;
        [SerializeField] float jumpHeight = 0.75f;
        [SerializeField] float sprintAfter = 0.9f;
        [Header("Cars")]
        [SerializeField] LayerMask vehicles;
        [SerializeField] LayerMask solid = 1;
        [SerializeField] float reach = 3.2f;

        CharacterController body;
        float speed, fall, turnVelocity, airTime, runHeld, lookTimer;
        Vector3 start;
        Quaternion startFacing;

        public PlayerInput Input { get; private set; }
        public float Speed => Vehicle ? Mathf.Abs(Vehicle.ForwardSpeed) : speed;
        public float RunSpeed => runSpeed;
        public bool Grounded => Vehicle || airTime < 0.2f;
        public VehicleController Vehicle { get; private set; }
        public VehicleController Nearby { get; private set; }
        public Vector3 Position => Vehicle ? Vehicle.transform.position : transform.position;
        public Animator Animator => animator;
        /// <summary>Where he last had his feet on the ground: somewhere safe to come back to.</summary>
        public Vector3 Footing { get; private set; }

        public void Configure(Animator characterAnimator, Transform cameraTransform, LayerMask vehicleLayers, LayerMask solidLayers)
        {
            animator = characterAnimator;
            view = cameraTransform;
            vehicles = vehicleLayers;
            solid = solidLayers;
        }

        void Awake()
        {
            body = GetComponent<CharacterController>();
            start = Footing = transform.position;
            startFacing = transform.rotation;
        }

        void OnEnable() => Input = new PlayerInput();
        void OnDisable() => Input.Dispose();

        void Update()
        {
            if (Time.deltaTime <= 0f) return;   // paused

            if (Input.InteractPressed)
            {
                if (Vehicle) GetOut();
                else if (Nearby) GetIn(Nearby);
            }

            if (Vehicle) AtTheWheel();
            else OnFoot();

            if (Position.y < -6f) Rescue();
        }

        void OnFoot()
        {
            float dt = Time.deltaTime;
            Vector2 stick = Input.Move;
            float push = stick.magnitude;

            // Hold run to run; keep holding with the stick right over and he digs in and sprints.
            runHeld = Input.Run && push > 0.85f ? runHeld + dt : 0f;
            float fast = runHeld > sprintAfter ? sprintSpeed : runSpeed;
            float target = push < 0.05f ? 0f : Input.Run ? fast * push : walkSpeed * Mathf.Max(push, 0.6f);
            bool grounded = body.isGrounded;
            airTime = grounded ? 0f : airTime + dt;
            if (grounded) Footing = transform.position;
            float grip = airTime > 0.2f ? 0.25f : 1f;   // little say over where he goes once he's in the air
            speed = Mathf.MoveTowards(speed, target, (target > speed ? acceleration : braking) * grip * dt);

            if (push >= 0.05f)
            {
                Vector3 wish = Quaternion.Euler(0f, view.eulerAngles.y, 0f) * new Vector3(stick.x, 0f, stick.y);
                float heading = Mathf.Atan2(wish.x, wish.z) * Mathf.Rad2Deg;
                float turned = Mathf.SmoothDampAngle(transform.eulerAngles.y, heading, ref turnVelocity, turnTime / grip);
                transform.rotation = Quaternion.Euler(0f, turned, 0f);
            }
            else turnVelocity = 0f;

            if (Input.JumpPressed && airTime < 0.15f)
            {
                fall = Mathf.Sqrt(2f * gravity * jumpHeight);
                airTime = 0.2f;   // no second jump off the same patch of ground
                animator.SetTrigger(JumpId);
            }
            else fall = grounded && fall < 0f ? -2f : fall - gravity * dt;

            Vector3 before = transform.position;
            body.Move((transform.forward * speed + Vector3.up * fall) * dt);

            // Use the distance he really covered, so he doesn't moonwalk into walls.
            Vector3 moved = transform.position - before;
            moved.y = 0f;
            float actual = moved.magnitude / dt;
            if (actual < speed) speed = Mathf.Max(actual, speed - 30f * dt);

            animator.SetFloat(SpeedId, speed);
            animator.SetFloat(CadenceId, speed < walkSpeed ? Mathf.Clamp(speed / walkSpeed, 0.55f, 1f) : 1f);
            animator.SetBool(GroundedId, Grounded);

            lookTimer -= dt;
            if (lookTimer <= 0f)
            {
                lookTimer = 0.15f;
                Nearby = FindCar();
            }
        }

        void AtTheWheel()
        {
            Vehicle.Drive(Input.Pedals, Input.Move.x, Input.Handbrake);
            Vehicle.Horn(Input.Horn);
            animator.SetFloat(SpeedId, 0f);
        }

        VehicleController FindCar()
        {
            VehicleController best = null;
            float nearest = reach * reach;
            foreach (Collider c in Physics.OverlapSphere(transform.position + Vector3.up, reach, vehicles, QueryTriggerInteraction.Ignore))
            {
                if (!c.attachedRigidbody || !c.attachedRigidbody.TryGetComponent(out VehicleController car)) continue;
                if (Vector3.Dot(car.transform.up, Vector3.up) < 0.5f) continue;   // on its roof
                float d = (car.transform.position - transform.position).sqrMagnitude;
                if (d < nearest)
                {
                    nearest = d;
                    best = car;
                }
            }
            return best;
        }

        public void GetIn(VehicleController car)
        {
            Vehicle = car;
            Nearby = null;
            body.enabled = false;
            speed = fall = 0f;
            transform.SetParent(car.Seat, false);
            transform.localPosition = Vector3.zero;
            transform.localRotation = Quaternion.identity;
            car.SetPlayerDriven(true);
            animator.SetBool(DrivingId, true);
            animator.SetFloat(SpeedId, 0f);
        }

        void GetOut()
        {
            VehicleController car = Vehicle;
            Transform frame = car.transform;
            float across = car.HalfWidth + 0.6f;
            float z = frame.InverseTransformPoint(car.Seat.position).z;
            // The driver's door is on the right: this is London, they drive on the left.
            Vector3[] doors = { new Vector3(across, 0.1f, z), new Vector3(-across, 0.1f, z), new Vector3(0f, 0.1f, car.HalfLength + 1f) };
            Vector3 exit = frame.position + Vector3.up * 2.4f;
            foreach (Vector3 door in doors)
            {
                Vector3 at = frame.TransformPoint(door);
                at.y = Mathf.Max(at.y, frame.position.y) + 0.05f;
                if (!Physics.CheckCapsule(at + Vector3.up * 0.35f, at + Vector3.up * 1.5f, 0.3f, solid | vehicles, QueryTriggerInteraction.Ignore))
                {
                    exit = at;
                    break;
                }
            }
            transform.SetParent(null, true);
            transform.SetPositionAndRotation(exit, Quaternion.Euler(0f, frame.eulerAngles.y, 0f));
            Vehicle = null;
            car.SetPlayerDriven(false);
            body.enabled = true;
            airTime = 0f;
            animator.SetBool(DrivingId, false);
            Physics.SyncTransforms();
        }

        /// <summary>Fell in the river: fished out and put back on the nearest pavement.</summary>
        void Rescue()
        {
            if (Vehicle) GetOut();
            Vector3 safe = start;
            Quaternion facing = startFacing;
            if (City.Instance)
            {
                CityData data = City.Instance.Data;
                safe = data.WalkNodes[data.NearestWalkNode(transform.position)] + Vector3.up * 0.2f;
                facing = transform.rotation;
            }
            Stand(safe, facing);
        }

        /// <summary>Puts him somewhere, for a saved game.</summary>
        public void Place(Vector3 at, float heading) => Stand(at + Vector3.up * 0.1f, Quaternion.Euler(0f, heading, 0f));

        void Stand(Vector3 at, Quaternion facing)
        {
            body.enabled = false;
            transform.SetPositionAndRotation(at, facing);
            body.enabled = true;
            fall = speed = 0f;
            Footing = at;
            Physics.SyncTransforms();
        }
    }
}
