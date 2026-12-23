using System;
using System.Collections.Generic;
using UnityEngine;

namespace BigG
{
    /// <summary>
    /// London.json, written by Tools/London/london_plan.py from OpenStreetMap: the lanes cars drive,
    /// the pavements people walk, parking spaces, streets, districts and the props. Everything is in Unity space.
    /// </summary>
    [Serializable]
    public sealed class CityData
    {
        [Serializable] public sealed class MapInfo { public float[] bounds; public float scale; public float tile; }
        [Serializable] public sealed class DistrictData { public string name; public float[] rect; }
        [Serializable] public sealed class LaneData { public float[] p; public int[] n; public float s; public int j; public int sig; public int ax; public bool turn; public bool wide; }
        [Serializable] public sealed class JunctionData { public float[] p; public bool sig; public float[] h; }
        [Serializable] public sealed class PropData { public string t; public float[] p; public float r; public int j; public int a; }
        [Serializable] public sealed class StreetData { public string name; public float[] p; }
        [Serializable] public sealed class PlaceData { public string name; public float[] p; public bool minor; }
        [Serializable] public sealed class ClockData { public float[] p; public float r; public float s; }

        public float[] bounds;
        public MapInfo map;
        public DistrictData[] districts;
        public LaneData[] lanes;
        public JunctionData[] junctions;
        public float[] walkNodes;
        public int[] walkEdges;
        public float[] parking;
        public PropData[] props;
        public StreetData[] streets = Array.Empty<StreetData>();
        public PlaceData[] places = Array.Empty<PlaceData>();
        public ClockData[] clocks = Array.Empty<ClockData>();
        public ClockData wheel;
        public string credit = "";
        public bool joined;                                  // the pavements are one piece already
        public float cell;                                   // the size of the squares CityCells loads, or 0 for a city that is all in its scene
        public int[] cells = Array.Empty<int>();             // the squares there are, as pairs
        public int[] far = Array.Empty<int>();               // and the ones that can only be seen from a distance as well
        public float[] edge = Array.Empty<float>();          // the way round the outside, as pairs
        public float[] centre = Array.Empty<float>();        // the part that is in the scene
        public float[] river = Array.Empty<float>();         // points along both banks

        [NonSerialized] public Lane[] Lanes;
        [NonSerialized] public Vector3[] WalkNodes;
        [NonSerialized] public int[][] WalkLinks;
        [NonSerialized] public Pose[] Parking;
        Rect[] streetBounds;

        public static CityData Parse(string json)
        {
            var data = JsonUtility.FromJson<CityData>(json);
            data.Prepare();
            return data;
        }

        void Prepare()
        {
            Lanes = new Lane[lanes.Length];
            for (int i = 0; i < lanes.Length; i++) Lanes[i] = new Lane(i, lanes[i]);

            WalkNodes = new Vector3[walkNodes.Length / 3];
            for (int i = 0; i < WalkNodes.Length; i++) WalkNodes[i] = new Vector3(walkNodes[i * 3], walkNodes[i * 3 + 1], walkNodes[i * 3 + 2]);
            var links = new List<int>[WalkNodes.Length];
            for (int i = 0; i < links.Length; i++) links[i] = new List<int>(4);
            for (int i = 0; i + 1 < walkEdges.Length; i += 2)
            {
                links[walkEdges[i]].Add(walkEdges[i + 1]);
                links[walkEdges[i + 1]].Add(walkEdges[i]);
            }
            WalkLinks = new int[links.Length][];
            for (int i = 0; i < links.Length; i++) WalkLinks[i] = links[i].ToArray();

            streetBounds = new Rect[streets.Length];
            for (int s = 0; s < streets.Length; s++)
            {
                float[] p = streets[s].p;
                float x0 = float.MaxValue, z0 = float.MaxValue, x1 = float.MinValue, z1 = float.MinValue;
                for (int i = 0; i + 1 < p.Length; i += 2) (x0, z0, x1, z1) = (Mathf.Min(x0, p[i]), Mathf.Min(z0, p[i + 1]), Mathf.Max(x1, p[i]), Mathf.Max(z1, p[i + 1]));
                streetBounds[s] = Rect.MinMaxRect(x0, z0, x1, z1);
            }

            Parking = new Pose[parking.Length / 4];
            for (int i = 0; i < Parking.Length; i++)
                Parking[i] = new Pose(new Vector3(parking[i * 4], parking[i * 4 + 1], parking[i * 4 + 2]), Quaternion.Euler(0f, parking[i * 4 + 3], 0f));
        }

        public Vector2 MapMin => new Vector2(map.bounds[0], map.bounds[1]);
        public Vector2 MapMax => new Vector2(map.bounds[2], map.bounds[3]);

