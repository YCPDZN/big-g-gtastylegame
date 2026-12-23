using UnityEngine;
using UnityEngine.Rendering.Universal;

namespace BigG
{
    /// <summary>
    /// Draws the backdrop as seen in the water. A second camera sits below the surface, mirrored from the
    /// main one, and renders before it. The water shader reads the result as _BigGReflection.
    /// </summary>
    [RequireComponent(typeof(Camera))]
    [DefaultExecutionOrder(100)]
    public sealed class HarbourReflection : MonoBehaviour
    {
        static readonly int ReflectionId = Shader.PropertyToID("_BigGReflection");

        [SerializeField] Camera source;
        [SerializeField] float waterHeight = -2.2f;
        [SerializeField, Range(0.2f, 1f)] float resolution = 0.5f;
        [Tooltip("Only bother within this distance of the area. A size of zero means always.")]
        [SerializeField] Bounds area;
        [SerializeField] float within = 260f;
        [Tooltip("Points along the banks of a river that winds. Used instead of the area if there are any.")]
        [SerializeField] Vector2[] banks = System.Array.Empty<Vector2>();

        Camera mirror;
        RenderTexture target;

        public void Configure(Camera sourceCamera, float height)
        {
            source = sourceCamera;
            waterHeight = height;
        }

        /// <summary>Limits the reflection to when the camera is near the river: it means drawing the banks twice.</summary>
        public void OnlyNear(Bounds water, float distance)
        {
            area = water;
            within = distance;
        }

        public void OnlyNear(Vector2[] river, float distance)
        {
            banks = river;
            within = distance;
        }

        bool Near(Vector3 at)
        {
            if (banks.Length == 0) return area.size == Vector3.zero || area.SqrDistance(at) < within * within;
            foreach (Vector2 p in banks) if ((p.x - at.x) * (p.x - at.x) + (p.y - at.z) * (p.y - at.z) < within * within) return true;
            return false;
        }

        void OnEnable()
        {
            mirror = GetComponent<Camera>();
            mirror.depth = source ? source.depth - 1 : -10;
            var data = mirror.GetUniversalAdditionalCameraData();
            data.renderPostProcessing = false;
            data.renderShadows = false;
            data.requiresColorOption = CameraOverrideOption.Off;
            data.requiresDepthOption = CameraOverrideOption.Off;
        }

        void LateUpdate()
        {
            if (!source) return;
            bool near = Near(source.transform.position);
            if (mirror.enabled != near) mirror.enabled = near;
            if (!near) return;
            int width = Mathf.Max(64, Mathf.RoundToInt(source.pixelWidth * resolution));
            int height = Mathf.Max(64, Mathf.RoundToInt(source.pixelHeight * resolution));
            if (!target || target.width != width || target.height != height)
            {
                Release();
                target = new RenderTexture(width, height, 24, RenderTextureFormat.DefaultHDR) { name = "Harbour Reflection" };
                mirror.targetTexture = target;
                Shader.SetGlobalTexture(ReflectionId, target);
            }

            Vector3 position = source.transform.position;
            position.y = 2f * waterHeight - position.y;
            // Flipping "up" keeps the camera a proper rotation, so winding stays correct. The image comes out
            // upside down and the water shader flips it back.
            transform.SetPositionAndRotation(position, Quaternion.LookRotation(Mirror(source.transform.forward), -Mirror(source.transform.up)));
            mirror.fieldOfView = source.fieldOfView;
            mirror.aspect = source.aspect;
        }

        static Vector3 Mirror(Vector3 v) => new Vector3(v.x, -v.y, v.z);

        void OnDisable() => Release();

        void Release()
        {
            if (!target) return;
            if (mirror) mirror.targetTexture = null;
            target.Release();
            Destroy(target);
            target = null;
        }
    }
}
