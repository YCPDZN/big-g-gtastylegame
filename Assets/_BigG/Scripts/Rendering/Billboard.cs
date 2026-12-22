using UnityEngine;

namespace BigG
{
    /// <summary>Turns a sprite quad to face the main camera.</summary>
    public sealed class Billboard : MonoBehaviour
    {
        void LateUpdate()
        {
            Camera view = Camera.main;
            if (view) transform.rotation = view.transform.rotation;
        }
    }
}