        /// <summary>The smallest named district containing the point, or null out in the suburbs.</summary>
        public string DistrictAt(Vector3 at)
        {
            string best = null;
            float area = float.MaxValue;
            foreach (DistrictData d in districts)
            {
                float x0 = Mathf.Min(d.rect[0], d.rect[2]), x1 = Mathf.Max(d.rect[0], d.rect[2]);
                float z0 = Mathf.Min(d.rect[1], d.rect[3]), z1 = Mathf.Max(d.rect[1], d.rect[3]);
                if (at.x < x0 || at.x > x1 || at.z < z0 || at.z > z1) continue;
                float a = (x1 - x0) * (z1 - z0);
                if (a < area)
                {
                    area = a;
                    best = d.name;
                }
            }
            return best;
        }

        /// <summary>The street the point is on or beside, or null away from any.</summary>
        public string StreetAt(Vector3 at, float within = 15f)
        {
            string best = null;
            float nearest = within * within;
            for (int s = 0; s < streets.Length; s++)
            {
                StreetData street = streets[s];
                Rect box = streetBounds[s];
                if (at.x < box.xMin - within || at.x > box.xMax + within || at.z < box.yMin - within || at.z > box.yMax + within) continue;
                float[] p = street.p;
                for (int i = 2; i + 1 < p.Length; i += 2)
                {
                    float ax = p[i - 2], az = p[i - 1], dx = p[i] - ax, dz = p[i + 1] - az;
                    float t = Mathf.Clamp01(((at.x - ax) * dx + (at.z - az) * dz) / Mathf.Max(1e-4f, dx * dx + dz * dz));
                    float ex = ax + dx * t - at.x, ez = az + dz * t - at.z, d = ex * ex + ez * ez;
                    if (d >= nearest) continue;
                    nearest = d;
                    best = street.name;
                }
            }
            return best;
        }

        public int NearestWalkNode(Vector3 at)
        {
            int best = 0;
            float d = float.MaxValue;
            for (int i = 0; i < WalkNodes.Length; i++)
            {
                float e = (WalkNodes[i] - at).sqrMagnitude;
                if (e < d)
                {
                    d = e;
                    best = i;
                }
            }
            return best;
        }
    }

    /// <summary>One direction of travel along a road, or a curve through a junction joining two of them.</summary>
    public sealed class Lane
    {
        public readonly int Id;
        public readonly Vector3[] Points;
        public readonly float[] Distance;   // along the lane to each point
        public readonly float Length;
        public readonly int[] Next;
        public readonly float SpeedLimit;
        public readonly int Junction;       // the junction it leads into (or crosses, for a turn)
        public readonly int Signal;         // junction whose lights it obeys at its end, or -1
        public readonly int Axis;           // which phase of those lights: 0 north-south, 1 east-west
        public readonly bool IsTurn;
        public readonly bool Wide;          // broad enough for a bus
        public readonly Vector3 Middle;

        public Lane(int id, CityData.LaneData data)
        {
            Id = id;
            Points = new Vector3[data.p.Length / 3];
            for (int i = 0; i < Points.Length; i++) Points[i] = new Vector3(data.p[i * 3], data.p[i * 3 + 1], data.p[i * 3 + 2]);
            Distance = new float[Points.Length];
            for (int i = 1; i < Points.Length; i++) Distance[i] = Distance[i - 1] + Vector3.Distance(Points[i - 1], Points[i]);
            Length = Mathf.Max(0.01f, Distance[Distance.Length - 1]);
            Next = data.n ?? Array.Empty<int>();
            SpeedLimit = data.s;
            Junction = data.j;
            Signal = data.sig;
            Axis = data.ax;
            IsTurn = data.turn;
            Wide = data.wide;
            Middle = Sample(Length * 0.5f, out _);
        }

        /// <summary>The point at a distance along the lane, and the direction of travel there.</summary>
        public Vector3 Sample(float along, out Vector3 direction)
        {
            along = Mathf.Clamp(along, 0f, Length);
            int i = 1;
            while (i < Points.Length - 1 && Distance[i] < along) i++;
            Vector3 a = Points[i - 1], b = Points[i];
            float span = Distance[i] - Distance[i - 1];
            direction = span > 1e-4f ? (b - a) / span : Vector3.forward;
            return span > 1e-4f ? Vector3.Lerp(a, b, (along - Distance[i - 1]) / span) : a;
        }

        /// <summary>How far along the lane the point nearest the given position is.</summary>
        public float Project(Vector3 at)
        {
            float best = 0f, bestDistance = float.MaxValue;
            for (int i = 1; i < Points.Length; i++)
            {
                Vector3 a = Points[i - 1], ab = Points[i] - a;
                float t = Mathf.Clamp01(Vector3.Dot(at - a, ab) / Mathf.Max(1e-4f, ab.sqrMagnitude));
                float d = (a + ab * t - at).sqrMagnitude;
                if (d < bestDistance)
                {
                    bestDistance = d;
                    best = Distance[i - 1] + (Distance[i] - Distance[i - 1]) * t;
                }
            }
            return best;
        }
    }
}
