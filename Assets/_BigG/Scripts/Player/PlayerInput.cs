using System;
using UnityEngine;
using UnityEngine.InputSystem;

namespace BigG
{
    /// <summary>All the controls in one place: keyboard and mouse, or gamepad. Some keys do one thing on foot and another at the wheel.</summary>
    public sealed class PlayerInput : IDisposable
    {
        readonly InputAction move, lookMouse, lookStick, run, pause, jump, interact, talk, throttle, brake, handbrake, horn, map, clock;

        public PlayerInput()
        {
            move = new InputAction("Move");
            move.AddCompositeBinding("2DVector").With("Up", "<Keyboard>/w").With("Down", "<Keyboard>/s").With("Left", "<Keyboard>/a").With("Right", "<Keyboard>/d");
            move.AddCompositeBinding("2DVector").With("Up", "<Keyboard>/upArrow").With("Down", "<Keyboard>/downArrow").With("Left", "<Keyboard>/leftArrow").With("Right", "<Keyboard>/rightArrow");
            move.AddBinding("<Gamepad>/leftStick").WithProcessor("stickDeadzone");
            lookMouse = new InputAction("Look (mouse)", binding: "<Mouse>/delta");
            lookStick = new InputAction("Look (stick)");
            lookStick.AddBinding("<Gamepad>/rightStick").WithProcessor("stickDeadzone");
            run = Button("Run", "<Keyboard>/shift", "<Gamepad>/buttonSouth");
            pause = Button("Pause", "<Keyboard>/escape", "<Gamepad>/start");
            jump = Button("Jump", "<Keyboard>/space", "<Gamepad>/buttonWest");
            interact = Button("Get in or out", "<Keyboard>/f", "<Gamepad>/buttonNorth");
            talk = Button("Talk", "<Keyboard>/e", "<Gamepad>/dpad/up");
            throttle = Button("Accelerate", "<Gamepad>/rightTrigger");
            brake = Button("Brake", "<Gamepad>/leftTrigger");
            handbrake = Button("Handbrake", "<Keyboard>/space", "<Gamepad>/rightShoulder");
            horn = Button("Horn", "<Keyboard>/h", "<Gamepad>/leftStickPress");
            map = Button("Map", "<Keyboard>/m", "<Gamepad>/select");
            clock = Button("Skip an hour", "<Keyboard>/t");
            foreach (InputAction action in All) action.Enable();
        }

        static InputAction Button(string name, params string[] bindings)
        {
            var action = new InputAction(name, InputActionType.Button);
            foreach (string binding in bindings) action.AddBinding(binding);
            return action;
        }

        InputAction[] All => new[] { move, lookMouse, lookStick, run, pause, jump, interact, talk, throttle, brake, handbrake, horn, map, clock };

        public Vector2 Move => Vector2.ClampMagnitude(move.ReadValue<Vector2>(), 1f);
        public Vector2 MouseDelta => lookMouse.ReadValue<Vector2>();
        public Vector2 LookStick => lookStick.ReadValue<Vector2>();
        public bool Run => run.IsPressed();
        public bool PausePressed => pause.WasPressedThisFrame();
        public bool JumpPressed => jump.WasPressedThisFrame();
        public bool InteractPressed => interact.WasPressedThisFrame();
        public bool TalkPressed => talk.WasPressedThisFrame();
        public bool Handbrake => handbrake.IsPressed();
        public bool Horn => horn.IsPressed();
        public bool MapPressed => map.WasPressedThisFrame();
        public bool ClockPressed => clock.WasPressedThisFrame();

        /// <summary>At the wheel: triggers on a gamepad, W and S on the keyboard. Forward is positive.</summary>
        public float Pedals => Mathf.Clamp(throttle.ReadValue<float>() - brake.ReadValue<float>() + move.ReadValue<Vector2>().y, -1f, 1f);

        public void Dispose()
        {
            foreach (InputAction action in All) action.Dispose();
        }
    }
}
