using UnityEngine;

namespace BigG
{
    /// <summary>Sounds made in code, so the cars need no recordings: an engine note to loop and a horn.</summary>
    public static class Synth
    {
        const int Rate = 44100;

        /// <summary>A one-second loop of a four-cylinder burble at about 30 firing pulses a second. Pitch it up for revs.</summary>
        public static AudioClip Engine()
        {
            var samples = new float[Rate];
            var random = new System.Random(7);
            float rumble = 0f;
            for (int i = 0; i < samples.Length; i++)
            {
                float t = (float)i / Rate;
                float firing = 2f * Mathf.PI * 30f * t;   // whole cycles in the loop, so it joins up
                float pulse = Mathf.Pow(0.5f + 0.5f * Mathf.Sin(firing), 6f);
                rumble = Mathf.Lerp(rumble, (float)random.NextDouble() * 2f - 1f, 0.08f);
                samples[i] = 0.55f * pulse * (0.7f + 0.3f * Mathf.Sin(firing * 0.5f))
                           + 0.22f * Mathf.Sin(firing * 2f) + 0.12f * Mathf.Sin(firing * 3f + 0.4f) + 0.18f * rumble - 0.2f;
            }
            return Make("Engine", samples);
        }

        /// <summary>Two slightly sour notes together, like a real car horn.</summary>
        public static AudioClip Horn()
        {
            var samples = new float[Rate / 2];
            for (int i = 0; i < samples.Length; i++)
            {
                float t = (float)i / Rate;
                float a = Mathf.Sin(2f * Mathf.PI * 404f * t), b = Mathf.Sin(2f * Mathf.PI * 508f * t);
                samples[i] = 0.32f * (Mathf.Sign(a) * Mathf.Pow(Mathf.Abs(a), 0.4f) + Mathf.Sign(b) * Mathf.Pow(Mathf.Abs(b), 0.4f));
            }
            return Make("Horn", samples);
        }

        static AudioClip Make(string name, float[] samples)
        {
            AudioClip clip = AudioClip.Create(name, samples.Length, 1, Rate, false);
            clip.SetData(samples, 0);
            return clip;
        }
    }
}
