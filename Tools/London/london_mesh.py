"""
The game's own compact mesh files, and the baskets that shapes are collected in on their way there. World/CellFile.cs reads them.

A file is deflated. Inside (little-endian): "LDN2", centre east and north (int32, whole metres), number of meshes (byte), the meshes, then the props.
  mesh      kind (byte: see KINDS), metres to a step across and up (2 floats), number of materials (byte), then for each material
  material  name (byte length, ascii), how its UVs are kept (byte: see UV), scale (float), quads, loose corners, loose triangles (3 int32),
            then east, up, north (and u, v) of every corner, quads' corners first, and the loose triangles' corner numbers.
            Each list of numbers is int16 (corner numbers int32), as differences from the one before, low bytes first and then high bytes.
Faces are anticlockwise seen from outside. Normals and tangents aren't stored: the game works them out.
"""
import struct
import zlib

import numpy as np

KINDS = dict(ground=0, paint=1, walls=2, riverside=3, solid=4, bank=5, far=6, water=7, farwestminster=8)
WORLD, STEPS, ATLAS = 0, 1, 2          # UVs: from the position / scale; in 256ths, for repeating textures; in 65535ths, for the far atlas
PROP_KINDS = ["StreetLamp", "RiverLamp", "TrafficSignal", "Bench", "Bin", "TreeA", "TreeB", "TreeC", "PlaneA", "PlaneB", "PlaneC", "PhoneBox", "BusStop", "BusShelter", "DolphinLamp", "Bollard", "Barrier"]


class Basket:
    """One mesh, by material."""

    def __init__(self, across=0.02, up=0.01):
        self.across, self.up, self.m = across, up, {}

    def of(self, mat, uv, scale):
        k = (mat, uv, scale)
        if k not in self.m:
            self.m[k] = ([], [], [])                 # quads' corners, loose corners, loose triangles
        return self.m[k]

    def face(self, mat, pts, uvs=None, uv=STEPS, scale=1.0):
        q, v, t = self.of(mat, uv, scale)
        if uvs is None:
            uvs = [(0.0, 0.0)] * len(pts)
        if len(pts) == 4:
            q += [(*p, *w) for p, w in zip(pts, uvs)]
            return
        n = len(v)
        v += [(*p, *w) for p, w in zip(pts, uvs)]
        t += [k for i in range(1, len(pts) - 1) for k in (n, n + i, n + i + 1)]

    def patch(self, mat, pts, tris, uvs=None, uv=STEPS, scale=1.0):
        """Triangles that share corners, and so are lit as one surface."""
        q, v, t = self.of(mat, uv, scale)
        n = len(v)
        v += [(*p, *w) for p, w in zip(pts, uvs)] if uvs is not None else [(*p, 0.0, 0.0) for p in pts]
        t += [n + int(i) for i in tris]

    def corners(self):
        return sum(len(q) + len(v) for q, v, _ in self.m.values())

    def triangles(self):
        return sum(len(q) // 2 + len(t) // 3 for q, _, t in self.m.values())


def _packed(a):
    """Differences, split into low and high bytes: neighbours are alike, so this deflates well."""
    d = np.diff(np.asarray(a, dtype=np.int64), prepend=0).astype(np.int16)
    return d.view(np.uint8).reshape(-1, 2).T.tobytes()


def _packed32(a):
    d = np.diff(np.asarray(a, dtype=np.int64), prepend=0).astype(np.int32)
    return d.view(np.uint8).reshape(-1, 4).T.tobytes()


def write(path, centre, meshes, props=()):
    cx, cy = centre
    meshes = [(k, b) for k, b in meshes if b.m]
    out = [b"LDN2", struct.pack("<iiB", cx, cy, len(meshes))]
    for kind, b in meshes:
        groups = sorted(b.m.items())
        out.append(struct.pack("<BffB", KINDS[kind], b.across, b.up, len(groups)))
        for (mat, uv, scale), (q, v, t) in groups:
            name = mat.encode()
            c = np.array(q + v, dtype=np.float64).reshape(-1, 5)
            c[:, 0] -= cx
            c[:, 1] -= cy
            p = np.rint(c[:, :3] / (b.across, b.across, b.up)).astype(np.int64)
            if len(p) and np.abs(p).max() > 32767:
                raise ValueError(f"{path}: {mat} reaches {c[:, :3].min(0)} {c[:, :3].max(0)}, too far from the middle")
            out.append(struct.pack("<B", len(name)) + name + struct.pack("<Bfiii", uv, scale, len(q) // 4, len(v), len(t) // 3))
            out += [_packed(p[:, 0]), _packed(p[:, 2]), _packed(p[:, 1])]
            if uv == STEPS:
                n = len(q)
                w = c[:, 3:].copy()
                if n:                              # whole repeats change nothing, so keep the numbers small
                    f = w[:n].reshape(-1, 4, 2)
                    f -= np.floor(f.min(1, keepdims=True))
                    w[:n] = f.reshape(-1, 2)
                w = np.clip(np.rint(w * 256), -32767, 32767)
                out += [_packed(w[:, 0]), _packed(w[:, 1])]
            elif uv == ATLAS:
                w = np.rint(np.clip(c[:, 3:], 0, 1) * 65535)
                out += [_packed(w[:, 0]), _packed(w[:, 1])]
            out.append(_packed32(t))
    out.append(struct.pack("<i", len(props)))
    for p in props:
        out.append(struct.pack("<BhhhHhb", PROP_KINDS.index(p["t"]), round((p["x"] - cx) * 100), round(p["z"] * 100), round((p["y"] - cy) * 100), round((p["r"] % 360) / 360 * 65535), p.get("j", -1), p.get("a", 0)))
    raw = b"".join(out)
    packer = zlib.compressobj(9, zlib.DEFLATED, -15)
    data = packer.compress(raw) + packer.flush()
    with open(path, "wb") as f:
        f.write(data)
    return len(data)
