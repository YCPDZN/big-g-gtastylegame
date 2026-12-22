using UnityEngine;

namespace BigG
{
    /// <summary>
    /// A Lundoner out for a walk along the pavements. Runs from cars driven at them, and gets knocked
    /// flat (and back up, grumbling) by one that doesn't stop.
    /// </summary>
    public sealed class Pedestrian : MonoBehaviour
    {
        static readonly int SpeedId = Animator.StringToHash("Speed");
        static readonly int CadenceId = Animator.StringToHash("Cadence");
        static readonly int GroundedId = Animator.StringToHash("Grounded");

        [SerializeField] Animator animator;
        [SerializeField] Transform model;

        CityData data;
        int from, to;
        float pace, speed, side, downTime, scared, groundY;
        Vector3 knock;
        int frame;

        public bool Done { get; set; }

        public void Configure(Animator characterAnimator, Transform body)
        {
            animator = characterAnimator;
            model = body;
        }

        public void Begin(CityData city, int node)
        {
            data = city;
            from = node;
            to = NextFrom(node, -1);
            pace = Random.Range(1.15f, 1.6f);
            side = Random.Range(-0.9f, 0.9f);
            transform.position = Target(from);
            groundY = transform.position.y;
            frame = Random.Range(0, 8);
            animator.SetBool(GroundedId, true);
        }

        void Update()
        {
            float dt = Time.deltaTime;
            if (dt <= 0f || data == null) return;

            if (downTime > 0f)
            {
                downTime -= dt;
                transform.position += knock * dt;
                knock = Vector3.Lerp(knock, Vector3.zero, 4f * dt);
                float lie = downTime > 1.2f ? 1f : downTime / 1.2f;
                model.localRotation = Quaternion.Slerp(model.localRotation, Quaternion.Euler(-82f * lie, 0f, 0f), 12f * dt);
                if (downTime <= 1.2f) animator.SetBool(GroundedId, true);
                if (downTime <= 0f) model.localRotation = Quaternion.identity;
                return;
            }

            // Cars coming at them fast: run.
            PlayerController player = City.Instance ? City.Instance.Player : null;
            if (player && player.Vehicle && player.Vehicle.Velocity.sqrMagnitude > 30f &&
                (player.Vehicle.transform.position - transform.position).sqrMagnitude < 100f) scared = 3.5f;
            scared -= dt;
            float wanted = scared > 0f ? 4.8f : pace;
            speed = Mathf.MoveTowards(speed, wanted, 4f * dt);

            Vector3 goal = Target(to);
            Vector3 step = goal - transform.position;
            step.y = 0f;
            if (step.magnitude < 0.5f)
            {
                int was = from;
                from = to;
                to = NextFrom(to, was);
                return;
            }
            Vector3 heading = step.normalized;
            transform.rotation = Quaternion.Slerp(transform.rotation, Quaternion.LookRotation(heading), 6f * dt);
            Vector3 at = transform.position + transform.forward * (speed * dt);

            // Keep their feet on whatever's underneath (kerbs, the park, the odd slope).
            if (++frame % 6 == 0 && Physics.Raycast(at + Vector3.up * 1.2f, Vector3.down, out RaycastHit hit, 3f, 1, QueryTriggerInteraction.Ignore))
                groundY = hit.point.y;
            at.y = Mathf.Lerp(at.y, groundY, 10f * dt);
            transform.position = at;

            animator.SetFloat(SpeedId, speed);
            animator.SetFloat(CadenceId, speed < 1.5f ? Mathf.Clamp(speed / 1.5f, 0.6f, 1f) : 1f);
        }

        Vector3 Target(int node)
        {
            Vector3 p = data.WalkNodes[node];
            Vector3 other = data.WalkNodes[node == to ? from : to];
            Vector3 along = p - other;
            along.y = 0f;
            Vector3 across = along.sqrMagnitude > 0.01f ? Vector3.Cross(Vector3.up, along.normalized) : Vector3.zero;
            return p + across * side;
        }

        int NextFrom(int node, int previous)
        {
            int[] links = data.WalkLinks[node];
            if (links.Length == 0) return node;
            if (links.Length == 1) return links[0];
            int pick;
            do pick = links[Random.Range(0, links.Length)]; while (pick == previous);
            return pick;
        }

        void OnTriggerEnter(Collider other)
        {
            if (downTime > 0f || !other.attachedRigidbody) return;
            if (!other.attachedRigidbody.TryGetComponent(out VehicleController car)) return;
            Vector3 v = car.Velocity;
            if (v.magnitude < 3.5f) return;
            downTime = 4f;
            knock = Vector3.ClampMagnitude(v * 0.6f, 7f) + Vector3.up * 0f;
            transform.rotation = Quaternion.LookRotation(-new Vector3(v.x, 0f, v.z));
            animator.SetBool(GroundedId, false);   // the fall pose, laid flat
            speed = 0f;
            animator.SetFloat(SpeedId, 0f);
        }
    }
}
