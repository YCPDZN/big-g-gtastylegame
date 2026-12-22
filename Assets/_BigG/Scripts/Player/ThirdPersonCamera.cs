using UnityEngine;

namespace BigG
{
    /// <summary>Over-the-shoulder orbit camera. Mouse or right stick looks around; walls push it closer.</summary>
    [RequireComponent(typeof(Camera))]
    [DefaultExecutionOrder(50)]
    public sealed class ThirdPersonCamera : MonoBehaviour
    {
        [SerializeField] PlayerController player;
        [SerializeField] LayerMask solid = ~0;
        [SerializeField] float distance = 3.3f;
        [SerializeField] float runDistance = 3.9f;
        [SerializeField] float height = 1.52f;
        [SerializeField] float shoulder = 0.42f;
        [SerializeField] float mouseSensitivity = 0.11f;
        [SerializeField] float stickSensitivity = 170f;
        [SerializeField] Vector2 pitchLimits = new Vector2(-32f, 62f);
        [SerializeField] float fieldOfView = 50f;
        [SerializeField] float runFieldOfView = 57f;

        Camera view;
        Vector3 pivot, pivotVelocity;
        float yaw, pitch = 7f, reach, idleLook;

        bool aimed;

        public float Yaw => yaw;
        public float Pitch => pitch;

        /// <summary>Points it somewhere in particular, for a saved game. Can be called before it starts.</summary>
        public void Look(float toYaw, float toPitch)
        {
            yaw = toYaw;
            pitch = Mathf.Clamp(toPitch, pitchLimits.x, pitchLimits.y);
            aimed = true;
        }

        public void Configure(PlayerController target, LayerMask solidLayers)
        {
            player = target;
            solid = solidLayers;
        }

        void Start()
        {
            view = GetComponent<Camera>();
            if (!aimed) yaw = player.transform.eulerAngles.y;
            pivot = player.Position + Vector3.up * height;
            reach = distance;
        }

        void LateUpdate()
        {
            float dt = Time.deltaTime;
            if (dt <= 0f) return;   // paused

            VehicleController car = player.Vehicle;
            Vector2 look = player.Input.MouseDelta * mouseSensitivity + player.Input.LookStick * (stickSensitivity * dt);
            yaw += look.x;
            pitch = Mathf.Clamp(pitch - look.y, pitchLimits.x, pitchLimits.y);
            idleLook = look.sqrMagnitude > 0.0001f ? 0f : idleLook + dt;

            float hurry, back, up, side;
            Vector3 target;
            if (car)
            {
                // At the wheel: further back and higher, swinging round behind the car once you stop looking about.
                float carSpeed = car.Velocity.magnitude;
                hurry = Mathf.Clamp01(carSpeed / 30f);
                back = car.HalfLength + 3.6f + hurry * 1.2f;
                up = 1.7f + Mathf.Max(0f, car.HalfLength - 3f) * 0.6f;   // see over a bus
                side = 0f;
                target = car.transform.position;
                if (idleLook > 0.9f && carSpeed > 1.5f)
                {
                    float heading = car.ForwardSpeed < -1f ? car.transform.eulerAngles.y : Mathf.Atan2(car.Velocity.x, car.Velocity.z) * Mathf.Rad2Deg;
                    yaw += Mathf.DeltaAngle(yaw, heading) * (1f - Mathf.Exp(-2.5f * dt));
                    pitch += (9f - pitch) * (1f - Mathf.Exp(-2f * dt));
                }
            }
            else
            {
                hurry = Mathf.Clamp01(player.Speed / player.RunSpeed);
                back = Mathf.Lerp(distance, runDistance, hurry);
                up = height;
                side = shoulder;
                target = player.transform.position;
                // Leave the camera alone for a moment while running and it drifts back behind him.
                if (idleLook > 1.6f && player.Speed > 0.5f)
                {
                    float off = Mathf.DeltaAngle(yaw, player.transform.eulerAngles.y);
                    if (Mathf.Abs(off) < 130f) yaw += off * (1f - Mathf.Exp(-(0.5f + hurry) * dt));
                }
            }

            pivot = Vector3.SmoothDamp(pivot, target + Vector3.up * up, ref pivotVelocity, car ? 0.03f : 0.06f);
            Quaternion facing = Quaternion.Euler(pitch, yaw, 0f);
            Vector3 centre = pivot + facing * Vector3.right * Clear(pivot, facing * Vector3.right, side);

            float wanted = Clear(centre, facing * Vector3.back, back);
            reach = wanted < reach ? wanted : Mathf.Lerp(reach, wanted, 1f - Mathf.Exp(-5f * dt));   // in fast, out slowly

            transform.SetPositionAndRotation(centre + facing * Vector3.back * reach, facing);
            float fov = car ? Mathf.Lerp(56f, 70f, hurry) : Mathf.Lerp(fieldOfView, runFieldOfView, hurry * hurry);
            view.fieldOfView = Mathf.Lerp(view.fieldOfView, fov, 1f - Mathf.Exp(-4f * dt));
        }

        float Clear(Vector3 from, Vector3 direction, float length) =>
            Physics.SphereCast(from, 0.2f, direction, out RaycastHit hit, length, solid, QueryTriggerInteraction.Ignore) ? hit.distance : length;
    }
}
