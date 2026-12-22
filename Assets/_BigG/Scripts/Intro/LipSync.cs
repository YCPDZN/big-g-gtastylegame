using System;
using System.Collections.Generic;

namespace BigG
{
    /// <summary>
    /// Works out how a mouth moves for a line of dialogue, from the words and the recording. The words give the shapes and
    /// their order; the recording says when he is speaking and how loudly. So any voice works, at any speed, as long as it says
    /// the words. Plain C#: nothing here needs Unity.
    /// </summary>
    public sealed class LipSync
    {
        /// <summary>The order of the weights that Evaluate fills in. The face has a blend shape for each.</summary>
        public static readonly string[] Shapes = { "Open", "Wide", "Round", "Teeth", "Press" };

        /// <summary>When the voice starts and stops, in seconds, leaving out silence at either end.</summary>
        public float Start { get; private set; }
        public float End { get; private set; }
        /// <summary>Average level while speaking.</summary>
        public float Loudness { get; private set; }

        struct Key
        {
            public float centre, half;
            public char sound;
        }

        const float Hop = 0.01f;
        readonly List<Key> keys = new List<Key>();
        float[] level = new float[0];

        // One letter for each kind of mouth: a open, e half open, i "ee", o "oh", u "oo", w "w", f "f/v", m "m/b/p",
        // s narrow (s, z, t, d, n), l tongue up (l, th), r (r, sh, ch, j), k at the back (k, g, h).
        static float Length(char sound) => sound switch
        {
            'a' => 1.7f, 'o' => 1.7f, 'e' => 1.35f, 'i' => 1.45f, 'u' => 1.45f,
            'm' => 0.85f, 'f' => 0.85f, 'w' => 0.8f, 'r' => 0.8f, 's' => 0.75f, 'l' => 0.75f, _ => 0.6f
        };

        static void Mouth(char sound, float loud, float[] into, float amount)
        {
            float open = 0f, wide = 0f, round = 0f, teeth = 0f, press = 0f;
            switch (sound)
            {
                case 'a': open = 0.95f; wide = 0.10f; break;
                case 'e': open = 0.55f; wide = 0.45f; break;
                case 'i': open = 0.18f; wide = 0.95f; break;
                case 'o': open = 0.60f; round = 0.60f; break;
                case 'u': open = 0.12f; round = 0.95f; break;
                case 'w': round = 1.00f; break;
                case 'f': teeth = 1.00f; break;
                case 'm': press = 1.00f; break;
                case 's': open = 0.08f; wide = 0.45f; break;
                case 'l': open = 0.28f; wide = 0.25f; break;
                case 'r': open = 0.14f; round = 0.50f; break;
                default: open = 0.28f; wide = 0.15f; break;
            }
            into[0] += amount * open * (0.45f + 0.65f * loud);
            into[1] += amount * wide * (0.70f + 0.30f * loud);
            into[2] += amount * round * (0.80f + 0.20f * loud);
            into[3] += amount * teeth;
            into[4] += amount * press;
        }

        /// <summary>samples: the recording, channels interleaved.</summary>
        public LipSync(string words, float[] samples, int channels, int rate)
        {
            Listen(samples, Math.Max(1, channels), rate);
            List<(float from, float to)> speech = Speech();
            if (speech.Count == 0) return;
            Start = speech[0].from;
            End = speech[speech.Count - 1].to;
            Place(Phrases(words), speech);
        }

        /// <summary>Fills weights (0 to 1, in the order of Shapes) for a moment in the recording.</summary>
        public void Evaluate(float time, float[] weights)
        {
            Array.Clear(weights, 0, weights.Length);
            float total = 0f;
            float loud = Level(time);
            foreach (Key key in keys)
            {
                float reach = key.half + 0.045f;      // each shape starts before its sound and runs into the next
                float away = Math.Abs(time - key.centre);
                if (away >= reach) continue;
                float amount = 1f - away / reach;
                amount = amount * amount * (3f - 2f * amount);
                if (key.sound is 'm' or 'f' or 'w') amount *= 1.8f;   // lips that must meet win over their neighbours
                Mouth(key.sound, loud, weights, amount);
                total += amount;
            }
            if (total > 1f)
                for (int i = 0; i < weights.Length; i++) weights[i] /= total;
        }

        // ------------------------------------------------------------------ the recording

