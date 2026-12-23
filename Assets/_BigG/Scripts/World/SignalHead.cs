using UnityEngine;

namespace BigG
{
    /// <summary>Lights the red, amber or green lens of one traffic signal pole.</summary>
    public sealed class SignalHead : MonoBehaviour
    {
        static readonly int EmissionId = Shader.PropertyToID("_EmissionColor");
        static readonly Color[] Lit = { new Color(0.2f, 6f, 2.4f), new Color(7f, 3f, 0.1f), new Color(7f, 0.3f, 0.15f) };

        [SerializeField] Renderer green, amber, red;
        [SerializeField] int junction;
        [SerializeField] int axis;

        MaterialPropertyBlock block;
        SignalState shown = (SignalState)(-1);

        public void Configure(Renderer greenLens, Renderer amberLens, Renderer redLens, int junctionId, int phaseAxis)
        {
            green = greenLens;
            amber = amberLens;
            red = redLens;
            junction = junctionId;
            axis = phaseAxis;
        }

        /// <summary>Gives a pole that is being used again its new junction.</summary>
        public void Assign(int junctionId, int phaseAxis)
        {
            (junction, axis) = (junctionId, phaseAxis);
            shown = (SignalState)(-1);
        }

        void Update()
        {
            SignalState state = City.Signal(junction, axis);
            if (state == shown) return;
            shown = state;
            block ??= new MaterialPropertyBlock();
            Show(green, state == SignalState.Green, Lit[0]);
            Show(amber, state == SignalState.Amber, Lit[1]);
            Show(red, state == SignalState.Red, Lit[2]);
        }

        void Show(Renderer lens, bool on, Color colour)
        {
            if (!lens) return;
            block.SetColor(EmissionId, on ? colour : Color.black);
            lens.SetPropertyBlock(block);
        }
    }
}
