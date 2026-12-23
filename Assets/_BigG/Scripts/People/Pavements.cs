using System;
using System.Collections.Generic;
using UnityEngine;

namespace BigG
{
    /// <summary>
    /// Finds the way from one part of the city to another along the pavements. The city's own footpath data comes in pieces, where a
    /// path stops at a road and starts again across it, so short gaps with nothing solid in them are joined up first.
    /// </summary>
    public sealed class Pavements
    {
        public const float Gap = 18f;

        readonly Vector3[] nodes;
        readonly int[][] links;
        readonly int[] piece;
        readonly List<int> reachable = new List<int>();   // everything joined to the biggest piece

        // For the search, kept so that looking for a route makes no rubbish.
        readonly float[] cost;
        readonly int[] from, visit;
        readonly List<(float priority, int node)> open = new List<(float, int)>();
        int round;

        const float BlockSize = 60f;
        readonly Dictionary<(int, int), List<int>> blocks = new Dictionary<(int, int), List<int>>();   // the reachable ones, by where they are
        static (int x, int z) Block(Vector3 p) => (Mathf.FloorToInt(p.x / BlockSize), Mathf.FloorToInt(p.z / BlockSize));

        /// <summary>clear says whether somebody could walk straight from one point to the other. Null when the data has no gaps in it.</summary>
        public Pavements(Vector3[] walkNodes, int[][] walkLinks, Func<Vector3, Vector3, bool> clear)
        {
            nodes = walkNodes;
            links = (int[][])walkLinks.Clone();
            piece = new int[nodes.Length];
            cost = new float[nodes.Length];
            from = new int[nodes.Length];
            visit = new int[nodes.Length];
            Join(clear);

            var size = new Dictionary<int, int>();
            for (int i = 0; i < nodes.Length; i++) size[Root(i)] = size.TryGetValue(Root(i), out int n) ? n + 1 : 1;
            int biggest = 0, best = 0;
            foreach (KeyValuePair<int, int> p in size)
                if (p.Value > best)
                {
                    best = p.Value;
                    biggest = p.Key;
                }
            for (int i = 0; i < nodes.Length; i++)
            {
                if (Root(i) != biggest) continue;
                reachable.Add(i);
                (int, int) block = Block(nodes[i]);
                if (!blocks.TryGetValue(block, out List<int> there)) blocks[block] = there = new List<int>();
                there.Add(i);
            }
        }

        public Vector3 this[int node] => nodes[node];
        public IReadOnlyList<int> Reachable => reachable;
        public IReadOnlyList<int> From(int node) => links[node];

        int Root(int i)
        {
            while (piece[i] != i) i = piece[i] = piece[piece[i]];
            return i;
        }

        void Join(Func<Vector3, Vector3, bool> clear)
        {
            for (int i = 0; i < nodes.Length; i++) piece[i] = i;
            for (int i = 0; i < nodes.Length; i++) foreach (int j in links[i]) piece[Root(i)] = Root(j);
            if (clear == null) return;

            // Sorted into squares, so each point is only compared with its neighbours.
            var squares = new Dictionary<(int, int), List<int>>();
            (int, int) Square(Vector3 p) => (Mathf.FloorToInt(p.x / Gap), Mathf.FloorToInt(p.z / Gap));
            for (int i = 0; i < nodes.Length; i++)
            {
                if (!squares.TryGetValue(Square(nodes[i]), out List<int> square)) squares[Square(nodes[i])] = square = new List<int>();
                square.Add(i);
            }
            var gaps = new List<(float distance, int a, int b)>();
            for (int i = 0; i < nodes.Length; i++)
            {
                (int x, int z) = Square(nodes[i]);
                for (int dx = -1; dx <= 1; dx++)
                    for (int dz = -1; dz <= 1; dz++)
                        if (squares.TryGetValue((x + dx, z + dz), out List<int> square))
                            foreach (int j in square)
                            {
                                if (j <= i || Root(i) == Root(j)) continue;
                                float d = Vector3.Distance(nodes[i], nodes[j]);
                                if (d < Gap && Mathf.Abs(nodes[i].y - nodes[j].y) < 1.5f) gaps.Add((d, i, j));
                            }
            }
            gaps.Sort((p, q) => p.distance.CompareTo(q.distance));
            foreach ((float _, int a, int b) in gaps)
            {
                if (Root(a) == Root(b) || !clear(nodes[a], nodes[b])) continue;
                links[a] = With(links[a], b);
                links[b] = With(links[b], a);
                piece[Root(a)] = Root(b);
            }
        }