        void Listen(float[] samples, int channels, int rate)
        {
            int hop = Math.Max(1, (int)(rate * Hop)) * channels;
            int frames = samples.Length / hop;
            var raw = new float[frames];
            for (int i = 0; i < frames; i++)
            {
                double sum = 0;
                for (int k = i * hop; k < (i + 1) * hop; k++) sum += samples[k] * samples[k];
                raw[i] = (float)Math.Sqrt(sum / hop);
            }
            level = new float[frames];
            for (int i = 0; i < frames; i++)
            {
                float sum = 0f;
                int n = 0;
                for (int k = Math.Max(0, i - 2); k <= Math.Min(frames - 1, i + 2); k++, n++) sum += raw[k];
                level[i] = sum / n;
            }
            if (frames == 0) return;
            var sorted = (float[])level.Clone();
            Array.Sort(sorted);
            peak = Math.Max(1e-5f, sorted[(int)(frames * 0.95f)]);
        }

        float peak = 1f;

        float Level(float time)
        {
            if (level.Length == 0) return 0f;
            int i = Math.Min(level.Length - 1, Math.Max(0, (int)(time / Hop)));
            return Math.Min(1f, level[i] / peak);
        }

        /// <summary>The stretches with a voice in them. Gaps shorter than a breath don't count as gaps.</summary>
        List<(float from, float to)> Speech()
        {
            var runs = new List<(float from, float to)>();
            float threshold = Math.Max(peak * 0.10f, 0.002f);
            int start = -1;
            double sum = 0;
            int voiced = 0;
            for (int i = 0; i <= level.Length; i++)
            {
                bool on = i < level.Length && level[i] > threshold;
                if (on)
                {
                    sum += level[i] * level[i];
                    voiced++;
                    if (start < 0) start = i;
                }
                else if (start >= 0)
                {
                    float from = start * Hop, to = i * Hop;
                    start = -1;
                    if (runs.Count > 0 && from - runs[runs.Count - 1].to < 0.12f) runs[runs.Count - 1] = (runs[runs.Count - 1].from, to);
                    else runs.Add((from, to));
                }
            }
            runs.RemoveAll(run => run.to - run.from < 0.05f);
            Loudness = voiced == 0 ? 0f : (float)Math.Sqrt(sum / voiced);
            return runs;
        }

        // ------------------------------------------------------------------ matching them up

        void Place(List<string> phrases, List<(float from, float to)> speech)
        {
            // One stretch of speech for each phrase if possible: close the smallest gaps, or join the shortest phrases.
            speech = new List<(float from, float to)>(speech);
            while (speech.Count > phrases.Count && speech.Count > 1)
            {
                int at = 0;
                for (int i = 1; i < speech.Count - 1; i++)
                    if (speech[i + 1].from - speech[i].to < speech[at + 1].from - speech[at].to) at = i;
                speech[at] = (speech[at].from, speech[at + 1].to);
                speech.RemoveAt(at + 1);
            }
            // Too few pauses: run phrases together where that keeps the pace most even.
            while (phrases.Count > speech.Count && phrases.Count > 1)
            {
                int at = 0;
                for (int i = 1; i < phrases.Count - 1; i++)
                    if (Weight(phrases[i]) + Weight(phrases[i + 1]) < Weight(phrases[at]) + Weight(phrases[at + 1])) at = i;
                phrases[at] += phrases[at + 1];
                phrases.RemoveAt(at + 1);
            }
            for (int p = 0; p < phrases.Count && p < speech.Count; p++)
            {
                float all = Weight(phrases[p]);
                if (all <= 0f) continue;
                float scale = (speech[p].to - speech[p].from) / all, at = speech[p].from;
                foreach (char sound in phrases[p])
                {
                    float length = Length(sound) * scale;
                    keys.Add(new Key { centre = at + length * 0.5f, half = length * 0.5f, sound = sound });
                    at += length;
                }
            }
        }

        static float Weight(string phrase)
        {
            float sum = 0f;
            foreach (char sound in phrase) sum += Length(sound);
            return sum;
        }

        // ------------------------------------------------------------------ the words

        static List<string> Phrases(string words)
        {
            var phrases = new List<string>();
            foreach (string part in words.Split('.', ',', '?', '!', ';', ':', '\u2026', '\u2014'))
            {
                string sounds = "";
                foreach (string word in part.Split(new[] { ' ', '-', '\n', '\t' }, StringSplitOptions.RemoveEmptyEntries)) sounds += Sounds(word);
                if (sounds.Length > 0) phrases.Add(sounds);
            }
            if (phrases.Count == 0) phrases.Add("e");
            return phrases;
        }

