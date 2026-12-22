using UnityEngine;

namespace BigG
{
    /// <summary>Turns something steadily about its own z axis. The London Eye takes half an hour to go round.</summary>
    public sealed class SlowTurn : MonoBehaviour
    {
        [SerializeField] float minutesPerTurn = 30f;

        void Update() => transform.Rotate(0f, 0f, 6f / Mathf.Max(0.01f, minutesPerTurn) * Time.deltaTime, Space.Self);
    }
}
