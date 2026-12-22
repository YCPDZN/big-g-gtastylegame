using UnityEngine;

namespace BigG
{
    /// <summary>
    /// Runs after the animation each frame and fits it to the world: plants each foot on the ground under it
    /// (kerbs, steps, slopes) with two-bone leg IK, drops the hips to reach the lower foot, leans the body
    /// into turns, and turns his head towards wherever the camera is looking.
    /// </summary>
    [DefaultExecutionOrder(200)]
    public sealed class ProceduralRig : MonoBehaviour
    {
        [SerializeField] PlayerController player;
        [SerializeField] Transform root;
        [SerializeField] Transform hips, spine, neck, head;
        [SerializeField] Transform leftThigh, leftKnee, leftFoot, rightThigh, rightKnee, rightFoot;
        [SerializeField] LayerMask ground = 1;
        [SerializeField] float maxReach = 0.42f;

        Camera view;
        float weight, pelvis, lean, lastYaw, look, ankleHeight = -1f;
        float leftOffset, rightOffset;

        public void Configure(PlayerController controller, Transform characterRoot, Transform[] bones, LayerMask groundLayers)
        {
            player = controller;
            root = characterRoot;
            hips = bones[0]; spine = bones[1]; neck = bones[2]; head = bones[3];
            leftThigh = bones[4]; leftKnee = bones[5]; leftFoot = bones[6];
            rightThigh = bones[7]; rightKnee = bones[8]; rightFoot = bones[9];
            ground = groundLayers;
        }

        void LateUpdate()
        {
            float dt = Time.deltaTime;
            if (dt <= 0f || !hips) return;
            if (ankleHeight < 0f) ankleHeight = Mathf.Max(0.04f, Mathf.Min(leftFoot.position.y, rightFoot.position.y) - root.position.y);
            view = view ? view : Camera.main;

            bool onFoot = !player.Vehicle && player.Grounded;
            weight = Mathf.MoveTowards(weight, onFoot ? 1f : 0f, dt * 6f);
            Vector3 up = Vector3.up;

            // Lean into turns, more the faster he goes.
            float yaw = root.eulerAngles.y;
            float yawRate = Mathf.DeltaAngle(lastYaw, yaw) / dt;
            lastYaw = yaw;
            float leanTarget = player.Vehicle ? 0f : Mathf.Clamp(-yawRate * player.Speed * 0.0045f, -13f, 13f);
            lean = Mathf.Lerp(lean, leanTarget, 1f - Mathf.Exp(-8f * dt));
            spine.rotation = Quaternion.AngleAxis(lean, root.forward) * spine.rotation;

            if (weight > 0f) FitFeet(dt, up);
            else pelvis = leftOffset = rightOffset = 0f;

            LookAround(dt);
        }

        void FitFeet(float dt, Vector3 up)
        {
            Vector3 leftAnkle = leftFoot.position, rightAnkle = rightFoot.position;
            float leftGround = GroundUnder(leftAnkle, out Vector3 leftNormal);
            float rightGround = GroundUnder(rightAnkle, out Vector3 rightNormal);
            float blend = 1f - Mathf.Exp(-14f * dt);
            leftOffset = Mathf.Lerp(leftOffset, leftGround, blend);
            rightOffset = Mathf.Lerp(rightOffset, rightGround, blend);

            // Hips come down so the lower foot can reach; they never go up (the controller already stands on the higher ground).
            float drop = Mathf.Min(0f, Mathf.Min(leftOffset, rightOffset));
            pelvis = Mathf.Lerp(pelvis, drop, blend);
            hips.position += up * (pelvis * weight);

            Leg(leftThigh, leftKnee, leftFoot, leftAnkle + up * (leftOffset * weight), leftNormal, Planted(leftAnkle));
            Leg(rightThigh, rightKnee, rightFoot, rightAnkle + up * (rightOffset * weight), rightNormal, Planted(rightAnkle));
        }

