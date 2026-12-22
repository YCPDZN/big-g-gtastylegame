using UnityEngine;

namespace BigG
{
    /// <summary>Rigidbody names that changed in Unity 6, so the scripts build on either side of the rename.</summary>
    public static class Compat
    {
#if UNITY_6000_0_OR_NEWER
        public static Vector3 Velocity(this Rigidbody body) => body.linearVelocity;
        public static void SetVelocity(this Rigidbody body, Vector3 velocity) => body.linearVelocity = velocity;
        public static void SetDrag(this Rigidbody body, float drag, float angular)
        {
            body.linearDamping = drag;
            body.angularDamping = angular;
        }
#else
        public static Vector3 Velocity(this Rigidbody body) => body.velocity;
        public static void SetVelocity(this Rigidbody body, Vector3 velocity) => body.velocity = velocity;
        public static void SetDrag(this Rigidbody body, float drag, float angular)
        {
            body.drag = drag;
            body.angularDrag = angular;
        }
#endif
    }
}
