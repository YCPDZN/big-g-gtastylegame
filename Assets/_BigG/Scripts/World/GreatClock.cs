using System;
using UnityEngine;

namespace BigG
{
    /// <summary>Turns the hands of Big Ben (and any smaller clocks) to the time of day in the game.</summary>
    public sealed class GreatClock : MonoBehaviour
    {
        [SerializeField] Transform[] hourHands = Array.Empty<Transform>();
        [SerializeField] Transform[] minuteHands = Array.Empty<Transform>();

        public void Configure(Transform[] hours, Transform[] minutes)
        {
            hourHands = hours;
            minuteHands = minutes;
        }

        void LateUpdate()
        {
            // Each hand is modelled pointing at twelve and facing its viewer, so clockwise is minus about z.
            float hour = DayNight.Hour;
            var hours = Quaternion.Euler(0f, 0f, -(hour % 12f) * 30f);
            var minutes = Quaternion.Euler(0f, 0f, -(hour - Mathf.Floor(hour)) * 360f);
            foreach (Transform hand in hourHands) hand.localRotation = hours;
            foreach (Transform hand in minuteHands) hand.localRotation = minutes;
        }
    }
}
