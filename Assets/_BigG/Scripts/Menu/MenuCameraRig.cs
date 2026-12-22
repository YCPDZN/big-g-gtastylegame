using System;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace BigG
{
    public enum MenuShot { Title, Main, Panel, Citizen }

    /// <summary>
    /// Moves the menu camera between framed shots, with a little handheld drift and mouse parallax on top.
    /// Tweak the shots in the Inspector; they update live in Play mode.
    /// </summary>
    [RequireComponent(typeof(Camera))]
    public sealed class MenuCameraRig : MonoBehaviour
    {
        [Serializable]
        public struct Shot
        {
            public Vector3 position;
            public Vector3 lookAt;
            [Tooltip("Lens on a 36 mm wide sensor")] public float focalLength;
        }

        [SerializeField] Shot title;
        [SerializeField] Shot main;
        [SerializeField] Shot panel;
        [Tooltip("Head to toe, for the Citizens pages.")]
        [SerializeField] Shot citizen = new Shot { position = new Vector3(1.0f, 1.25f, 5.3f), lookAt = new Vector3(1.05f, 0.93f, 0f), focalLength = 50f };
        [SerializeField] Transform focus;
        [SerializeField] Volume volume;
        [SerializeField] float blendTime = 1.1f;
        [SerializeField] float drift = 0.018f;
        [SerializeField] float parallax = 0.05f;

        Camera view;
        DepthOfField depthOfField;
        MenuShot current;
        Vector3 position, lookAt, positionVelocity, lookVelocity;
        float focal, focalVelocity;
        Vector2 pointer, pointerVelocity;

        public void Configure(Shot titleShot, Shot mainShot, Shot panelShot, Transform focusTarget, Volume postVolume)
        {
            title = titleShot;
            main = mainShot;
            panel = panelShot;
            focus = focusTarget;
            volume = postVolume;
        }

        public void Show(MenuShot shot) => current = shot;

        Shot Target => current switch { MenuShot.Title => title, MenuShot.Main => main, MenuShot.Citizen => citizen, _ => panel };

        void Awake()
        {
            view = GetComponent<Camera>();
            if (volume) volume.profile.TryGet(out depthOfField);
            position = title.position;
            lookAt = title.lookAt;
            focal = title.focalLength;
        }

        void LateUpdate()
        {
            Shot target = Target;
            position = Vector3.SmoothDamp(position, target.position, ref positionVelocity, blendTime);
            lookAt = Vector3.SmoothDamp(lookAt, target.lookAt, ref lookVelocity, blendTime);
            focal = Mathf.SmoothDamp(focal, target.focalLength, ref focalVelocity, blendTime);

            float t = Time.time * 0.22f;
            Vector3 sway = new Vector3(Mathf.PerlinNoise(t, 0.3f) - 0.5f, Mathf.PerlinNoise(1.7f, t) - 0.5f, 0f) * (2f * drift);

            Vector2 aim = Vector2.zero;
            if (Mouse.current != null && Application.isFocused)
            {
                Vector2 mouse = Mouse.current.position.ReadValue();
                aim = new Vector2(mouse.x / Mathf.Max(1, Screen.width) - 0.5f, mouse.y / Mathf.Max(1, Screen.height) - 0.5f);
                aim = Vector2.ClampMagnitude(aim, 0.75f);
            }
            pointer = Vector2.SmoothDamp(pointer, aim, ref pointerVelocity, 0.6f);

            Quaternion facing = Quaternion.LookRotation(lookAt - position);
            transform.position = position + facing * (sway + new Vector3(pointer.x, pointer.y * 0.5f, 0f) * (2f * parallax));
            transform.rotation = Quaternion.LookRotation(lookAt + facing * (sway * 0.4f) - transform.position);

            // Hold the 16:9 width on narrower screens so Big G never slides out of frame.
            float height = 36f / Mathf.Min(view.aspect, 16f / 9f);
            view.fieldOfView = 2f * Mathf.Atan(height * 0.5f / focal) * Mathf.Rad2Deg;

            if (depthOfField != null && focus)
                depthOfField.focusDistance.value = Mathf.Max(0.3f, Vector3.Dot(focus.position - transform.position, transform.forward));
        }
    }
}