        // Words English spells unhelpfully, or that come up in this scene.
        static readonly Dictionary<string, string> Known = new Dictionary<string, string>
        {
            ["josiah"] = "rosaea", ["gareth"] = "kerel", ["i"] = "ai", ["i'm"] = "aim", ["the"] = "le", ["a"] = "e", ["is"] = "es", ["on"] = "os", ["no"] = "ou",
            ["what"] = "wos", ["what's"] = "woss", ["wrong"] = "rok", ["you"] = "iu", ["mean"] = "mis", ["take"] = "seik", ["we"] = "wi", ["so"] = "sou",
            ["do"] = "su", ["to"] = "su", ["who"] = "ku", ["my"] = "mai", ["work"] = "wek", ["phone"] = "fous", ["this"] = "les", ["carriage"] = "kareir", ["empty"] = "emsi",
            ["leadership"] = "liserem", ["challenge"] = "raleser", ["upstairs"] = "amsees", ["directly"] = "serekli", ["train"] = "sreis", ["one"] = "was", ["are"] = "a",
            ["they"] = "lei", ["there"] = "lee", ["their"] = "lee", ["have"] = "kaf", ["of"] = "of", ["was"] = "wos", ["were"] = "we", ["said"] = "ses", ["says"] = "ses",
            ["people"] = "mimel", ["prime"] = "mraim", ["minister"] = "meseser", ["know"] = "sou", ["right"] = "rais", ["come"] = "kam", ["some"] = "sam", ["could"] = "kus",
            ["would"] = "wus", ["should"] = "rus", ["here"] = "kie", ["sure"] = "roe", ["does"] = "sas", ["done"] = "sas", ["be"] = "mi", ["he"] = "ki", ["she"] = "ri", ["me"] = "mi"
        };

        static readonly (string spelling, string sound)[] Rules =
        {
            ("tion", "res"), ("igh", "ai"), ("tch", "r"), ("dge", "r"), ("eau", "ou"), ("oor", "o"), ("our", "o"), ("ear", "ie"), ("air", "ee"), ("are", "ee"),
            ("th", "l"), ("sh", "r"), ("ch", "r"), ("ph", "f"), ("wh", "w"), ("ck", "k"), ("ng", "k"), ("qu", "kw"), ("kn", "s"), ("wr", "r"),
            ("oo", "u"), ("ee", "i"), ("ea", "i"), ("ou", "au"), ("ow", "ou"), ("ai", "ei"), ("ay", "ei"), ("oi", "oi"), ("oy", "oi"), ("oa", "ou"), ("au", "o"), ("aw", "o"),
            ("ew", "iu"), ("ue", "u"), ("ie", "i"), ("er", "e"), ("ir", "e"), ("ur", "e"), ("ar", "a"), ("or", "o")
        };

        static string Sounds(string word)
        {
            word = word.ToLowerInvariant().Replace('\u2019', '\'').Trim('"', '\'', '(', ')', '\u201c', '\u201d', '\u2018');
            if (Known.TryGetValue(word, out string known)) return known;
            word = word.Replace("'", "");
            string sounds = "";
            for (int i = 0; i < word.Length;)
            {
                bool matched = false;
                foreach ((string spelling, string sound) in Rules)
                {
                    if (string.CompareOrdinal(word, i, spelling, 0, spelling.Length) != 0) continue;
                    sounds += sound;
                    i += spelling.Length;
                    matched = true;
                    break;
                }
                if (matched) continue;
                char c = word[i];
                char next = i + 1 < word.Length ? word[i + 1] : ' ';
                bool last = i == word.Length - 1;
                bool magic = i + 2 == word.Length - 1 && word[i + 2] == 'e' && "aeiou".IndexOf(next) < 0;   // take, line, phone
                if (c == next && "aeiou".IndexOf(c) < 0) { i++; continue; }        // double letters sound once
                switch (c)
                {
                    case 'a': sounds += magic ? "ei" : "a"; break;
                    case 'e': if (!last || word.Length <= 2) sounds += "e"; break;     // silent at the end
                    case 'i': sounds += magic ? "ai" : "e"; break;
                    case 'o': sounds += magic || last ? "ou" : "o"; break;
                    case 'u': sounds += magic ? "u" : "a"; break;
                    case 'y': sounds += last && word.Length <= 3 ? "ai" : "i"; break;
                    case 'm': case 'b': case 'p': sounds += "m"; break;
                    case 'f': case 'v': sounds += "f"; break;
                    case 'w': sounds += "w"; break;
                    case 'r': case 'j': sounds += "r"; break;
                    case 'l': sounds += "l"; break;
                    case 's': case 'z': case 't': case 'd': case 'n': case 'x': sounds += "s"; break;
                    case 'c': sounds += next is 'e' or 'i' or 'y' ? "s" : "k"; break;
                    case 'k': case 'g': case 'h': case 'q': sounds += "k"; break;
                }
                i++;
            }
            return sounds;
        }
    }
}
