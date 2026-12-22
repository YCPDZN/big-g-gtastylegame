using UnityEngine;

namespace BigG
{
    public enum SignalState { Green, Amber, Red }

    /// <summary>The city's shared state: its data, the traffic light phases, and where the player is.</summary>
    [DefaultExecutionOrder(-100)]
    public sealed class City : MonoBehaviour
    {
        // One cycle: north-south green, amber, all red; then east-west the same.
        const float GreenTime = 13f, AmberTime = 3f, AllRedTime = 1.5f;
        const float Phase = GreenTime + AmberTime + AllRedTime;

        [SerializeField] TextAsset data;
        [SerializeField] PlayerController player;

        public static City Instance { get; private set; }
        public CityData Data { get; private set; }
        public PlayerController Player => player;
        public Vector3 Focus => player ? player.Position : Vector3.zero;

        public void Configure(TextAsset cityData, PlayerController controller)
        {
            data = cityData;
            player = controller;
        }

        void Awake()
        {
            Instance = this;
            Data = CityData.Parse(data.text);
        }

        void OnDestroy()
        {
            if (Instance == this) Instance = null;
        }

        /// <summary>The light shown to traffic on one axis of a junction. Neighbouring junctions are out of step, as in life.</summary>
        public static SignalState Signal(int junction, int axis)
        {
            float t = Mathf.Repeat(Time.time + junction * 7.3f, Phase * 2f);
            if (axis == 1) t = Mathf.Repeat(t + Phase, Phase * 2f);
            if (t < GreenTime) return SignalState.Green;
            if (t < GreenTime + AmberTime) return SignalState.Amber;
            return SignalState.Red;
        }
    }
}
