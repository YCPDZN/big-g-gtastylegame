using UnityEngine;

namespace BigG
{
    /// <summary>Slides its children along a line, forever: car lights and buses, seen from across the river.</summary>
    public sealed class TrafficLights : MonoBehaviour
    {
        [SerializeField] Vector3 from;
        [SerializeField] Vector3 to;
        [SerializeField] float minSpeed = 14f;
        [SerializeField] float maxSpeed = 22f;

        Transform[] cars;
        float[] offsets;
        float[] speeds;
        float length;

        public void Configure(Vector3 start, Vector3 end, float slowest = 14f, float fastest = 22f)
        {
            from = start;
            to = end;
            minSpeed = slowest;
            maxSpeed = fastest;
        }

        void Awake()
        {
            length = Mathf.Max(1f, Vector3.Distance(from, to));
            int count = transform.childCount;
            cars = new Transform[count];
            offsets = new float[count];
            speeds = new float[count];
            for (int i = 0; i < count; i++)
            {
                cars[i] = transform.GetChild(i);
                offsets[i] = (i + Random.value * 0.6f) / count * length;
                speeds[i] = Random.Range(minSpeed, maxSpeed);
            }
        }

        void Update()
        {
            for (int i = 0; i < cars.Length; i++)
            {
                offsets[i] = Mathf.Repeat(offsets[i] + speeds[i] * Time.deltaTime, length);
                cars[i].position = Vector3.Lerp(from, to, offsets[i] / length);
            }
        }
    }
}
