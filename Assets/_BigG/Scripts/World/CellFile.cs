using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Runtime.InteropServices;
using System.Text;
using UnityEngine;
using UnityEngine.Rendering;

namespace BigG
{
    /// <summary>
    /// Reads the shapes that Tools/London/london_build.py writes: see london_mesh.py for the format. Read() touches nothing of Unity's,
    /// so it runs on any thread; only Build() has to be on the main one.
    /// </summary>
    public sealed class CellFile
    {
        public enum Kind : byte { Ground, Paint, Walls, Riverside, Solid, Bank, Far, Water, FarWestminster }

        /// <summary>What Prop.Kind means, in the order london_mesh.py has them.</summary>
        public static readonly string[] PropNames =
        {
            "StreetLamp", "RiverLamp", "TrafficSignal", "Bench", "Bin", "TreeA", "TreeB", "TreeC", "PlaneA", "PlaneB", "PlaneC", "PhoneBox", "BusStop", "BusShelter", "DolphinLamp", "Bollard", "Barrier"
        };

        public struct Prop { public byte Kind; public Vector3 At; public float Turn; public short Junction; public byte Axis; }

        [StructLayout(LayoutKind.Sequential)]
        public struct Corner { public Vector3 At; public uint Normal, Tangent; public Vector2 Uv; }   // Layout, below, says the same

        public sealed class Shape
        {
            public Kind Kind;
            public Corner[] Corners;
            public int[] Triangles;
            public string[] Materials;
            public int[] Starts;          // where each material's triangles begin, and one more for the end
            public Bounds Bounds;

            public Mesh Build(string name)
            {
                const MeshUpdateFlags quiet = MeshUpdateFlags.DontValidateIndices | MeshUpdateFlags.DontRecalculateBounds | MeshUpdateFlags.DontNotifyMeshUsers | MeshUpdateFlags.DontResetBoneBounds;
                var mesh = new Mesh { name = name };
                mesh.SetVertexBufferParams(Corners.Length, Layout);
                mesh.SetVertexBufferData(Corners, 0, 0, Corners.Length, 0, quiet);
                mesh.SetIndexBufferParams(Triangles.Length, IndexFormat.UInt32);
                mesh.SetIndexBufferData(Triangles, 0, 0, Triangles.Length, quiet);
                mesh.subMeshCount = Materials.Length;
                for (int i = 0; i < Materials.Length; i++)
                    mesh.SetSubMesh(i, new SubMeshDescriptor(Starts[i], Starts[i + 1] - Starts[i]) { firstVertex = 0, vertexCount = Corners.Length, bounds = Bounds }, quiet);
                mesh.bounds = Bounds;
                return mesh;
            }
        }

        static readonly VertexAttributeDescriptor[] Layout =
        {
            new VertexAttributeDescriptor(VertexAttribute.Position, VertexAttributeFormat.Float32, 3),
            new VertexAttributeDescriptor(VertexAttribute.Normal, VertexAttributeFormat.SNorm8, 4),
            new VertexAttributeDescriptor(VertexAttribute.Tangent, VertexAttributeFormat.SNorm8, 4),
            new VertexAttributeDescriptor(VertexAttribute.TexCoord0, VertexAttributeFormat.Float32, 2),
        };

        public Vector3 Centre { get; private set; }
        public readonly List<Shape> Shapes = new List<Shape>();
        public Prop[] Props { get; private set; }

        byte[] data;
        int at;

        public static CellFile Read(byte[] file)
        {
            using var packed = new DeflateStream(new MemoryStream(file), CompressionMode.Decompress);
            using var plain = new MemoryStream(file.Length * 6);
            packed.CopyTo(plain);
            var cell = new CellFile { data = plain.GetBuffer() };
            cell.Read((int)plain.Length);
            cell.data = null;
            return cell;
        }

        void Read(int length)
        {
            if (length < 13 || Encoding.ASCII.GetString(data, 0, 4) != "LDN2") throw new InvalidDataException("not one of the London files");
            at = 4;
            Centre = new Vector3(Int(), 0f, 0f);
            Centre = new Vector3(Centre.x, 0f, Int());
            int shapes = data[at++];
            for (int i = 0; i < shapes; i++) Shapes.Add(ReadShape());
            Props = new Prop[Int()];
            for (int i = 0; i < Props.Length; i++)
            {
                var prop = new Prop { Kind = data[at++] };
                float x = Short() * 0.01f, y = Short() * 0.01f, z = Short() * 0.01f;
                prop.At = Centre + new Vector3(x, y, z);
                prop.Turn = (ushort)Short() / 65535f * 360f;
                prop.Junction = Short();
                prop.Axis = data[at++];
                Props[i] = prop;
            }
            if (at != length) throw new InvalidDataException($"{length - at} bytes left over");
        }