        static int[] With(int[] list, int one)
        {
            Array.Resize(ref list, list.Length + 1);
            list[list.Length - 1] = one;
            return list;
        }

        public int Nearest(Vector3 at)
        {
            int best = reachable.Count > 0 ? reachable[0] : 0;
            float d = float.MaxValue;
            (int x, int z) = Block(at);
            // Outwards a ring at a time, until the next ring is further off than the best so far.
            for (int ring = 0, last = 150; ring <= last; ring++)
                for (int i = -ring; i <= ring; i++)
                    for (int j = -ring; j <= ring; j += Mathf.Abs(i) == ring || ring == 0 ? 1 : ring * 2)
                    {
                        if (!blocks.TryGetValue((x + i, z + j), out List<int> there)) continue;
                        foreach (int node in there)
                        {
                            float e = (nodes[node] - at).sqrMagnitude;
                            if (e >= d) continue;
                            d = e;
                            best = node;
                            last = Mathf.CeilToInt(Mathf.Sqrt(d) / BlockSize);
                        }
                    }
            return best;
        }

        /// <summary>Every reachable point within a distance.</summary>
        public void Around(Vector3 at, float within, List<int> found)
        {
            found.Clear();
            (int x0, int z0) = Block(at - new Vector3(within, 0f, within));
            (int x1, int z1) = Block(at + new Vector3(within, 0f, within));
            for (int x = x0; x <= x1; x++)
                for (int z = z0; z <= z1; z++)
                    if (blocks.TryGetValue((x, z), out List<int> there))
                        foreach (int node in there)
                            if ((nodes[node] - at).sqrMagnitude < within * within) found.Add(node);
        }

        const int MostLooked = 30000;   // points to try before deciding it is too far to walk

        /// <summary>The points to walk through, ending at goal. False if there is no way, or none worth looking for.</summary>
        public bool Route(int start, int goal, List<int> route)
        {
            route.Clear();
            if (start == goal)
            {
                route.Add(goal);
                return true;
            }
            round++;
            open.Clear();
            visit[start] = round;
            cost[start] = 0f;
            from[start] = -1;
            Push(Vector3.Distance(nodes[start], nodes[goal]), start);
            for (int looked = 0; open.Count > 0 && looked < MostLooked; looked++)
            {
                (float priority, int node) = Pop();
                if (node == goal)
                {
                    for (int n = goal; n != -1; n = from[n]) route.Add(n);
                    route.Reverse();
                    return true;
                }
                if (priority > cost[node] + Vector3.Distance(nodes[node], nodes[goal]) + 0.01f) continue;   // an old entry
                foreach (int next in links[node])
                {
                    float c = cost[node] + Vector3.Distance(nodes[node], nodes[next]);
                    if (visit[next] == round && cost[next] <= c) continue;
                    visit[next] = round;
                    cost[next] = c;
                    from[next] = node;
                    Push(c + Vector3.Distance(nodes[next], nodes[goal]), next);
                }
            }
            return false;
        }

        void Push(float priority, int node)
        {
            open.Add((priority, node));
            int i = open.Count - 1;
            while (i > 0 && open[(i - 1) / 2].priority > open[i].priority)
            {
                (open[i], open[(i - 1) / 2]) = (open[(i - 1) / 2], open[i]);
                i = (i - 1) / 2;
            }
        }

        (float, int) Pop()
        {
            (float, int) top = open[0];
            open[0] = open[open.Count - 1];
            open.RemoveAt(open.Count - 1);
            for (int i = 0; ;)
            {
                int small = i, l = 2 * i + 1, r = l + 1;
                if (l < open.Count && open[l].priority < open[small].priority) small = l;
                if (r < open.Count && open[r].priority < open[small].priority) small = r;
                if (small == i) return top;
                (open[i], open[small]) = (open[small], open[i]);
                i = small;
            }
        }
    }
}
