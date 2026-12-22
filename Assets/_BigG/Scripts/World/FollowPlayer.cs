using UnityEngine;

namespace BigG
{
    /// <summary>Keeps the rain falling around the player rather than over the whole city.</summary>
    public sealed class FollowPlayer : MonoBehaviour
    {
        [SerializeField] Transform target;
        [SerializeField] float height = 6.5f;

        public void Configure(Transform player) => target = player;

        void LateUpdate() => transform.position = new Vector3(target.position.x, target.position.y + height, target.position.z);
    }
}