        Shape ReadShape()
        {
            var shape = new Shape { Kind = (Kind)data[at++] };
            float across = Float(), up = Float();
            int groups = data[at++];
            shape.Materials = new string[groups];
            shape.Starts = new int[groups + 1];
            var corners = new Corner[groups][];
            var triangles = new int[groups][];
            int allCorners = 0, allTriangles = 0;
            bool plain = shape.Kind is Kind.Solid or Kind.Bank;      // never drawn
            for (int g = 0; g < groups; g++)
            {
                int letters = data[at++];
                shape.Materials[g] = Encoding.ASCII.GetString(data, at, letters);
                at += letters;
                int uv = data[at++];
                float scale = Float();
                int quads = Int(), loose = Int(), extra = Int();
                var c = corners[g] = new Corner[quads * 4 + loose];
                short[] x = Shorts(c.Length), y = Shorts(c.Length), z = Shorts(c.Length), u = null, v = null;
                if (uv != 0)
                {
                    u = Shorts(c.Length);
                    v = Shorts(c.Length);
                }
                // Textures laid over the ground start from a whole number of repeats, so they carry on from cell to cell.
                float shiftX = uv == 0 ? Mathf.Repeat(Centre.x / scale, 1f) : 0f, shiftZ = uv == 0 ? Mathf.Repeat(Centre.z / scale, 1f) : 0f;
                for (int i = 0; i < c.Length; i++)
                {
                    c[i].At = new Vector3(x[i] * across, y[i] * up, z[i] * across);
                    c[i].Uv = uv switch
                    {
                        0 => new Vector2(c[i].At.x / scale + shiftX, c[i].At.z / scale + shiftZ),
                        1 => new Vector2(u[i] / 256f, v[i] / 256f),
                        _ => new Vector2((ushort)u[i] / 65535f, (ushort)v[i] / 65535f)
                    };
                }
                // The files go round anticlockwise; Unity's faces go clockwise.
                var t = triangles[g] = new int[quads * 6 + extra * 3];
                for (int q = 0; q < quads; q++)
                {
                    int a = q * 4, o = q * 6;
                    (t[o], t[o + 1], t[o + 2], t[o + 3], t[o + 4], t[o + 5]) = (a, a + 2, a + 1, a, a + 3, a + 2);
                }
                int[] rest = Ints(extra * 3);
                for (int i = 0; i < rest.Length; i += 3)
                {
                    int o = quads * 6 + i, first = quads * 4;
                    (t[o], t[o + 1], t[o + 2]) = (first + rest[i], first + rest[i + 2], first + rest[i + 1]);
                }
                if (!plain) Light(c, t);
                shape.Starts[g] = allTriangles;
                allCorners += c.Length;
                allTriangles += t.Length;
            }
            shape.Starts[groups] = allTriangles;

            shape.Corners = new Corner[allCorners];
            shape.Triangles = new int[allTriangles];
            Vector3 least = Vector3.positiveInfinity, most = Vector3.negativeInfinity;
            for (int g = 0, done = 0; g < groups; g++)
            {
                corners[g].CopyTo(shape.Corners, done);
                int start = shape.Starts[g];
                for (int i = 0; i < triangles[g].Length; i++) shape.Triangles[start + i] = triangles[g][i] + done;
                done += corners[g].Length;
            }
            foreach (Corner c in shape.Corners)
            {
                least = Vector3.Min(least, c.At);
                most = Vector3.Max(most, c.At);
            }
            shape.Bounds.SetMinMax(least, most);
            return shape;
        }

        /// <summary>Normals and tangents. Corners that triangles share are lit as one surface.</summary>
        static void Light(Corner[] c, int[] t)
        {
            var normal = new Vector3[c.Length];
            var along = new Vector3[c.Length];
            var rise = new Vector3[c.Length];
            for (int i = 0; i < t.Length; i += 3)
            {
                int p = t[i], q = t[i + 1], r = t[i + 2];
                Vector3 a = c[q].At - c[p].At, b = c[r].At - c[p].At, n = Vector3.Cross(a, b);
                Vector2 d = c[q].Uv - c[p].Uv, e = c[r].Uv - c[p].Uv;
                float turn = d.x * e.y - e.x * d.y;
                float sign = turn < 0f ? -1f : 1f;
                Vector3 s = (a * e.y - b * d.y) * sign, u = (b * d.x - a * e.x) * sign;
                normal[p] += n; normal[q] += n; normal[r] += n;
                along[p] += s; along[q] += s; along[r] += s;
                rise[p] += u; rise[q] += u; rise[r] += u;
            }
            for (int i = 0; i < c.Length; i++)
            {
                Vector3 n = Unit(normal[i], Vector3.up);
                Vector3 s = along[i] - n * Vector3.Dot(n, along[i]);
                s = Unit(s, Unit(Vector3.Cross(n, Mathf.Abs(n.y) < 0.9f ? Vector3.up : Vector3.forward), Vector3.right));
                float w = Vector3.Dot(Vector3.Cross(n, s), rise[i]) < 0f ? -1f : 1f;
                c[i].Normal = Pack(n, 0f);
                c[i].Tangent = Pack(s, w);
            }
        }

        static Vector3 Unit(Vector3 v, Vector3 otherwise)
        {
            float length = v.magnitude;
            return length > 1e-7f ? v / length : otherwise;
        }

        static uint Pack(Vector3 v, float w)
        {
            static uint Byte(float f) => (byte)(sbyte)Mathf.RoundToInt(Mathf.Clamp(f, -1f, 1f) * 127f);
            return Byte(v.x) | Byte(v.y) << 8 | Byte(v.z) << 16 | Byte(w) << 24;
        }

        int Int()
        {
            at += 4;
            return data[at - 4] | data[at - 3] << 8 | data[at - 2] << 16 | data[at - 1] << 24;
        }

        short Short()
        {
            at += 2;
            return (short)(data[at - 2] | data[at - 1] << 8);
        }

        float Float() => BitConverter.Int32BitsToSingle(Int());

        /// <summary>Numbers kept as the difference from the one before, all the low bytes first.</summary>
        short[] Shorts(int count)
        {
            var list = new short[count];
            short last = 0;
            for (int i = 0; i < count; i++) list[i] = last = unchecked((short)(last + (short)(data[at + i] | data[at + count + i] << 8)));
            at += count * 2;
            return list;
        }

        int[] Ints(int count)
        {
            var list = new int[count];
            int last = 0;
            for (int i = 0; i < count; i++) list[i] = last = unchecked(last + (data[at + i] | data[at + count + i] << 8 | data[at + count * 2 + i] << 16 | data[at + count * 3 + i] << 24));
            at += count * 4;
            return list;
        }
    }
}