        /// <summary>How far the ground under a foot sits above (+) or below (-) the ground under the character.</summary>
        float GroundUnder(Vector3 ankle, out Vector3 normal)
        {
            normal = Vector3.up;
            Vector3 from = new Vector3(ankle.x, root.position.y + maxReach + 0.3f, ankle.z);
            if (!Physics.SphereCast(from, 0.06f, Vector3.down, out RaycastHit hit, maxReach * 2f + 0.3f, ground, QueryTriggerInteraction.Ignore)) return 0f;
            normal = hit.normal;
            return Mathf.Clamp(hit.point.y - root.position.y, -maxReach, maxReach);
        }

        float Planted(Vector3 ankle) => 1f - Mathf.Clamp01((ankle.y - root.position.y - ankleHeight) / 0.18f);

        void Leg(Transform thigh, Transform knee, Transform foot, Vector3 target, Vector3 normal, float planted)
        {
            Quaternion footRotation = foot.rotation;
            TwoBone(thigh, knee, foot, target, root.forward);
            Quaternion tilt = Quaternion.FromToRotation(Vector3.up, normal);
            foot.rotation = Quaternion.Slerp(footRotation, tilt * footRotation, planted * weight);
        }

        /// <summary>Bends a hip-knee-ankle chain so the ankle reaches the target, keeping the knee in the plane it already bends in.</summary>
        static void TwoBone(Transform a, Transform b, Transform c, Vector3 target, Vector3 forward)
        {
            Vector3 pa = a.position, pb = b.position, pc = c.position;
            float upper = (pb - pa).magnitude, lower = (pc - pb).magnitude;
            float want = Mathf.Clamp((target - pa).magnitude, Mathf.Abs(upper - lower) + 0.01f, (upper + lower) * 0.999f);

            float hipNow = Vector3.Angle(pc - pa, pb - pa) * Mathf.Deg2Rad;
            float kneeNow = Vector3.Angle(pa - pb, pc - pb) * Mathf.Deg2Rad;
            float hipWant = Mathf.Acos(Mathf.Clamp((lower * lower - upper * upper - want * want) / (-2f * upper * want), -1f, 1f));
            float kneeWant = Mathf.Acos(Mathf.Clamp((want * want - upper * upper - lower * lower) / (-2f * upper * lower), -1f, 1f));

            Vector3 axis = Vector3.Cross(pc - pa, pb - pa);
            if (axis.sqrMagnitude < 1e-6f) axis = Vector3.Cross(pc - pa, forward);
            axis.Normalize();
            a.rotation = Quaternion.AngleAxis((hipWant - hipNow) * Mathf.Rad2Deg, axis) * a.rotation;
            b.rotation = Quaternion.AngleAxis((kneeWant - kneeNow) * Mathf.Rad2Deg, axis) * b.rotation;
            a.rotation = Quaternion.FromToRotation(c.position - a.position, target - a.position) * a.rotation;
        }

        void LookAround(float dt)
        {
            if (!view || !neck || !head) return;
            Vector3 gaze = view.transform.forward;
            Vector3 flat = Vector3.ProjectOnPlane(gaze, Vector3.up);
            float yaw = Vector3.SignedAngle(root.forward, flat, Vector3.up);
            float pitch = Mathf.Clamp(-Mathf.Asin(Mathf.Clamp(gaze.y, -1f, 1f)) * Mathf.Rad2Deg, -25f, 30f);

            // Only when the camera looks roughly where he does, and he isn't busy sprinting or driving.
            bool keen = Mathf.Abs(yaw) < 100f && player.Speed < 5f && !player.Vehicle;
            look = Mathf.MoveTowards(look, keen ? 1f : 0f, dt * 2.5f);
            if (look <= 0f) return;
            yaw = Mathf.Clamp(yaw, -65f, 65f) * look;
            pitch *= look * 0.6f;

            Quaternion turn = Quaternion.AngleAxis(yaw * 0.4f, Vector3.up) * Quaternion.AngleAxis(pitch * 0.4f, root.right);
            neck.rotation = turn * neck.rotation;
            turn = Quaternion.AngleAxis(yaw * 0.6f, Vector3.up) * Quaternion.AngleAxis(pitch * 0.6f, root.right);
            head.rotation = turn * head.rotation;
        }
    }
}
