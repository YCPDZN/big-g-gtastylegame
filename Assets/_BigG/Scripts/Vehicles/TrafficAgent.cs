using UnityEngine;

namespace BigG
{
    /// <summary>
    /// Drives a car along the city's lanes: keeps to the limit, slows for turns, stops at red lights and
    /// behind whatever is in front, and honks at people standing in the road.
    /// </summary>
    [RequireComponent(typeof(VehicleController))]
    public sealed class TrafficAgent : MonoBehaviour
    {
        const float Comfortable = 3.2f;   // m/s² of braking that doesn't spill the passengers' tea

        VehicleController car;
        Lane lane, next;
        float along, speed, cruise, blocked, ignoreObstacles, honkTimer, steer;
        LayerMask obstacles;
        CityData data;

        public Lane Lane => lane;
        public bool Finished { get; private set; }
        /// <summary>Buses stay on the broad streets.</summary>
        public bool WideRoadsOnly { get; set; }

        public void Begin(CityData city, Lane start, float distance, float startSpeed, LayerMask blockers)
        {
            car = GetComponent<VehicleController>();
            data = city;
            lane = start;
            along = distance;
            speed = startSpeed;
            obstacles = blockers;
            cruise = Random.Range(0.82f, 1.05f);
            next = null;
            Finished = false;
            enabled = true;
            car.SetTraffic(true);
            Vector3 at = lane.Sample(along, out Vector3 direction);
            transform.SetPositionAndRotation(at, Quaternion.LookRotation(direction));
        }

        void FixedUpdate()
        {
            if (lane == null || Finished) return;
            if (!car.InTraffic)
            {
                enabled = false;   // crashed into, or taken by the player
                return;
            }
            float dt = Time.fixedDeltaTime;
            next ??= Pick(lane);
            float remaining = lane.Length - along;

            float target = lane.SpeedLimit * cruise;
            if (next != null && next.IsTurn) target = Mathf.Min(target, Approach(next.SpeedLimit, remaining - 2f));

            // Lights: stop for red, and for amber unless it's too late to stop nicely.
            if (lane.Signal >= 0)
            {
                SignalState light = City.Signal(lane.Signal, lane.Axis);
                float stopLine = remaining - 1.5f;
                bool canStop = stopLine > speed * speed / (2f * Comfortable * 1.6f);
                if (light == SignalState.Red || (light == SignalState.Amber && canStop)) target = Mathf.Min(target, Approach(0f, stopLine));
            }

            // Whatever is ahead: other cars, the player, people crossing.
            ignoreObstacles -= dt;
            Vector3 forward = transform.forward;
            float look = 5f + speed * 1.7f;
            Vector3 nose = transform.position + Vector3.up * 0.8f + forward * (car.HalfLength + 0.4f);
            if (ignoreObstacles <= 0f &&
                Physics.BoxCast(nose, new Vector3(car.HalfWidth * 0.8f, 0.5f, 0.2f), Lookahead(forward), out RaycastHit hit,
                                transform.rotation, look, obstacles, QueryTriggerInteraction.Collide) && hit.transform.root != transform)
            {
                target = Mathf.Min(target, Approach(0f, hit.distance - 2f));
                bool person = hit.collider.GetComponentInParent<VehicleController>() == null;
                honkTimer -= dt;
                if (person && speed < 1f && honkTimer <= 0f && Random.value < 0.02f)
                {
                    honkTimer = 4f;
                    car.Horn(true);
                    Invoke(nameof(StopHorn), 0.45f);
                }
            }

            // Two cars nose to nose in a junction would wait forever: after a while, one of them goes.
            blocked = speed < 0.3f && target < 0.3f && !HeldAtLight(remaining) ? blocked + dt : 0f;
            if (blocked > 7f)
            {
                blocked = 0f;
                ignoreObstacles = 2.5f;
            }

            float before = speed;
            speed = Mathf.MoveTowards(speed, target, (target > speed ? 2.4f : 7.5f) * dt);
            along += speed * dt;
            while (along > lane.Length)
            {
                along -= lane.Length;
                if (next == null)
                {
                    Finished = true;
                    return;
                }
                lane = next;
                next = Pick(lane);
            }

            Vector3 at = lane.Sample(along, out _);
            Vector3 ahead = Ahead(along + 2.2f) - at;
            ahead.y = 0f;
            Quaternion heading = ahead.sqrMagnitude > 0.01f ? Quaternion.LookRotation(ahead) : transform.rotation;
            float turn = Mathf.DeltaAngle(transform.eulerAngles.y, heading.eulerAngles.y);
            steer = Mathf.Lerp(steer, Mathf.Clamp(turn * 3f, -35f, 35f), 0.2f);
            car.MoveTraffic(at, heading, speed, steer, speed < before - 0.02f || speed < 0.05f);
        }

        void StopHorn() => car.Horn(false);

        bool HeldAtLight(float remaining) => lane.Signal >= 0 && remaining < 30f && City.Signal(lane.Signal, lane.Axis) != SignalState.Green;

        static float Approach(float speedThere, float distance) =>
            distance <= 0f ? speedThere : Mathf.Sqrt(speedThere * speedThere + 2f * Comfortable * distance);

        Vector3 Lookahead(Vector3 forward)
        {
            Vector3 d = Ahead(along + 6f) - transform.position;
            d.y = 0f;
            return d.sqrMagnitude > 1f ? Vector3.Slerp(forward, d.normalized, 0.5f) : forward;
        }

        Vector3 Ahead(float distance)
        {
            if (distance <= lane.Length || next == null) return lane.Sample(distance, out _);
            return next.Sample(distance - lane.Length, out _);
        }

        Lane Pick(Lane from)
        {
            if (from.Next.Length == 0) return null;
            if (WideRoadsOnly)
            {
                int wide = 0;
                foreach (int n in from.Next) if (data.Lanes[n].Wide) wide++;
                if (wide > 0)
                {
                    int pick = Random.Range(0, wide);
                    foreach (int n in from.Next)
                        if (data.Lanes[n].Wide && pick-- == 0) return data.Lanes[n];
                }
            }
            return data.Lanes[from.Next[Random.Range(0, from.Next.Length)]];
        }

        void OnStruck() => enabled = false;
    }
}
