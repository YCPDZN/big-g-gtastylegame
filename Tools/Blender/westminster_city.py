"""
Builds Westminster and writes it out for Unity.

    blender -b -P Tools/Blender/westminster_city.py -- <project root> [--blend <file.blend>]

Writes, in Assets/_BigG/Environment/Westminster:
  Westminster.fbx            streets, pavements, parks, river walls, bridges, every building, in 250 m tiles
  Westminster_Landmarks.fbx  the parts that move: the wheel of the London Eye, the hands of the Great Clock
  Westminster_Props.fbx      one of each piece of street furniture, at the origin
  Westminster.json           traffic lanes, footpaths, parking, props, street names (from westminster_plan.py)
and Assets/_BigG/UI/Map_Westminster.png.

A part's name is <group><tile>_<Material>. The group says what it is to the game:
  W solid city   R solid and reflected in the river   F far skyline, no collider   A water   C collider only

Coordinates here are (east, north, up) in metres from Big Ben; v() turns them into Blender's so that Unity
ends up with +x east and +z north.
"""
import json
import math
import os
import random
import sys

import bpy
import mapbox_earcut as earcut
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import westminster_plan as P  # noqa: E402
from shapely.geometry import LineString, Point, Polygon, box as rect  # noqa: E402
from shapely.geometry.polygon import orient  # noqa: E402
from shapely.ops import split, unary_union  # noqa: E402
from shapely.prepared import prep  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ROOT = os.path.abspath(argv[0] if argv else os.getcwd())
BLEND = argv[argv.index("--blend") + 1] if "--blend" in argv else None
OUT = os.path.join(ROOT, "Assets/_BigG/Environment/Westminster")
TILE = 250.0
K = P.KERB
rnd = random.Random(P.SEED + 7)

# Bay width and floor height of each facade texture: see Tools/Textures.
FACADES = {"FacadeStock": (3.0, 3.4), "FacadeRed": (3.0, 3.4), "FacadeStucco": (3.0, 3.6), "FacadeGlass": (3.0, 3.8), "FacadeGlassBlue": (3.0, 3.8),
           "FacadeStone": (3.0, 3.6), "FacadeConcrete": (3.0, 2.9), "FacadePortland": (3.2, 4.2), "FacadeGothic": (2.6, 5.2), "FacadeTower": (1.55, 6.2),
           "FacadeAbbey": (5.2, 11.0), "FacadeBanded": (5.0, 8.4), "FacadeBronze": (3.6, 3.9)}
TRIM = {"FacadeStock": "TrimWhite", "FacadeRed": "TrimWhite", "FacadeStucco": "TrimWhite", "FacadeGlass": "MetalGrey", "FacadeGlassBlue": "MetalGrey", "FacadeStone": "Portland",
        "FacadeConcrete": "Concrete", "FacadePortland": "Portland", "FacadeGothic": "Limestone", "FacadeTower": "Limestone", "FacadeAbbey": "AbbeyStone", "FacadeBanded": "Portland", "FacadeBronze": "Bronze"}


def v(p):
    return (-p[0], -p[1], p[2])


# ----------------------------------------------------------------------------- mesh buckets

class Bucket:
    def __init__(self):
        self.v, self.f, self.uv = [], [], []


BUCKETS = {}
GROUP = "W"          # what new geometry belongs to


def bucket(mat, x, y):
    ix, iy = int((x - P.X0) // TILE), int((y - P.Y0) // TILE)
    if GROUP == "F":
        ix, iy = int((x - P.X0) // 900), int((y - P.Y0) // 900)
    if GROUP in "AC":
        ix = iy = 0
    key = (GROUP, ix, iy, mat)
    if key not in BUCKETS:
        BUCKETS[key] = Bucket()
    return BUCKETS[key]


class group:
    """with group("R"): everything built inside goes to that group."""

    def __init__(self, g):
        self.g = g

    def __enter__(self):
        global GROUP
        self.old, GROUP = GROUP, self.g

    def __exit__(self, *a):
        global GROUP
        GROUP = self.old


def face(mat, pts, uvs):
    """A polygon, counter-clockwise seen from the front."""
    b = bucket(mat, sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
    i = len(b.v)
    b.v.extend(v(p) for p in pts)
    b.f.append(tuple(range(i, i + len(pts))))
    b.uv.append(uvs)


def triangles(poly):
    """Triangle corner points of a shapely polygon, counter-clockwise."""
    poly = orient(poly)
    rings = [np.array(r.coords[:-1]) for r in [poly.exterior] + list(poly.interiors)]
    pts = np.concatenate(rings).astype(np.float64)
    ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
    ix = earcut.triangulate_float64(pts, ends).reshape(-1, 3)
    out = []
    for a, b, c in ix:
        p, q, r = pts[a], pts[b], pts[c]
        s = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        if abs(s) < 1e-6:
            continue
        out.append((p, q, r) if s > 0 else (p, r, q))
    return out


def flat(mat, poly, z, scale=4.0, down=False):
    """A horizontal polygon. z is a number, or a function of (x, y)."""
    h = z if callable(z) else (lambda x, y: z)
    for p in P.parts(poly):
        for t in triangles(p):
            pts = [(q[0], q[1], h(q[0], q[1])) for q in (t[::-1] if down else t)]
            face(mat, pts, [(q[0] / scale, q[1] / scale) for q in pts])


def ground(mat, poly, z, scale):
    """A large flat area, cut at the tile borders."""
    if poly.is_empty:
        return
    x0, y0, x1, y1 = poly.bounds
    ready = prep(poly)
    for i in range(int((x0 - P.X0) // TILE), int((x1 - P.X0) // TILE) + 1):
        for j in range(int((y0 - P.Y0) // TILE), int((y1 - P.Y0) // TILE) + 1):
            cell = rect(P.X0 + i * TILE, P.Y0 + j * TILE, P.X0 + (i + 1) * TILE, P.Y0 + (j + 1) * TILE)
            if ready.intersects(cell):
                flat(mat, poly.intersection(cell), z, scale)


def wall(mat, p, q, z0, z1, u0=0.0, us=4.0, vs=4.0, v0=None, z2=None, z3=None):
    """A vertical wall from p to q; its outside is on the right as you walk. z2, z3: other top heights at p and q."""
    L = math.dist(p[:2], q[:2])
    a, b = u0, u0 + L / us
    w0 = z0 / vs if v0 is None else v0
    tp, tq = z1 if z2 is None else z2, z1 if z3 is None else z3
    face(mat, [(p[0], p[1], z0), (q[0], q[1], z0), (q[0], q[1], tq), (p[0], p[1], tp)],
         [(a, w0), (b, w0), (b, w0 + (tq - z0) / vs), (a, w0 + (tp - z0) / vs)])


def ring_edges(poly):
    poly = orient(poly)
    for r in [poly.exterior] + list(poly.interiors):
        c = list(r.coords)
        yield from zip(c, c[1:])


# ----------------------------------------------------------------------------- solids

class Frame:
    """A local set of axes: x to the right, y forwards, turned by angle (radians, anticlockwise) about (x, y)."""

    def __init__(self, x, y, angle=0.0, z=0.0):
        self.x, self.y, self.z, self.a = x, y, z, angle
        self.c, self.s = math.cos(angle), math.sin(angle)

    def __call__(self, x, y, z=0.0):
        return (self.x + x * self.c - y * self.s, self.y + x * self.s + y * self.c, self.z + z)

    def box(self, mat, x0, y0, z0, x1, y1, z1, s=4.0, top=True, bottom=False, top_mat=None):
        c = [self(x0, y0), self(x1, y0), self(x1, y1), self(x0, y1)]
        u = 0
        for p, q in zip(c, c[1:] + c[:1]):
            wall(mat, p, q, self.z + z0, self.z + z1, u, s, s)
            u += math.dist(p[:2], q[:2]) / s
        for on, z, o in ((top, z1, c), (bottom or z0 > 1.7, z0, c[::-1])):
            if on:
                face(top_mat or mat, [(p[0], p[1], self.z + z) for p in o], [(p[0] / s, p[1] / s) for p in o])

    def prism(self, mat, x, y, levels, n=8, s=4.0, cap=True, turn=None, facade=None):
        """A stack of n-gons: levels = [(z, radius), ...], radius to the flat. facade: wrap a facade texture round it."""
        t = math.pi / n if turn is None else turn
        k = 1 / math.cos(math.pi / n)
        rings = [[self(x + r * k * math.cos(t + 2 * math.pi * i / n), y + r * k * math.sin(t + 2 * math.pi * i / n), z) for i in range(n)] for z, r in levels]
        for (z0, r0), (z1, r1), a, b in zip(levels, levels[1:], rings, rings[1:]):
            w = 2 * max(r0, r1) * math.tan(math.pi / n)
            for i in range(n):
                j = (i + 1) % n
                if facade:
                    bay, fh = FACADES[mat]
                    m = max(1, round(w / bay)) / 8
                    u0, u1, v0, v1 = 0, m, z0 / (fh * 8), z1 / (fh * 8)
                else:
                    u0, u1, v0, v1 = i * w / s, (i + 1) * w / s, z0 / s, z1 / s
                if r1 < 1e-4:
                    face(mat, [a[i], a[j], b[i]], [(u0, v0), (u1, v0), ((u0 + u1) / 2, v1)])
                elif r0 < 1e-4:
                    face(mat, [a[i], b[j], b[i]], [((u0 + u1) / 2, v0), (u1, v1), (u0, v1)])
                else:
                    face(mat, [a[i], a[j], b[j], b[i]], [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
        if levels[0][0] > 1.0 and levels[0][1] > 0.1:                        # anything that starts in mid-air is seen from below
            face(mat, rings[0][::-1], [(p[0] / s, p[1] / s) for p in rings[0][::-1]])
        if cap and levels[-1][1] > 1e-4:
            face(mat, rings[-1], [(p[0] / s, p[1] / s) for p in rings[-1]])

    def ball(self, mat, x, y, z, rx, ry, rz, n=10, m=6):
        self.lathe(mat, x, y, [(z - rz * math.cos(math.pi * i / m), math.sin(math.pi * i / m)) for i in range(m + 1)], n, rx, ry)

    def lathe(self, mat, x, y, profile, n=12, rx=1.0, ry=1.0, s=4.0):
        for (z0, r0), (z1, r1) in zip(profile, profile[1:]):
            for i in range(n):
                a, b = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
                p = [self(x + r * rx * math.cos(t), y + r * ry * math.sin(t), z) for r, t, z in ((r0, a, z0), (r0, b, z0), (r1, b, z1), (r1, a, z1))]
                uv = [(a * rx / s, z0 / s), (b * rx / s, z0 / s), (b * rx / s, z1 / s), (a * rx / s, z1 / s)]
                if r1 < 1e-4:
                    p, uv = p[:3], uv[:3]
                elif r0 < 1e-4:
                    p, uv = [p[0], p[2], p[3]], [uv[0], uv[2], uv[3]]
                face(mat, p, uv)

    def beam(self, mat, a, b, r, n=6, s=4.0):
        """A round bar between two local points."""
        a, b = np.array(self(*a)), np.array(self(*b))
        beam(mat, a, b, r, n, s)

    def sign(self, mat, x, y, z, w, h, uv=(0, 0, 1, 1)):
        """An upright picture facing -y."""
        face(mat, [self(x - w / 2, y, z), self(x + w / 2, y, z), self(x + w / 2, y, z + h), self(x - w / 2, y, z + h)],
             [(uv[0], uv[1]), (uv[2], uv[1]), (uv[2], uv[3]), (uv[0], uv[3])])

    def arch(self, mat, x, y, z, w, h, pointed=False, s=4.0):
        """An upright dark or glazed arch facing -y."""
        pts = [(x - w / 2, z), (x + w / 2, z)]
        spring = z + h - w * (0.8 if pointed else 0.5)
        if pointed:
            pts += [(x + w / 2, spring), (x + w * 0.36, spring + w * 0.45), (x, z + h), (x - w * 0.36, spring + w * 0.45), (x - w / 2, spring)]
        else:
            pts += [(x + w / 2 * math.cos(math.pi * i / 8), spring + w / 2 * math.sin(math.pi * i / 8)) for i in range(9)]
        face(mat, [self(q, y, r) for q, r in pts], [(q / s, r / s) for q, r in pts])


def beam(mat, a, b, r, n=6, s=4.0):
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = b - a
    L = np.linalg.norm(d)
    if L < 1e-6:
        return
    d /= L
    e = np.cross(d, (0, 0, 1.0) if abs(d[2]) < 0.9 else (1.0, 0, 0))
    e /= np.linalg.norm(e)
    f = np.cross(d, e)
    ring = [e * math.cos(2 * math.pi * i / n) + f * math.sin(2 * math.pi * i / n) for i in range(n)]
    for i in range(n):
        p, q = ring[i] * r, ring[(i + 1) % n] * r
        face(mat, [tuple(a + p), tuple(a + q), tuple(b + q), tuple(b + p)], [(0, 0), (1, 0), (1, L / s), (0, L / s)])
    if r >= 0.14:
        face(mat, [tuple(a + p * r) for p in ring[::-1]], [(0, 0)] * n)
        face(mat, [tuple(b + p * r) for p in ring], [(0, 0)] * n)


# ----------------------------------------------------------------------------- streets

ROAD_TILE, PAVE_TILE = 7.0, 3.6


def lay_ground():
    ground("Road", P.ROAD_LAND.difference(P.RED), 0.0, ROAD_TILE)
    ground("RoadRed", P.RED, 0.0, ROAD_TILE)
    ground("Paving", P.PAVING, K, PAVE_TILE)
    ground("Grass", P.GRASS, K - 0.03, 6.0)
    ground("Gravel", P.PATHS, K - 0.01, 4.0)
    ground("Gravel", P.PARADE, K - 0.01, 5.0)
    # kerbs: wherever tarmac meets anything else
    edge = unary_union(P.lines(P.ROAD_LAND.boundary)).difference(P.REGION.boundary.buffer(0.1)).difference(P._deck.buffer(0.05))
    solid = prep(P.ROAD_LAND)
    for l in P.lines(edge):
        c = list(l.coords)
        for p, q in zip(c, c[1:]):
            L = math.dist(p, q)
            if L < 0.02:
                continue
            m = ((p[0] + q[0]) / 2 + (q[1] - p[1]) / L * 0.05, (p[1] + q[1]) / 2 - (q[0] - p[0]) / L * 0.05)
            if not solid.contains(Point(m)):      # the road must be on the right
                p, q = q, p
            wall("Concrete", p, q, 0.0, K, 0, 2.0, 2.0)
    # the lake: paved shore, shallow bed, water
    ground("Gravel", P.LAKE.buffer(0.5), -0.10, 4.0)
    with group("A"):
        flat("PondWater", P.LAKE, -0.01, 20.0)
        flat("Water", P.RIVER.buffer(1.5), P.WATER_Z, 40.0)
        for g in P.RIVER_FAR:
            flat("Water", g, P.WATER_Z, 40.0)
    for p, q in ring_edges(P.LAKE):
        wall("Concrete", q, p, -0.10, K - 0.03, 0, 2.0, 2.0)
    with group("F"):       # the rest of London stands on this
        far = rect(-3200, -3200, 3600, 3300).difference(P.REGION).difference(unary_union(P.RIVER_FAR + [P.RIVER]))
        flat("Paving", far, K - 0.02, PAVE_TILE * 4)
        for g in P.RIVER_FAR:
            for p, q in ring_edges(g):
                m = Point((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
                if P.REGION.buffer(-1).contains(m) or P.RIVER.buffer(2).contains(m):
                    continue
                wall("Quay", q, p, P.WATER_Z - 1, 1.0, 0, 4.0, 4.0)


def lay_embankment():
    """Granite river walls with a parapet you can lean on, and an invisible one you can't jump."""
    bank = LineString(orient(P.RIVER).exterior.coords)
    inside = P.REGION.buffer(0.5)
    for l in P.lines(bank.intersection(inside).difference(P._deck.buffer(0.2))):
        c = list(l.coords)
        back = P.offset(c, -0.55)                     # the river is on the left, so the land side is to the right
        with group("R"):
            u = 0.0
            for (p, q), (r, s) in zip(zip(c, c[1:]), zip(back, back[1:])):
                L = math.dist(p, q)
                if L < 0.02:
                    continue
                wall("Quay", q, p, P.WATER_Z - 1.5, 1.2, u, 4.0, 4.0)
                wall("Quay", r, s, 0.0, 1.2, u, 4.0, 4.0)
                face("Quay", [(p[0], p[1], 1.2), (r[0], r[1], 1.2), (s[0], s[1], 1.2), (q[0], q[1], 1.2)], [(u, 0), (u, 0.14), (u + L / 4, 0.14), (u + L / 4, 0)])
                u += L / 4
        with group("C"):
            for r, s in zip(back, back[1:]):
                wall("Bank", r, s, 0.0, 9.0)


def lay_lines():
    W, Y = "PaintWhite", "PaintYellow"

    def strip(mat, pts, width, z=0.012):
        l, r = P.offset(pts, width / 2), P.offset(pts, -width / 2)
        for a, b, c, d in zip(r, r[1:], l[1:], l):
            face(mat, [(p[0], p[1], P.ground_z(*p) + z) for p in (a, b, c, d)], [(0, 0), (1, 0), (1, 1), (0, 1)])

    def dashes(mat, pts, width, on, off):
        g = LineString(pts)
        t = off / 2
        while t + on < g.length:
            strip(mat, P.cut_line(g, t, t + on), width)
            t += on + off

    for r in P.CARS:
        mid, w = r["mid"], r["w"]
        L = LineString(mid).length
        if L < 8:
            continue
        # over the bridges the line needs enough points to follow the hump
        g = LineString(mid)
        if any(b.name == r["n"] for b in P.BRIDGES):
            mid = [g.interpolate(i * L / max(1, int(L // 6))).coords[0] for i in range(int(L // 6) + 1)]
        if r["ow"]:
            for k in range(1, r["l"]):
                dashes(W, P.offset(mid, -w / 2 + w / r["l"] * k), 0.1, 2.0, 4.0)
        elif r["l"] == 2:
            wide = r["n"] in P.RESERVED
            if wide:                                        # hatched down the middle, where the memorials stand
                for o in (-2.3, 2.3):
                    strip(W, P.offset(mid, o), 0.12)
            else:
                dashes(W, mid, 0.15, 4.0, 2.0)
            for o in (-5.6, 5.6) if wide else (-w / 4, w / 4):
                dashes(W, P.offset(mid, o), 0.1, 2.0, 4.0)
        elif w > 6:
            dashes(W, mid, 0.1, 2.0, 4.0)
        if w >= 9.5:
            for s in (-1, 1):
                for o in (w / 2 - 0.28, w / 2 - 0.46):
                    strip(Y, P.offset(mid, s * o), 0.08)
        else:
            for s in (-1, 1):
                strip(Y, P.offset(mid, s * (w / 2 - 0.28)), 0.08)
    # stop lines, and crossings between rows of studs
    for (cx, cy), d, hw, arm in P.CROSSINGS:
        n = (-d[1], d[0])
        at = lambda along, across: (cx + d[0] * along + n[0] * across, cy + d[1] * along + n[1] * across)
        for along in (-1.5, 1.5):
            k = int(hw * 2 / 0.7)
            for i in range(k):
                o = -hw + 0.35 + i * 0.7
                strip(W, [at(along - 0.07, o), at(along + 0.07, o)], 0.14)
        if arm.road["ow"]:
            if not arm.start:
                strip(W, [at(2.6, -hw + 0.4), at(2.6, hw - 0.4)], 0.3)
        else:                                             # traffic arrives against d, on its own left: +n's far side
            strip(W, [at(2.6, 0.1), at(2.6, -(hw - 0.4))] if False else [at(2.6, -0.1), at(2.6, -(hw - 0.4))], 0.3)


# ----------------------------------------------------------------------------- bridges

def build_bridge(b, paint, pier_mat):
    f = Frame(b.a[0], b.a[1], math.atan2(b.u[1], b.u[0]))
    half, cw = b.deck / 2, b.width / 2
    N = 48
    S = [-4 + (b.L + 8) * i / N for i in range(N + 1)]
    S = sorted(set([0.0, b.L] + S))
    for s0, s1 in zip(S, S[1:]):
        z0, z1 = b.z(s0), b.z(s1)

        def slab(mat, o0, o1, dz, sc):
            pts = [f(s0, o0, z0 + dz), f(s1, o0, z1 + dz), f(s1, o1, z1 + dz), f(s0, o1, z0 + dz)]
            face(mat, pts, [(p[0] / sc, p[1] / sc) for p in pts])
        slab("Road", -cw, cw, 0.0, ROAD_TILE)
        slab("Paving", cw, half, K, PAVE_TILE)
        slab("Paving", -half, -cw, K, PAVE_TILE)
        for s, o in ((1, cw), (-1, -cw)):               # kerbs face the carriageway
            p, q = f(s0, o), f(s1, o)
            if s > 0:
                face("Concrete", [(p[0], p[1], z0), (q[0], q[1], z1), (q[0], q[1], z1 + K), (p[0], p[1], z0 + K)], [(0, 0), (1, 0), (1, .1), (0, .1)])
            else:
                face("Concrete", [(q[0], q[1], z1), (p[0], p[1], z0), (p[0], p[1], z0 + K), (q[0], q[1], z1 + K)], [(0, 0), (1, 0), (1, .1), (0, .1)])
        for s in (1, -1):                               # parapets: inner face, outer face, top
            o, i = s * half, s * (half - 0.35)
            q = [f(s0, i, z0 + K), f(s1, i, z1 + K), f(s1, i, z1 + 1.25), f(s0, i, z0 + 1.25)]
            uv = [(s0 / 3, 0), (s1 / 3, 0), (s1 / 3, .4), (s0 / 3, .4)]
            face(paint, q if s > 0 else q[::-1], uv if s > 0 else uv[::-1])
            q = [f(s0, i, z0 + 1.25), f(s1, i, z1 + 1.25), f(s1, o, z1 + 1.25), f(s0, o, z0 + 1.25)]
            face(paint, q if s > 0 else q[::-1], uv)
            if 0 <= s0 < b.L:
                q = [f(s0, i), f(s1, i)] if s < 0 else [f(s1, i), f(s0, i)]
                with group("C"):
                    wall("Bank", q[1], q[0], 0.0, 9.0)
    # arches between granite piers
    span = b.L / b.spans
    pier = 3.2
    for k in range(b.spans):
        a0, a1 = k * span + pier / 2, (k + 1) * span - pier / 2
        M = 14
        xs = [a0 + (a1 - a0) * i / M for i in range(M + 1)]

        def soffit(x):
            t = 2 * (x - a0) / (a1 - a0) - 1
            crown = b.z((a0 + a1) / 2) - 1.1
            spring = P.WATER_Z + 1.5
            return spring + (crown - spring) * math.sqrt(max(0.0, 1 - t * t))
        for x0, x1 in zip(xs, xs[1:]):
            h0, h1 = soffit(x0), soffit(x1)
            for s in (1, -1):
                o = s * half
                for lo0, lo1, hi0, hi1, mat, out in ((h0, h1, h0 + 0.7, h1 + 0.7, paint, 0.25), (h0 + 0.7, h1 + 0.7, b.z(x0) + 1.25, b.z(x1) + 1.25, paint, 0.0)):
                    lo0, lo1 = min(lo0, hi0), min(lo1, hi1)
                    q = [f(x0, o + s * out, lo0), f(x1, o + s * out, lo1), f(x1, o + s * out, hi1), f(x0, o + s * out, hi0)]
                    face(mat, q if s < 0 else q[::-1], [(x0 / 3, lo0 / 3), (x1 / 3, lo1 / 3), (x1 / 3, hi1 / 3), (x0 / 3, hi0 / 3)][::1 if s < 0 else -1])
                q = [f(x0, o + s * .25, h0 + .7), f(x1, o + s * .25, h1 + .7), f(x1, o, h1 + .7), f(x0, o, h0 + .7)]
                face(paint, q if s < 0 else q[::-1], [(0, 0)] * 4)
            q = [f(x0, -half - .25, h0), f(x0, half + .25, h0), f(x1, half + .25, h1), f(x1, -half - .25, h1)]
            face(paint, q, [(0, x0 / 4), (6, x0 / 4), (6, x1 / 4), (0, x1 / 4)])
        if paint == "BridgeGreen":                       # the Gothic openings in Westminster Bridge's spandrels
            for x in (a0 + 2.2, a0 + 4.0, a1 - 4.0, a1 - 2.2):
                top = b.z(x) - 0.55
                r = min(1.0, (top - soffit(x) - 0.8) / 2)
                if r > 0.35:
                    for s in (1, -1):
                        c = [f(x + r * math.cos(2 * math.pi * i / 10), s * (half + 0.02), top - r + r * math.sin(2 * math.pi * i / 10)) for i in range(10)]
                        face("CastIron", c if s < 0 else c[::-1], [(0, 0)] * 10)
    for k in range(b.spans + 1):
        x = k * span
        w = pier / 2 if 0 < k < b.spans else 2.4
        top = b.z(x) + 1.3
        f.box(pier_mat, x - w, -half - 1.6, P.WATER_Z - 1.5, x + w, half + 1.6, P.WATER_Z + 1.8)
        for s in (1, -1):
            g = Frame(*f(x, s * (half + 0.6))[:2], f.a)
            g.prism(pier_mat, 0, 0, [(P.WATER_Z - 1.5, w + 0.2), (P.WATER_Z + 1.8, w + 0.2), (P.WATER_Z + 2.4, 1.3), (top, 1.3)], 8)
            if paint == "BridgeGreen":                   # triple lanterns
                g.prism(paint, 0, 0, [(top, 0.5), (top + 0.5, 0.35), (top + 0.9, 0.16), (top + 3.6, 0.10)], 8)
                for dx, dz in ((0, 4.0), (-0.75, 3.2), (0.75, 3.2)):
                    if dx:
                        g.beam(paint, (0, 0, top + 2.9), (dx, 0, top + dz - 0.25), 0.05)
                    g.prism("LanternGlow", dx, 0, [(top + dz - 0.3, 0.16), (top + dz + 0.25, 0.26)], 6)
                    g.prism(paint, dx, 0, [(top + dz + 0.25, 0.3), (top + dz + 0.6, 0.0)], 6)
            elif k in (0, b.spans):                      # Lambeth Bridge's obelisks
                g.box(pier_mat, -1.4, -1.4, 0, 1.4, 1.4, top + 1.2)
                g.prism(pier_mat, 0, 0, [(top + 1.2, 1.0), (top + 8.5, 0.55), (top + 9.2, 0.0)], 4)
                g.ball("Gold", 0, 0, top + 9.6, 0.5, 0.5, 0.7)


def hungerford_bridge():
    """The railway bridge into Charing Cross, between the white masts of the Golden Jubilee footbridges."""
    a, b = P.ss_line if hasattr(P, "ss_line") else ((166, 684), (470, 520))
    f = Frame(a[0], a[1], math.atan2(b[1] - a[1], b[0] - a[0]))
    L = math.dist(a, b)
    f.box("CastIron", 0, -8, 5.0, L, 8, 6.6, bottom=True)
    for s in (-8, 8):
        n = int(L // 9)
        for i in range(n):
            x0, x1 = L * i / n, L * (i + 1) / n
            f.beam("CastIron", (x0, s, 6.6), (x1, s, 13.0), 0.22, 4)
            f.beam("CastIron", (x1, s, 6.6), (x0, s, 13.0), 0.22, 4)
            f.beam("CastIron", (x0, s, 6.6), (x0, s, 13.0), 0.3, 4)
        f.box("CastIron", 0, s - 0.35, 12.7, L, s + 0.35, 13.4)
    for i in range(1, 7):
        x = L * i / 7
        for s in (-1, 1):
            f.prism("Quay", x, s * 6, [(P.WATER_Z - 1.5, 2.4), (5.0, 2.2)], 10)
            foot, head = (x, s * 14.5, -1.0), (x + 1.5, s * 19.0, 27.0)
            f.beam("WhiteSteel", foot, head, 0.45, 8)
            for k in range(-4, 5):
                f.beam("WhiteSteel", (x + 1.4, s * 18.6, 25.0), (x + k * 5.2, s * 11.0, 6.4), 0.05, 3)
    for s in (-1, 1):
        f.box("Concrete", 0, s * 13 - 2.35, 5.6, L, s * 13 + 2.35, 6.1, bottom=True)
        for o in (-2.3, 2.3):
            f.box("MetalGrey", 0, s * 13 + o - 0.03, 6.1, L, s * 13 + o + 0.03, 7.2)


# ----------------------------------------------------------------------------- buildings

SHOPS = {"Victoria Street", "Strand", "Piccadilly", "Haymarket", "Jermyn Street", "St James's Street", "Pall Mall East", "Strutton Ground", "Tothill Street", "Broadway", "Wilton Road", "Vauxhall Bridge Road",
         "Buckingham Palace Road", "Bridge Street", "Parliament Street", "Northumberland Avenue", "Villiers Street", "Charing Cross Road", "Regent Street St James's", "Duke Street St James's", "Bury Street", "Artillery Row",
         "Horseferry Road", "Caxton Street", "Palmer Street", "Petty France", "Craven Street", "York Road", "Charles II Street", "Cockspur Street", "Rochester Row", "Marsham Street", "Dover Street", "Albemarle Street"}
NO_SHOPS = {"FacadeGothic", "FacadeAbbey", "FacadeBanded", "FacadeTower"}
_shop = unary_union([r["g"].buffer(r["w"] / 2 + 8.5) for r in P.ROADS if r["n"] in SHOPS])
_shop_p = prep(_shop)
_whitehall = prep(Polygon([(-345, 60), (20, 60), (60, 420), (-60, 640), (-345, 640)]))
SHOP_H = 4.0


def facade(style, p, q, z0, z1, floors_from=0.0, seed=0):
    """One wall of windows: whole bays, whole floors, and plain wall where there's no room for a window."""
    bay, fh = FACADES[style]
    L = math.dist(p[:2], q[:2])
    h = z1 - z0
    if L < 0.05 or h < 0.05:
        return
    floors = max(1, round(h / fh)) if h > fh * 0.55 else 0
    if L < bay * 0.62 or floors == 0:
        w = min(L / (bay * 8), 0.055)
        u0 = (seed % 8) / 8 - w / 2
        face(style, [(p[0], p[1], z0), (q[0], q[1], z0), (q[0], q[1], z1), (p[0], p[1], z1)],
             [(u0, z0 / (fh * 8)), (u0 + w, z0 / (fh * 8)), (u0 + w, z1 / (fh * 8)), (u0, z1 / (fh * 8))])
        return
    n = max(1, round(L / bay))
    u0, v0 = (seed % 8) / 8, floors_from / 8
    face(style, [(p[0], p[1], z0), (q[0], q[1], z0), (q[0], q[1], z1), (p[0], p[1], z1)],
         [(u0, v0), (u0 + n / 8, v0), (u0 + n / 8, v0 + floors / 8), (u0, v0 + floors / 8)])


def shopfront(p, q):
    L = math.dist(p[:2], q[:2])
    n = max(1, round(L / 4.2))
    for k in range(n):
        a = (p[0] + (q[0] - p[0]) * k / n, p[1] + (q[1] - p[1]) * k / n)
        b = (p[0] + (q[0] - p[0]) * (k + 1) / n, p[1] + (q[1] - p[1]) * (k + 1) / n)
        i = rnd.randrange(8)
        u, w = (i % 4) * 0.25, 0.5 if i < 4 else 0.0
        face("Shopfront", [(*a, 0.0), (*b, 0.0), (*b, SHOP_H), (*a, SHOP_H)], [(u, w), (u + 0.25, w), (u + 0.25, w + 0.5), (u, w + 0.5)])


def longest_axis(g):
    r = g.minimum_rotated_rectangle
    if r.geom_type != "Polygon":
        return (g.centroid.x, g.centroid.y), (1.0, 0.0), 1.0, 1.0
    c = list(r.exterior.coords)
    a, b = np.subtract(c[1], c[0]), np.subtract(c[2], c[1])
    la, lb = np.linalg.norm(a), np.linalg.norm(b)
    d, L, W = (a / la, la, lb) if la >= lb else (b / lb, lb, la)
    return (r.centroid.x, r.centroid.y), tuple(d), L, W


CUTS = []            # where the last roof() folds: walls are split there so gables meet it exactly


def roof(g, b, z, rh, shape):
    """The shapes OpenStreetMap records: gabled, hipped, pyramid, lean-to, dome. Returns the wall-top height at a point."""
    CUTS.clear()
    mat = {"FacadeGothic": "LeadRoof", "FacadeAbbey": "LeadRoof", "FacadeTower": "LeadRoof", "FacadeBanded": "RoofSlate"}.get(b["s"], "RoofSlate")
    c, d, L, W = longest_axis(g)
    if shape in (3, 7) or (shape == 5 and len(g.exterior.coords) < 6):      # pyramid, spire
        apex = (g.centroid.x, g.centroid.y, z + rh)
        for p, q in ring_edges(Polygon(g.exterior)):
            w = math.dist(p, q)
            face(mat if rh < 9 or b["s"] not in ("FacadeGothic", "FacadeAbbey") else TRIM[b["s"]], [(*p, z), (*q, z), apex], [(0, 0), (w / 4, 0), (w / 8, math.hypot(rh, W / 2) / 4)])
        return lambda x, y: z
    if shape == 5:                                                          # dome
        cx, cy = g.centroid.x, g.centroid.y
        ring = list(orient(g).exterior.coords)
        M = 5
        for k in range(M):
            t0, t1 = math.pi / 2 * k / M, math.pi / 2 * (k + 1) / M
            for p, q in zip(ring, ring[1:]):
                at = lambda s, t: (cx + (s[0] - cx) * math.cos(t), cy + (s[1] - cy) * math.cos(t), z + rh * math.sin(t))
                pts = [at(p, t0), at(q, t0), at(q, t1), at(p, t1)]
                if k == M - 1:
                    pts = pts[:3]
                face("DomeGreen" if b["s"] == "FacadeBanded" else "LeadRoof", pts, [(0, k), (1, k), (1, k + 1), (0, k + 1)][:len(pts)])
        return lambda x, y: z
    if shape == 4 and b.get("rd") is not None:                              # lean-to, falling towards rd degrees
        a = math.radians(b["rd"])
        dx, dy = math.sin(a), math.cos(a)
        t = [p[0] * dx + p[1] * dy for p in g.exterior.coords]
        lo, hi = min(t), max(t)
        height = lambda x, y: z + rh * (hi - (x * dx + y * dy)) / max(0.01, hi - lo)
        pieces = [g]
    else:                                                                   # gabled; the ridge follows the long side unless told otherwise
        if b.get("rd") == -2:
            d, W = (-d[1], d[0]), L
        nx, ny = -d[1], d[0]
        half = max(abs((p[0] - c[0]) * nx + (p[1] - c[1]) * ny) for p in g.exterior.coords)
        hipped = shape == 2
        along = max(abs((p[0] - c[0]) * d[0] + (p[1] - c[1]) * d[1]) for p in g.exterior.coords)

        def height(x, y):
            s = 1 - abs((x - c[0]) * nx + (y - c[1]) * ny) / half
            if hipped:
                s = min(s, (along - abs((x - c[0]) * d[0] + (y - c[1]) * d[1])) / half)
            return z + rh * max(0.0, min(1.0, s))
        R = 500
        cuts = [LineString([(c[0] - d[0] * R, c[1] - d[1] * R), (c[0] + d[0] * R, c[1] + d[1] * R)])]
        if hipped:
            for s in (1, -1):
                tip = (c[0] + d[0] * s * (along - half), c[1] + d[1] * s * (along - half))
                for k in (1, -1):
                    cuts.append(LineString([tip, (tip[0] + (d[0] * s + nx * k) * R, tip[1] + (d[1] * s + ny * k) * R)]))
        CUTS.extend(cuts)
        pieces = [g]
        for cut in cuts:
            nxt = []
            for p in pieces:
                try:
                    nxt += P.parts(split(p, cut)) or [p]
                except Exception:
                    nxt.append(p)
            pieces = nxt
    for p in pieces:
        flat(mat, p, height, 4.0)
    return height


def cornice(g, mat, z, out, drop, rise):
    """A stone ledge running round the outside of a building."""
    o = g.buffer(out, join_style=2, mitre_limit=2.0)
    if o.geom_type != "Polygon":
        return
    o = Polygon(o.exterior)
    ring = o.difference(Polygon(g.exterior))
    for p, q in ring_edges(o):
        wall(mat, p, q, z - drop, z + rise, 0, 2.0, 2.0)
    flat(mat, ring, z - drop, 2.0, down=True)
    flat(mat, ring, z + rise, 2.0)


PINNACLES = []


def build(b):
    g = b["g"]
    z0, top = float(b.get("b", 0)), float(b["h"])
    style, shape = b["s"], b.get("rs", 0)
    rh = float(b.get("rh", 3.0)) if shape in (1, 2, 3, 4, 5, 7) else 0.0
    if top - rh < z0 + 0.3:
        rh = max(0.0, (top - z0) * 0.65)
    z = top - rh
    arch = b.get("arch")
    for g in P.parts(b["g"]):
        g = orient(g.simplify(0.05))
        area = g.area
        seed = int(abs(g.centroid.x * 3 + g.centroid.y * 7))
        ornate = style in ("FacadePortland", "FacadeStone", "FacadeStucco", "FacadeStock", "FacadeRed", "FacadeBanded") and z0 == 0 and 8 < z < 48 and area > 70
        # terraces: some have pitched slate roofs of their own
        own_roof = not shape and style in ("FacadeStock", "FacadeRed", "FacadeStucco") and area < 260 and len(g.exterior.coords) <= 7 and not g.interiors and rnd.random() < 0.5
        height = lambda x, y: z
        flat_top = True
        if shape in (1, 2, 3, 4, 5, 7) and rh > 0:
            flat_top = False
            height = roof(g, b, z, rh, shape)
        elif own_roof:
            c, d, L, W = longest_axis(g)
            flat_top = False
            height = roof(g, b, z, min(4.0, W * 0.32), 1)
        if flat_top:
            flat("LeadRoof" if style in ("FacadeGothic", "FacadeAbbey") else "RoofFlat", g, z, 6.0)
        if z0 > 0.5:
            flat(TRIM[style], g, z0, 4.0, down=True)
        base = g
        lift = 0.0
        if arch is not None:                             # a street goes through: raise the walls over it
            lift = 6.4
            base = g.difference(arch)
            flat("Concrete", g.intersection(arch), lift, 4.0, down=True)
        par = 1.0 if flat_top and z0 == 0 and z > 6 and area > 25 else 0.0
        for level, body in ((0, base), (1, g)) if arch is not None else ((None, g),):
            for piece in P.parts(body):
                for k, (p, q) in enumerate(ring_edges(piece)):
                    lo, hi = (z0, z) if level is None else ((0.0, lift) if level == 0 else (lift, z))
                    L = math.dist(p, q)
                    if L < 0.05:
                        continue
                    mid = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
                    if level in (None, 0) and lo == 0 and hi > 6 and L > 3 and style not in NO_SHOPS and _shop_p.contains(Point(mid)) and not _whitehall.contains(Point(mid)):
                        nx, ny = (q[1] - p[1]) / L, -(q[0] - p[0]) / L
                        if _shop.contains(Point(mid[0] + nx * 3, mid[1] + ny * 3)):
                            shopfront(p, q)
                            lo = SHOP_H
                            facade(style, p, q, lo, hi, 1, seed)
                            wall(TRIM[style], p, q, lo - 0.05, lo + 0.3, 0, 2, 2)
                        else:
                            facade(style, p, q, lo, hi, 0, seed)
                    else:
                        facade(style, p, q, lo, hi, 0, seed)
                    if level != 0:
                        ts = [0.0, 1.0]
                        for cut in (CUTS if not flat_top else ()):
                            x = LineString([p, q]).intersection(cut)
                            if x.geom_type == "Point" and not x.is_empty:
                                ts.append(math.dist(p, (x.x, x.y)) / L)
                        ts = sorted(ts)
                        hs = [height(p[0] + (q[0] - p[0]) * s, p[1] + (q[1] - p[1]) * s) for s in ts]
                        if not flat_top and max(hs) > z + 0.02:        # gable ends and the high side of lean-tos
                            for s0, s1, h0, h1 in zip(ts, ts[1:], hs, hs[1:]):
                                if s1 - s0 > 1e-4 and max(h0, h1) > z + 0.01:
                                    m0, m1 = (p[0] + (q[0] - p[0]) * s0, p[1] + (q[1] - p[1]) * s0), (p[0] + (q[0] - p[0]) * s1, p[1] + (q[1] - p[1]) * s1)
                                    pts, k0, k1 = [(*m0, z), (*m1, z)], h0 - z, h1 - z
                                    mat = TRIM[style] if style in NO_SHOPS else style
                                    if k1 > 0.005:
                                        pts.append((*m1, h1))
                                    if k0 > 0.005:
                                        pts.append((*m0, h0))
                                    face(mat, pts, [(0, 0), (0.04, 0), (0.04, 0.02), (0, 0.02)][:len(pts)])
                        elif par:
                            wall(TRIM[style], p, q, z, z + par, 0, 2.0, 2.0)
        if par:
            inner = g.buffer(-0.35, join_style=2)
            for piece in P.parts(inner):
                for p, q in ring_edges(piece):
                    wall(TRIM[style], q, p, z, z + par, 0, 2.0, 2.0)
            flat(TRIM[style], g.difference(inner), z + par, 2.0)
        if ornate:
            cornice(g, TRIM[style], z, 0.45, 0.55, 0.12)
            if style in ("FacadePortland", "FacadeStone") and z > 16:
                cornice(g, TRIM[style], 4.35, 0.18, 0.25, 0.1)
        # things on roofs
        if flat_top and z0 == 0 and area > 160 and style not in NO_SHOPS and z > 9:
            x0, y0, x1, y1 = g.bounds
            _, d, _, _ = longest_axis(g)
            inn = prep(g.buffer(-3.2))
            for _ in range(min(7, 1 + int(area / 260))):
                x, y = rnd.uniform(x0, x1), rnd.uniform(y0, y1)
                if inn.contains(Point(x, y)):
                    w, l, h = rnd.uniform(1.2, 3), rnd.uniform(1.4, 4), rnd.uniform(1.0, 2.8)
                    Frame(x, y, math.atan2(d[1], d[0]), z).box(rnd.choice(["MetalGrey", "MetalGrey", "Concrete", "RoofSlate"]), -l / 2, -w / 2, 0, l / 2, w / 2, h, 2.0)
        if style in ("FacadeStock", "FacadeRed", "FacadeStucco") and 8 < z < 30 and 40 < area < 900 and z0 == 0:
            c, d, L, W = longest_axis(g)
            for s in ((-1, 1) if L > 9 else (1,)):
                x, y = c[0] + d[0] * s * (L / 2 - 1.0), c[1] + d[1] * s * (L / 2 - 1.0)
                if g.contains(Point(x, y)):
                    f = Frame(x, y, math.atan2(d[1], d[0]), z)
                    h = 2.4 + (min(4.0, W * 0.32) if own_roof else 0)
                    f.box("BrickRed" if style == "FacadeRed" else "BrickStock", -0.45, -1.3, 0, 0.45, 1.3, h, 1.8)
                    for k in range(3):
                        f.prism("ChimneyPot", 0, -0.8 + k * 0.8, [(h, 0.16), (h + 0.6, 0.13)], 6)
        if style in ("FacadeGothic", "FacadeAbbey") and z > 13 and area > 12:
            c = list(g.exterior.coords)
            for p, q in zip(c, c[1:]):
                L = math.dist(p, q)
                n = max(1, int(L // 7.8))
                for i in range(n):
                    PINNACLES.append((p[0] + (q[0] - p[0]) * i / n, p[1] + (q[1] - p[1]) * i / n, z, style))


def raise_pinnacles():
    """Parliament and the Abbey bristle: a pinnacle wherever a parapet turns, and every few metres between."""
    from shapely import STRtree
    tall = [b for b in P.BUILDINGS if b["s"] in ("FacadeGothic", "FacadeAbbey")]
    tree = STRtree([b["g"] for b in tall])
    seen = set()
    n = 0
    for x, y, z, style in sorted(PINNACLES, key=lambda t: -t[2]):
        key = (round(x / 3.2), round(y / 3.2))
        if key in seen:
            continue
        pt = Point(x, y)
        if any(tall[i]["h"] - tall[i].get("rh", 0) * (1 if tall[i].get("rs") else 0) > z + 1.0 and tall[i]["g"].buffer(-0.4).contains(pt) for i in tree.query(pt)):
            continue
        seen.add(key)
        n += 1
        s = 0.55 if z < 30 else 0.7
        f = Frame(x, y, PALACE if style == "FacadeGothic" else ABBEY)
        f.prism(TRIM[style], 0, 0, [(z - 2.0, s), (z + 2.0, s * 0.92), (z + 2.0, s * 1.15), (z + 2.3, s * 0.8), (z + 5.2 + s, 0.0)], 4)
    print("pinnacles", n)


# ----------------------------------------------------------------------------- landmarks

def palace_angle():
    """The way Parliament is turned: its river front leans a few degrees off north."""
    g = max((b["g"] for b in P.BUILDINGS if b["s"] == "FacadeGothic"), key=lambda q: q.area)
    _, d, _, _ = longest_axis(g)
    a = math.atan2(d[1], d[0])
    while a > math.pi / 4:
        a -= math.pi / 2
    while a < -math.pi / 4:
        a += math.pi / 2
    return a


PALACE = math.radians(-6.6)
ABBEY = math.radians(-5.5)
CLOCK = (3.55, -3.2)
CLOCK_Z = 54.9


CLOCKS = []      # where the hands go: the middle of each dial, its heading and its size


def elizabeth_tower():
    """96 m to the tip; 12 m square; dials 6.9 m across, 55 m up."""
    f = Frame(*CLOCK, PALACE)
    a = 6.05
    f.prism("Limestone", 0, 0, [(0, a + 0.7), (2.2, a + 0.7), (2.8, a + 0.25), (4.6, a + 0.25), (5.0, a)], 4, cap=False)
    f.prism("FacadeTower", 0, 0, [(5.0, a), (47.0, a)], 4, facade=True, cap=False)
    for sx in (-1, 1):
        for sy in (-1, 1):
            f.prism("Limestone", sx * a, sy * a, [(0, 1.05), (6, 1.05), (6.6, 0.85), (47.0, 0.85)], 8, cap=False)
    for z in (13.0, 24.0, 35.5, 44.5):
        f.prism("Limestone", 0, 0, [(z, a + 0.05), (z + 0.2, a + 0.42), (z + 0.75, a + 0.42), (z + 1.0, a + 0.05)], 4, cap=False)
    # the clock stage
    c = 6.75
    f.prism("Limestone", 0, 0, [(46.6, a), (48.2, c + 0.25), (48.9, c + 0.25), (49.1, c), (60.2, c), (60.4, c + 0.5), (61.2, c + 0.5), (61.4, c - 0.3)], 4)
    f.prism("Gold", 0, 0, [(49.1, c + 0.03), (49.7, c + 0.08), (49.75, c)], 4, cap=False)
    f.prism("Gold", 0, 0, [(60.0, c + 0.05), (60.35, c + 0.35), (60.4, c + 0.3)], 4, cap=False)
    for k in range(4):
        h = Frame(*CLOCK, PALACE + k * math.pi / 2)
        h.sign("ClockDial", 0, -c - 0.10, CLOCK_Z - 4.35, 8.7, 8.7)
        CLOCKS.append(dict(p=P.U(*h(0, -c - 0.20, CLOCK_Z)), r=round(-math.degrees(PALACE) - 90 * k, 2), s=1.0))
        for x in (-5.4, 5.4):
            h.box("Limestone", x - 0.75, -c - 0.35, 49.1, x + 0.75, -c + 0.1, 60.2, 2.0)
            h.box("Gold", x - 0.18, -c - 0.40, 50.4, x + 0.18, -c - 0.2, 59.6, 2.0)
        for i in range(9):                               # belfry openings and their shafts
            x = -5.2 + i * 1.3
            h.box("Limestone", x - 0.2, -5.75, 61.4, x + 0.2, -5.25, 66.0, 2.0)
        for i in range(8):
            h.arch("Limestone", -4.55 + i * 1.3, -5.6, 65.0, 0.95, 1.0, True)
        for i in range(3):                               # gilded dormers on the lower roof
            x = (-2.4, 0, 2.4)[i]
            h.box("CastIron", x - 0.5, -5.2, 67.6, x + 0.5, -3.6, 69.0, 2.0)
            h.sign("Gold", x, -5.24, 67.7, 0.8, 1.2)
        h.beam("Gold", (-5.9, -5.9, 66.6), (5.9, -5.9, 66.6), 0.14, 4)
    f.box("WindowDark", -4.7, -4.7, 61.3, 4.7, 4.7, 66.2)
    f.prism("Limestone", 0, 0, [(65.9, 5.9), (66.2, 6.3), (66.6, 6.3)], 4)
    for sx in (-1, 1):
        for sy in (-1, 1):
            f.prism("Limestone", sx * 6.4, sy * 6.4, [(60.4, 0.85), (66.8, 0.8), (67.0, 1.0), (67.4, 0.6), (71.6, 0.0)], 8)
            f.ball("Gold", sx * 6.4, sy * 6.4, 71.8, 0.22, 0.22, 0.4, 6, 4)
    f.prism("CastIron", 0, 0, [(66.6, 5.9), (70.0, 4.6), (73.6, 3.55), (73.9, 3.75), (74.3, 3.75)], 4)
    f.box("LanternGlow", -2.4, -2.4, 74.3, 2.4, 2.4, 78.6)          # the Ayrton Light burns while Parliament sits
    for k in range(4):
        h = Frame(*CLOCK, PALACE + k * math.pi / 2)
        for i in range(7):
            x = -3.0 + i
            h.box("Gold" if i % 2 == 0 else "CastIron", x - 0.13, -3.1, 74.3, x + 0.13, -2.8, 78.7, 2.0)
    f.prism("CastIron", 0, 0, [(78.6, 3.7), (79.1, 3.7), (80.0, 2.9), (85.0, 1.35), (91.5, 0.28), (92.0, 0.28)], 4)
    f.prism("Gold", 0, 0, [(92.0, 0.5), (92.5, 0.5), (92.8, 0.12), (95.0, 0.08), (96.3, 0.0)], 6)
    f.ball("Gold", 0, 0, 93.6, 0.42, 0.42, 0.42, 8, 5)


def victoria_tower():
    """98.5 m of record store at the other end, with the Sovereign's Entrance in its foot."""
    x, y = -50.8, -267.5
    f = Frame(x, y, PALACE)
    a = 10.6
    f.prism("Limestone", 0, 0, [(0, a + 0.5), (2.5, a + 0.5), (3.0, a)], 4, cap=False)
    f.prism("FacadeTower", 0, 0, [(3.0, a), (84.0, a)], 4, facade=True)
    for z in (18.0, 34.0, 50.0, 66.0, 81.0):
        f.prism("Limestone", 0, 0, [(z, a + 0.02), (z + 0.3, a + 0.5), (z + 1.1, a + 0.5), (z + 1.4, a + 0.02)], 4, cap=False)
    for k in range(4):
        h = Frame(x, y, PALACE + k * math.pi / 2)
        h.arch("Limestone", 0, -a - 0.12, 0, 12.6, 17.2, True)
        h.arch("WindowDark", 0, -a - 0.2, 0, 10.2, 15.6, True)
        for i in (-1, 0, 1):
            h.arch("Limestone", i * 5.6, -a - 0.12, 52.5, 4.6, 27.5, True)
            h.arch("WindowDark", i * 5.6, -a - 0.2, 53.5, 3.5, 25.0, True)
            for m in (-0.6, 0.6):
                h.box("Limestone", i * 5.6 + m - 0.13, -a - 0.3, 53.5, i * 5.6 + m + 0.13, -a - 0.15, 76.0, 2.0)
        for i in range(11):
            h.prism("Limestone", -7.5 + i * 1.5, -a + 0.3, [(84.0, 0.3), (87.0, 0.28), (88.6, 0.0)], 4)
        h.box("Limestone", -8.6, -a, 84.0, 8.6, -a + 0.4, 86.0, 2.0)
    for sx in (-1, 1):
        for sy in (-1, 1):
            f.prism("Limestone", sx * a, sy * a, [(0, 2.35), (3, 2.35), (3.5, 2.1), (86.5, 2.1), (86.8, 2.5), (87.6, 2.5), (87.7, 1.7), (92.5, 1.6), (92.8, 1.95), (93.4, 1.5), (97.8, 0.0)], 8)
            f.ball("Gold", sx * a, sy * a, 98.0, 0.3, 0.3, 0.5, 6, 4)
    f.prism("CastIron", 0, 0, [(84.0, 6.0), (89.0, 3.2), (90.0, 0.5)], 4)
    f.beam("CastIron", (0, 0, 88), (0, 0, 118), 0.22, 8)
    f.ball("Gold", 0, 0, 118.2, 0.4, 0.4, 0.4, 8, 5)
    for back in (0, 1):
        p = [f(0.25, 0, 112.6), f(9.2, 0.6, 112.2), f(9.2, 0.6, 116.6), f(0.25, 0, 117.0)]
        uv = [(0, 0), (1, 0), (1, 1), (0, 1)]
        face("FlagUnion", p[::-1] if back else p, uv[::-1] if back else uv)


def central_tower():
    """The octagonal spire over the Central Lobby, 91.4 m."""
    f = Frame(-7.0, -149.4, PALACE)
    f.prism("FacadeTower", 0, 0, [(22, 9.0), (40, 9.0)], 8, facade=True)
    f.prism("Limestone", 0, 0, [(39.6, 9.05), (40.2, 9.5), (41.2, 9.5), (41.3, 8.0), (46.0, 6.2)], 8)
    f.prism("FacadeTower", 0, 0, [(44, 5.6), (60, 5.2)], 8, facade=True)
    f.prism("Limestone", 0, 0, [(59.6, 5.25), (60.3, 5.7), (61.2, 5.6), (62.0, 4.4), (89.0, 0.35), (91.4, 0.0)], 8)
    for i in range(8):
        t = math.pi / 8 + i * math.pi / 4
        f.prism("Limestone", 9.5 * math.cos(t), 9.5 * math.sin(t), [(26, 0.75), (44.5, 0.7), (50.5, 0.0)], 4)
        f.prism("Limestone", 5.9 * math.cos(t), 5.9 * math.sin(t), [(46, 0.5), (63.0, 0.45), (68.0, 0.0)], 4)


def abbey_details():
    """What the outlines can't say: Hawksmoor's towers, the great windows, the north front."""
    f = Frame(-262.4, -140.8, ABBEY)
    for s in (-1, 1):
        for sx in (-1, 1):
            for sy in (-1, 1):
                f.prism("AbbeyStone", sx * 3.9, s * 10.1 + sy * 3.9, [(0, 1.75), (20.0, 1.7), (20.6, 1.5), (34.0, 1.45), (34.5, 1.3), (58.8, 1.25), (59.0, 1.5), (59.6, 1.5)], 4)
                f.prism("AbbeyStone", sx * 3.9, s * 10.1 + sy * 3.9, [(58.5, 0.75), (63.0, 0.65), (63.2, 0.85), (68.6, 0.0)], 4)
    w = Frame(-262.4, -140.8, ABBEY - math.pi / 2)           # faces west
    w.arch("AbbeyStone", 0, -8.3, 11.0, 9.6, 22.5, True)
    w.arch("WindowDark", 0, -8.42, 12.0, 8.2, 20.4, True)
    for i in range(6):
        w.box("AbbeyStone", -3.45 + i * 1.38 - 0.12, -8.55, 12.0, -3.45 + i * 1.38 + 0.12, -8.4, 27.0, 2.0)
    for z in (17.0, 22.5):
        w.box("AbbeyStone", -4.1, -8.55, z, 4.1, -8.4, z + 0.3, 2.0)
    w.arch("AbbeyStone", 0, -8.6, 0, 6.6, 9.4, True)
    w.arch("DoorBlack", 0, -8.7, 0, 4.4, 7.4, True)
    n = Frame(-184.0, -115.6, ABBEY + math.pi)               # the north transept, facing Parliament Square
    n.arch("AbbeyStone", 0, -1.6, 0, 7.4, 12.5, True)
    n.arch("WindowDark", 0, -1.7, 0, 5.4, 10.4, True)
    n.sign("RoseWindow", 0, -1.75, 18.0, 11.5, 11.5)


def london_eye():
    """135 m: rim and 32 capsules turn (they are in the landmarks file); the legs, hub and boarding deck don't."""
    f = Frame(EYE[0], EYE[1], EYE_A)                         # x along the wheel, -y over the river
    H = EYE_H
    for s in (-1, 1):
        f.beam("WhiteSteel", (s * 19.5, 30.0, 0.0), (s * 1.2, 5.0, H), 1.35, 10)
        f.box("Concrete", s * 19.5 - 3, 27, 0, s * 19.5 + 3, 33, 1.4)
    f.beam("WhiteSteel", (0, 6.5, H), (0, -7.0, H), 1.9, 14)
    for s in (-1, 1):
        for o in (0.0, 1.6):
            f.beam("WhiteSteel", (s * 0.8, 5.5, H - 0.5), (s * (4.0 + o), 62.0, 0.0), 0.16, 5)
    f.box("Concrete", -6, 60, 0, 6, 65, 1.6)
    f.box("MetalGrey", -36, -7.5, -1.2, 36, 7.0, 0.3, bottom=True)                     # boarding platform
    for x in range(-30, 31, 12):
        f.prism("Quay", x, -5, [(P.WATER_Z - 1.5, 0.7), (-1.2, 0.7)], 8)
    for x in range(-36, 37, 4):
        for y in (-7.4, 6.9):
            f.box("WhiteSteel", x - 0.05, y - 0.05, 0.3, x + 0.05, y + 0.05, 1.4, 2.0)
    for y in (-7.4, 6.9):
        f.box("WhiteSteel", -36, y - 0.05, 1.35, 36, y + 0.05, 1.45, 2.0)


EYE = (342.4, 291.3)
EYE_A = math.atan2(0.991, 0.133)                              # the wheel runs along the bank
EYE_H, EYE_R = 69.6, 60.5
if P.RIVER.distance(Point(EYE[0] + 20 * math.sin(EYE_A), EYE[1] - 20 * math.cos(EYE_A))) < P.RIVER.distance(Point(EYE[0] - 20 * math.sin(EYE_A), EYE[1] + 20 * math.cos(EYE_A))):
    pass                                                       # -y already points at the river
else:
    EYE_A += math.pi


def nelson():
    x, y = -229.0, 782.2
    f = Frame(x, y, math.radians(8))
    f.prism("Ashlar", 0, 0, [(K, 9.0), (0.55, 9.0), (0.55, 7.6), (0.95, 7.6), (0.95, 6.3), (1.4, 6.3), (1.4, 5.4), (1.9, 5.4)], 4)
    f.prism("Portland", 0, 0, [(1.9, 3.3), (3.0, 3.3), (3.2, 2.9), (10.0, 2.9), (10.2, 3.3), (10.9, 3.3), (11.0, 2.4), (12.2, 2.4)], 4)
    for k in range(4):
        h = Frame(x, y, math.radians(8) + k * math.pi / 2)
        h.box("Bronze", -2.2, -2.98, 4.0, 2.2, -2.85, 8.4, 2.0)
        lion(Frame(*Frame(x, y, math.radians(8) + k * math.pi / 2 + math.pi / 4)(0, -8.9)[:2], math.radians(8) + k * math.pi / 2 + math.pi / 4))
    f.prism("Portland", 0, 0, [(12.2, 1.9), (12.9, 1.75), (13.3, 1.62), (28.0, 1.55), (41.5, 1.32)], 20)
    f.prism("Bronze", 0, 0, [(41.5, 1.35), (42.4, 1.7), (43.6, 1.6), (44.2, 2.1)], 12)
    f.prism("Portland", 0, 0, [(44.2, 2.1), (44.9, 2.1), (45.0, 1.2), (46.4, 1.1)], 4)
    figure(Frame(x, y, math.radians(8), 46.4), "Portland", 5.2, hat=True)


def lion(f):
    """One of Landseer's four, lying on its plinth looking out."""
    f.box("Ashlar", -1.6, -3.4, 0, 1.6, 3.4, 2.7, 2.0)
    z = 2.7
    f.ball("Bronze", 0, 0.9, z + 0.95, 0.95, 2.3, 0.95)
    f.ball("Bronze", 0, -1.3, z + 1.55, 0.95, 1.05, 1.25)
    f.ball("Bronze", 0, -2.0, z + 2.35, 0.72, 0.75, 0.72)
    f.ball("Bronze", 0, -2.65, z + 2.15, 0.36, 0.42, 0.32, 8, 5)
    for s in (-1, 1):
        f.beam("Bronze", (s * 0.6, -1.2, z + 0.28), (s * 0.6, -3.3, z + 0.28), 0.28, 8)
        f.ball("Bronze", s * 0.85, 2.0, z + 0.6, 0.45, 0.9, 0.6, 8, 5)
    f.beam("Bronze", (0.4, 3.0, z + 0.3), (1.3, 1.4, z + 0.2), 0.14, 6)


def figure(f, mat, h=2.2, hat=False, arm=0):
    """A standing figure, h metres tall, facing -y: coat, shoulders, head. Statues are seen from a way off."""
    k = h / 1.85
    f.prism(mat, 0, 0, [(0, 0.24 * k), (0.12 * k, 0.24 * k), (0.8 * k, 0.21 * k), (1.05 * k, 0.24 * k), (1.38 * k, 0.27 * k), (1.52 * k, 0.12 * k), (1.58 * k, 0.09 * k)], 8)
    f.ball(mat, 0, -0.02 * k, 1.71 * k, 0.115 * k, 0.13 * k, 0.155 * k, 8, 6)
    if hat:
        f.lathe(mat, 0, 0, [(1.80 * k, 0.24 * k), (1.84 * k, 0.24 * k), (1.98 * k, 0.05 * k), (1.99 * k, 0.0)], 8, 1.15, 0.6)
    for s in (-1, 1):
        hand = (s * 0.30 * k, -0.16 * k, 0.82 * k) if not (arm == s) else (s * 0.42 * k, -0.45 * k, 1.35 * k)
        f.beam(mat, (s * 0.27 * k, 0, 1.40 * k), hand, 0.075 * k, 6)


def horse(f, mat, k=1.0, rider=True):
    f.ball(mat, 0, 0, 1.45 * k, 0.42 * k, 1.05 * k, 0.48 * k)
    f.beam(mat, (0, -0.8 * k, 1.6 * k), (0, -1.45 * k, 2.35 * k), 0.24 * k, 8)
    f.ball(mat, 0, -1.65 * k, 2.35 * k, 0.17 * k, 0.42 * k, 0.2 * k, 8, 5)
    for x, y in ((-0.25, -0.8), (0.25, -0.75), (-0.25, 0.75), (0.25, 0.8)):
        f.beam(mat, (x * k, y * k, 1.3 * k), (x * k, (y - 0.08) * k, 0), 0.11 * k, 6)
    f.beam(mat, (0, 1.0 * k, 1.6 * k), (0, 1.35 * k, 0.8 * k), 0.09 * k, 6)
    if rider:
        f.prism(mat, 0, 0.05 * k, [(1.7 * k, 0.26 * k), (2.5 * k, 0.24 * k), (2.62 * k, 0.1 * k)], 8)
        f.ball(mat, 0, 0, 2.82 * k, 0.13 * k, 0.15 * k, 0.17 * k, 8, 5)
        for s in (-1, 1):
            f.beam(mat, (s * 0.2 * k, 0, 1.85 * k), (s * 0.5 * k, -0.25 * k, 1.05 * k), 0.11 * k, 6)


def statue(key, facing, kind="stand", plinth=(0.9, 2.4), mat="Bronze", h=2.7, stone="Portland", arm=0):
    x, y = P.LM[key]
    if P.near_building(x, y, 0.8):
        return
    z = P.ground_z(x, y) + K - 0.05
    f = Frame(x, y, math.atan2(facing[1], facing[0]) + math.pi / 2, z)
    w, ph = plinth
    l = w * (1.0 if kind == "stand" else 2.1)
    f.box(stone, -w * 1.3, -l * 1.2, 0, w * 1.3, l * 1.2, 0.35, 2.0)
    f.box(stone, -w, -l, 0.35, w, l, ph, 2.0)
    f.box(stone, -w * 1.12, -l * 1.08, ph - 0.25, w * 1.12, l * 1.08, ph, 2.0)
    g = Frame(x, y, f.a, z + ph)
    if kind == "stand":
        figure(g, mat, h, arm=arm)
    else:
        horse(g, mat, h / 2.0)


def buckingham_palace():
    """The east front: Aston Webb's centre and ends, the balcony, and the railings in front."""
    mx, my = P.LM["memorial"]
    front = [b["g"] for b in P.BUILDINGS if P.Point(-1200, 62).distance(b["g"]) < 2 and b["h"] > 20]
    g = unary_union(front)
    n = np.array([0.795, 0.607])                               # the way it faces
    u = np.array([0.607, -0.795])
    pts = np.array([p for q in P.parts(g) for p in q.exterior.coords])
    d = (pts @ n).max()
    along = pts[(pts @ n) > d - 9] @ u
    mid = (along.min() + along.max()) / 2
    c = n * d + u * mid
    f = Frame(c[0], c[1], math.atan2(n[1], n[0]) + math.pi / 2)     # -y faces the Mall
    half = (along.max() - along.min()) / 2
    for x0, x1 in ((-9.5, 9.5), (-half, -half + 13), (half - 13, half)):
        f.box("FacadePortlandPlain" if False else "Portland", x0, -1.5, 0, x1, 1.0, 5.4)
        f.box("Portland", x0, -1.4, 17.6, x1, 1.0, 19.6)
        k = 6 if x1 - x0 > 15 else 4
        for i in range(k):
            x = x0 + 1.1 + (x1 - x0 - 2.2) * i / (k - 1)
            f.prism("Portland", x, -0.75, [(5.4, 0.72), (6.0, 0.6), (16.6, 0.5), (17.2, 0.72), (17.6, 0.72)], 12)
        pediment(f, "Portland", "LeadRoof", x0 - 0.4, x1 + 0.4, -1.5, 19.6, 4.0 if x1 - x0 > 15 else 2.8, 3)
    f.box("Portland", -5.0, -3.0, 5.4, 5.0, -1.4, 5.8)              # the balcony
    for i in range(21):
        f.box("Portland", -4.9 + i * 0.49 - 0.07, -2.95, 5.8, -4.9 + i * 0.49 + 0.07, -2.8, 6.7, 2.0)
    f.box("Portland", -5.0, -3.0, 6.7, 5.0, -2.7, 6.9)
    for x in (-3.2, 0, 3.2):
        f.arch("WindowDark", x, -1.55, 0, 2.6, 4.6)
        f.box("WindowDark", x - 0.8, -0.05, 5.8, x + 0.8, 0.0, 9.6)
    f.beam("WhiteSteel", (0, 4, 22), (0, 4, 38), 0.14, 6)
    p = [f(0.1, 4, 34.4), f(5.6, 4.3, 34.1), f(5.6, 4.3, 36.9), f(0.1, 4, 37.2)]
    for back in (0, 1):
        uv = [(0, 0), (1, 0), (1, 1), (0, 1)]
        face("FlagUnion", p[::-1] if back else p, uv[::-1] if back else uv)
    # the railings: black, gold-tipped, with three gates open to the Mall
    y = -52.0
    for i in range(int(2 * (half + 4) / 0.55)):
        x = -half - 4 + i * 0.55
        if any(abs(x - gx) < 3.4 for gx in (-26, 0, 26)):
            continue
        q = f(x, y)
        if P.ROAD.contains(Point(q[0], q[1])):
            continue
        f.box("Iron", x - 0.035, y - 0.035, K, x + 0.035, y + 0.035, 3.3, 2.0, top=False)
        f.prism("Gold", x, y, [(3.3, 0.07), (3.7, 0.0)], 4)
    for gx in (-26, 0, 26):
        for s in (-1, 1):
            x = gx + s * 3.9
            f.box("Portland", x - 0.8, y - 0.8, 0, x + 0.8, y + 0.8, 4.6, 2.0)
            f.box("Portland", x - 1.0, y - 1.0, 4.6, x + 1.0, y + 1.0, 5.0, 2.0)
            f.prism("LanternGlow", x, y, [(5.2, 0.3), (6.0, 0.42)], 6)
            f.prism("Iron", x, y, [(6.0, 0.5), (6.6, 0.0)], 6)


def victoria_memorial():
    """25 m of Pentelic marble with a gilded Victory on top."""
    x, y = P.LM["memorial"]
    f = Frame(x, y, math.atan2(0.607, 0.795) + math.pi / 2)
    f.lathe("Marble", 0, 0, [(K, 17.5), (0.6, 17.5), (0.6, 16.6), (1.0, 16.6)], 40)
    with group("A"):
        f.lathe("PondWater", 0, 0, [(0.85, 16.5), (0.86, 13.5)], 40)
    f.lathe("Marble", 0, 0, [(0.9, 13.6), (1.3, 13.6), (1.3, 11.5), (1.75, 11.5), (1.75, 9.8), (2.2, 9.8), (2.2, 6.4), (2.21, 0.0)], 40)
    f.prism("Marble", 0, 0, [(2.2, 4.0), (4.0, 3.7), (4.4, 3.0), (11.5, 2.5), (12.0, 3.0), (12.6, 3.0), (13.0, 1.9), (18.2, 1.5), (18.6, 1.9), (19.2, 1.2)], 4)
    for k in range(4):
        h = Frame(x, y, f.a + k * math.pi / 2)
        figure(Frame(*h(0, -3.9)[:2], h.a, 4.2), "Marble", 4.0)
        g = Frame(*Frame(x, y, f.a + k * math.pi / 2 + math.pi / 4)(0, -10.6)[:2], f.a + k * math.pi / 2 + math.pi / 4, 1.7)
        g.box("Marble", -1.0, -1.6, 0, 1.0, 1.6, 1.6, 2.0)
        figure(Frame(g.x + 0.9 * g.c, g.y + 0.9 * g.s, g.a, 3.3), "Bronze", 2.8)
        g.ball("Bronze", -0.3, 0, 2.5, 0.5, 1.2, 0.8)
    f.ball("Gold", 0, 0, 19.7, 0.7, 0.7, 0.7)
    figure(Frame(x, y, f.a, 20.2), "Gold", 4.2, arm=1)
    for s in (-1, 1):                                               # wings
        p = [f(s * 0.3, 0.35, 23.0), f(s * 2.3, 0.9, 24.6), f(s * 1.5, 0.8, 21.6)]
        face("Gold", p, [(0, 0)] * 3)
        face("Gold", p[::-1], [(0, 0)] * 3)


def admiralty_arch():
    """Aston Webb's screen across the end of The Mall. The map gives the block over the road; this gives it its three arches."""
    over = min((b for b in P.BUILDINGS if b.get("b", 0) > 6), key=lambda b: b["g"].centroid.distance(Point(-278, 668)))
    c = over["g"].centroid
    road = min((r for r in P.ROADS if r["n"] == "The Mall"), key=lambda r: r["g"].distance(c))
    s = road["g"].project(c)
    p, q = road["g"].interpolate(s), road["g"].interpolate(s + 1)
    f = Frame(p.x, p.y, math.atan2(q.y - p.y, q.x - p.x) + math.pi / 2)     # x across the road
    top, w = float(over["b"]), road["w"] / 2 + 0.5
    D = 6.6
    for s in (-1, 1):
        f.box("Portland", s * (w + 1.4) - 1.4, -D, 0, s * (w + 1.4) + 1.4, D, top, 4.0)
        f.box("Portland", s * (w + 1.4) - 1.6, -D - 0.2, 0, s * (w + 1.4) + 1.6, D + 0.2, 1.2, 4.0)
    M = 16
    for x0, x1, spring in ((-w, w, 4.6), (-w - 8.2, -w - 2.8, 6.4), (w + 2.8, w + 8.2, 6.4)):
        r, m = (x1 - x0) / 2, (x0 + x1) / 2
        z = lambda x: spring + (top - 0.5 - spring) * math.sqrt(max(0.0, 1 - ((x - m) / r) ** 2))
        xs = [m - r * math.cos(math.pi * i / M) for i in range(M + 1)]
        for a, b in zip(xs, xs[1:]):
            for y, o in ((-D, 1), (D, -1)):
                quad = [f(a, y, z(a)), f(b, y, z(b)), f(b, y, top), f(a, y, top)]
                face("Portland", quad[::o], [(v_ / 4, h / 4) for v_, h in ((a, z(a)), (b, z(b)), (b, top), (a, top))][::o])
            face("Portland", [f(a, -D, z(a)), f(a, D, z(a)), f(b, D, z(b)), f(b, -D, z(b))], [(0, a / 4), (3, a / 4), (3, b / 4), (0, b / 4)])
    print("Admiralty Arch at", round(p.x), round(p.y))


def pediment(f, mat, slope, x0, x1, y, z, rise, back):
    """A classical gable end standing proud of a building, with a roof running back from it."""
    tri = [(x0, z), (x1, z), ((x0 + x1) / 2, z + rise)]
    face(mat, [f(x, y, h) for x, h in tri], [(x / 4, h / 4) for x, h in tri])
    for a, b in ((tri[1], tri[2]), (tri[2], tri[0])):
        q = [f(a[0], y, a[1]), f(a[0], back, a[1]), f(b[0], back, b[1]), f(b[0], y, b[1])]
        face(slope, q, [(0, 0), (3, 0), (3, 3), (0, 3)])
    face(mat, [f(x0, y, z), f(x0, back, z), f(x1, back, z), f(x1, y, z)], [(0, 0), (3, 0), (3, 3), (0, 3)])


def national_gallery():
    """Wilkins's portico at the head of Trafalgar Square, and the terrace steps."""
    f = Frame(-254.2, 878.0, math.radians(-164.0) + math.pi)        # -y faces the square
    f.a = math.radians(14.5)
    f = Frame(-254.2, 877.8, math.radians(14.5))
    f.box("Portland", -10, -5.2, 0, 10, 3.0, 2.6)
    for i in range(6):
        f.box("Portland", -10 - i * 0.3, -5.2 - (i + 1) * 0.45, 0, 10 + i * 0.3, -5.2 - i * 0.45, 2.6 - (i + 1) * 0.4, 2.0)
    for i in range(8):
        x = -8.9 + i * 2.543
        f.prism("Portland", x, -4.2, [(2.6, 0.72), (3.0, 0.6), (12.6, 0.5), (13.2, 0.75), (13.4, 0.75)], 12)
    f.box("Portland", -10, -5.0, 13.4, 10, 3.0, 15.2, bottom=True)
    pediment(f, "Portland", "LeadRoof", -10.5, 10.5, -5.2, 15.2, 3.7, 6)
    for k in ("fountain1", "fountain2"):
        x, y = P.LM[k]
        g = Frame(x, y)
        g.lathe("Ashlar", 0, 0, [(K, 9.2), (0.85, 9.2), (0.85, 8.5), (0.3, 8.5)], 28)
        with group("A"):
            g.lathe("PondWater", 0, 0, [(0.62, 8.6), (0.63, 0.0)], 28)
        g.lathe("Portland", 0, 0, [(0.3, 1.5), (1.6, 0.9), (2.6, 0.5), (3.0, 2.6), (3.3, 2.7), (3.3, 0.4), (4.6, 0.3), (4.9, 1.2), (5.1, 1.2), (5.1, 0.0)], 20)
    for name, d in (("georgeiv", (-0.25, -1)), ("havelock", (-0.25, -1)), ("napier", (-0.25, -1))):
        statue(name, d, "ride" if name == "georgeiv" else "stand", (1.2, 4.2), h=3.6, stone="Ashlar")


def cenotaph():
    x, y = P.LM["cenotaph"]
    road = min((r for r in P.ROADS if r["n"] in ("Whitehall", "Parliament Street")), key=lambda r: r["g"].distance(Point(x, y)))
    p = road["g"].interpolate(road["g"].project(Point(x, y)))
    q = road["g"].interpolate(road["g"].project(Point(x, y)) + 1)
    f = Frame(p.x, p.y, math.atan2(q.y - p.y, q.x - p.x) + math.pi / 2)
    for w, l, z0, z1 in ((2.5, 4.4, K, 0.45), (2.1, 3.9, 0.45, 0.8), (1.75, 3.3, 0.8, 2.2), (1.5, 2.7, 2.2, 3.2), (1.3, 2.35, 3.2, 8.2), (1.45, 2.5, 8.2, 8.6), (1.15, 2.1, 8.6, 9.6), (0.85, 1.7, 9.6, 10.7)):
        f.box("Portland", -w, -l, z0, w, l, z1, 2.0)
    for s in (-1, 1):
        for k, m in enumerate(("FlagUnion", "FlagUnion", "FlagUnion")):
            yy = -1.4 + k * 1.4
            f.beam("Gold", (s * 1.45, yy, 3.3), (s * 2.0, yy, 6.4), 0.03, 4)
            p4 = [f(s * 1.5, yy - 0.35, 3.6), f(s * 1.5, yy + 0.35, 3.6), f(s * 1.95, yy + 0.35, 6.1), f(s * 1.95, yy - 0.35, 6.1)]
            face(m, p4 if s > 0 else p4[::-1], [(0, 0), (0, 1), (1, 1), (1, 0)] if s > 0 else [(1, 0), (1, 1), (0, 1), (0, 0)])


def islands():
    """Kerbed refuges down the middle of Whitehall, round the memorials that stand there."""
    for key, l in (("cenotaph", 7.5), ("women", 6.0), ("haig", 6.0)):
        x, y = P.LM[key]
        road = min((r for r in P.ROADS if r["n"] in ("Whitehall", "Parliament Street")), key=lambda r: r["g"].distance(Point(x, y)))
        s = road["g"].project(Point(x, y))
        pts = P.cut_line(road["g"], s - l, s + l)
        g = LineString(pts).buffer(2.75)
        flat("Paving", g, K, PAVE_TILE)
        for p, q in ring_edges(g):
            wall("Concrete", p, q, 0.0, K, 0, 2.0, 2.0)
        P.LM[key] = tuple(road["g"].interpolate(s).coords[0])
        a, b = road["g"].interpolate(s - 1), road["g"].interpolate(s + 1)
        ISLAND[key] = math.atan2(b.y - a.y, b.x - a.x)


ISLAND = {}


def downing_street():
    """The gates, and the most famous front door in the country."""
    street = [r for r in P.ROADS if r["n"] == "Downing Street"]
    line = max((r["g"] for r in street), key=lambda g: g.length)
    x, y = P.LM["gate_whitehall"]
    p = line.interpolate(line.project(Point(x, y)))
    q = line.interpolate(max(0, line.project(Point(x, y)) - 1))
    q = q if q.distance(p) > 0.5 else line.interpolate(line.project(Point(x, y)) + 1)
    f = Frame(p.x, p.y, math.atan2(q.y - p.y, q.x - p.x) + math.pi / 2)
    for x0, x1 in ((-10.5, -3.6), (3.6, 10.5), (-3.4, 3.4)):
        for i in range(int((x1 - x0) / 0.2)):
            xx = x0 + i * 0.2
            f.box("Iron", xx - 0.025, -0.025, 0.1, xx + 0.025, 0.025, 3.1 + (0.5 if abs(xx) < 3.4 else 0) * math.cos(xx / 3.4 * math.pi / 2), 2.0, top=False)
        for z in (0.25, 1.4, 2.8):
            f.box("Iron", x0, -0.05, z, x1, 0.05, z + 0.09, 2.0)
    for xx in (-10.8, -3.6, 3.6, 10.8):
        f.box("Portland", xx - 0.45, -0.45, 0, xx + 0.45, 0.45, 3.4, 2.0)
        f.prism("LanternGlow", xx, 0, [(3.6, 0.2), (4.2, 0.3)], 6)
        f.prism("Iron", xx, 0, [(4.2, 0.36), (4.7, 0.0)], 6)
    # Number 10: on the north side, where the street front comes closest to its real place
    nx, ny = P.LM["no10"]
    best = None
    for b in P.STANDING:
        if b["g"].distance(Point(nx, ny)) > 22 or b["h"] < 8:
            continue
        for a, c in ring_edges(P.parts(b["g"])[0]):
            L = math.dist(a, c)
            m = Point((a[0] + c[0]) / 2, (a[1] + c[1]) / 2)
            out = ((c[1] - a[1]) / max(L, 1e-6), -(c[0] - a[0]) / max(L, 1e-6))
            if L > 5 and out[1] < -0.8:
                d = m.distance(line) + abs(m.x - nx) * 0.3
                if best is None or d < best[0]:
                    best = (d, m, a, c, L)
    if best:
        _, m, a, c, L = best
        g = Frame(m.x, m.y, math.atan2(c[1] - a[1], c[0] - a[0]))
        w = min(L / 2, 9.0)
        g.box("BrickBlack", -w, -0.12, 0, w, 0.0, 11.6, 1.8)
        g.box("Portland", -w, -0.25, 11.6, w, 0.0, 12.0, 2.0)
        for fl in range(3):
            for i in range(-2, 3):
                x = i * 2.6
                if fl == 0 and i == 0 or abs(x) > w - 0.8:
                    continue
                z = (1.1, 5.0, 8.7)[fl]
                h = (2.4, 2.5, 1.8)[fl]
                g.box("TrimWhite", x - 0.62, -0.17, z - 0.08, x + 0.62, -0.10, z + h + 0.08, 2.0)
                g.box("WindowDark", x - 0.52, -0.19, z, x + 0.52, -0.15, z + h, 2.0)
                for k in range(1, 4):
                    g.box("TrimWhite", x - 0.52, -0.205, z + h * k / 4 - 0.02, x + 0.52, -0.185, z + h * k / 4 + 0.02, 2.0)
                g.box("TrimWhite", x - 0.02, -0.205, z, x + 0.02, -0.185, z + h, 2.0)
        g.box("Portland", -1.0, -0.45, 0, -0.68, -0.1, 3.0, 2.0)
        g.box("Portland", 0.68, -0.45, 0, 1.0, -0.1, 3.0, 2.0)
        g.box("Portland", -1.15, -0.62, 3.0, 1.15, -0.1, 3.25, 2.0, bottom=True)
        g.arch("WindowDark", 0, -0.16, 2.15, 1.3, 0.75)
        g.box("DoorBlack", -0.55, -0.22, 0.2, 0.55, -0.14, 2.15, 2.0)
        for px in (-0.27, 0.27):
            for pz, ph in ((0.35, 0.5), (1.0, 0.45), (1.55, 0.45)):
                g.box("DoorBlack", px - 0.2, -0.25, pz, px + 0.2, -0.22, pz + ph, 2.0)
        g.sign("Brass", 0, -0.27, 1.02, 0.34, 0.09)
        g.ball("Brass", 0, -0.27, 1.5, 0.07, 0.04, 0.09, 8, 5)
        g.box("Brass", -0.09, -0.262, 1.68, -0.05, -0.25, 1.86, 2.0)           # 1
        for q0, z0_, q1, z1_ in ((0.0, 1.68, 0.1, 1.71), (0.0, 1.83, 0.1, 1.86), (0.0, 1.68, 0.03, 1.86), (0.07, 1.68, 0.1, 1.86)):      # 0, with its lean left out
            g.box("Brass", q0, -0.262, z0_, q1, -0.25, z1_, 2.0)
        g.box("Portland", -1.3, -1.5, 0, 1.3, -0.1, 0.2, 2.0)
        g.beam("Iron", (0, -0.5, 3.25), (0, -0.9, 3.6), 0.03, 4)
        g.prism("LanternGlow", 0, -0.9, [(2.75, 0.12), (3.15, 0.17)], 6)
        g.prism("Iron", 0, -0.9, [(3.15, 0.21), (3.45, 0.0)], 6)
        for s in (-1, 1):
            for i in range(16):
                x = s * (1.35 + i * 0.3)
                if abs(x) < w:
                    g.box("Iron", x - 0.015, -1.5, 0.1, x + 0.015, -1.47, 1.15, 2.0, top=False)
            g.box("Iron", min(s * 1.35, s * min(w, 5.9)), -1.52, 1.0, max(s * 1.35, s * min(w, 5.9)), -1.45, 1.06, 2.0)
        print("Number 10 at", round(m.x), round(m.y))


def columns_and_memorials():
    # Duke of York Column: 42 m, at the top of the steps down to The Mall
    x, y = P.LM["duke"]
    f = Frame(x, y, math.radians(32))
    f.prism("Ashlar", 0, 0, [(K, 4.0), (0.8, 4.0), (0.8, 3.4), (1.2, 3.4), (1.2, 2.8), (6.4, 2.7), (6.6, 3.1), (7.2, 3.1)], 4)
    f.prism("Ashlar", 0, 0, [(7.2, 2.0), (8.2, 1.8), (34.5, 1.55), (35.4, 2.1), (36.2, 2.1)], 20)
    f.prism("Ashlar", 0, 0, [(36.2, 1.1), (37.6, 1.0), (38.2, 0.7)], 12)
    figure(Frame(x, y, math.radians(32), 38.2), "Bronze", 4.0)
    # Cleopatra's Needle: 21 m, with a sphinx on either side
    x, y = P.LM["needle"]
    if P.REGION.contains(Point(x, y)):
        d = P.RIVER.exterior.project(Point(x, y))
        a, b = P.RIVER.exterior.interpolate(d - 1), P.RIVER.exterior.interpolate(d + 1)
        f = Frame(x, y, math.atan2(b.y - a.y, b.x - a.x))
        f.box("Quay", -6, -4, P.WATER_Z - 1.5, 6, 4, 1.2)
        f.prism("Ashlar", 0, 0, [(1.2, 1.9), (3.4, 1.7), (3.4, 1.15), (22.0, 0.75), (23.6, 0.0)], 4)
        for s in (-1, 1):
            f.box("Ashlar", s * 4.2 - 0.9, -2.6, 1.2, s * 4.2 + 0.9, 2.6, 2.4, 2.0)
            f.ball("Bronze", s * 4.2, 0.4, 3.1, 0.7, 2.0, 0.75)
            f.ball("Bronze", s * 4.2, -1.6, 4.0, 0.55, 0.55, 0.8)
    # the Buxton Memorial Fountain: a striped, spired drinking fountain
    f = Frame(*P.LM["buxton"], 0.0)
    f.prism("Portland", 0, 0, [(K, 3.4), (0.5, 3.4), (0.5, 2.7), (0.9, 2.7)], 8)
    for i in range(8):
        t = math.pi / 8 + i * math.pi / 4
        f.prism("Portland", 2.2 * math.cos(t), 2.2 * math.sin(t), [(0.9, 0.2), (4.0, 0.2)], 8)
    f.prism("Portland", 0, 0, [(4.0, 2.4), (5.2, 2.4)], 8)
    f.prism("DomeGreen", 0, 0, [(5.2, 2.6), (6.0, 1.9), (10.5, 0.2), (11.6, 0.0)], 8)
    # RAF Memorial: gilded eagle on a Portland pylon
    f = Frame(*P.LM["raf"], math.radians(96))
    f.prism("Portland", 0, 0, [(K, 2.0), (1.6, 2.0), (1.8, 1.4), (10.5, 1.0), (11.0, 1.3), (11.4, 1.3)], 4)
    f.ball("Gold", 0, 0, 12.0, 0.9, 0.9, 0.7)
    f.ball("Gold", 0, 0, 13.3, 0.4, 0.55, 0.9)
    for s in (-1, 1):
        p = [f(0, 0, 13.4), f(s * 2.4, 0, 15.2), f(s * 1.9, 0, 13.0), f(s * 0.5, 0, 12.6)]
        face("Gold", p, [(0, 0)] * 4)
        face("Gold", p[::-1], [(0, 0)] * 4)
    # Guards Memorial, facing Horse Guards Parade
    f = Frame(*P.LM["guards"], math.radians(100))
    f.box("Portland", -5, -3, 0, 5, 3, 1.4)
    f.prism("Portland", 0, 0.6, [(1.4, 1.6), (9.5, 0.9), (11.6, 0.0)], 4)
    for i in range(5):
        figure(Frame(*f(-3.2 + i * 1.6, -1.8)[:2], f.a, 1.4), "Bronze", 2.2)
    # Women of World War II, Whitehall
    x, y = P.LM["women"]
    f = Frame(x, y, ISLAND["women"])
    f.box("Bronze", -2.4, -0.9, 0, 2.4, 0.9, 6.7, 2.0)
    for s in (-1, 1):
        for i in range(5):
            f.box("Bronze", -2.0 + i * 0.85, s * 1.05 - 0.15, 1.4, -1.35 + i * 0.85, s * 1.05 + 0.15, 4.3, 2.0)
    # the column in Broad Sanctuary, and Jubilee Fountain in New Palace Yard
    x, y = P.LM["abbeycolumn"]
    f = Frame(x, y)
    f.prism("Ashlar", 0, 0, [(K, 2.6), (1.0, 2.6), (1.0, 1.8), (3.0, 1.7), (3.2, 0.7), (14.0, 0.55), (14.8, 1.1), (15.6, 1.1), (18.5, 0.0)], 8)
    x, y = P.LM["jubilee"]
    Frame(x, y).lathe("Portland", 0, 0, [(K, 4.0), (0.8, 4.0), (0.8, 3.6), (0.3, 3.6), (0.3, 0.8), (1.6, 0.4), (1.9, 0.0)], 20)


def statues():
    # Parliament Square: Churchill first, then anticlockwise. Generic figures, true positions.
    c = (-162, -14)
    for k, face_to, arm in (("churchill", (1, -0.4), 0), ("lloydgeorge", (0, -1), 1), ("smuts", (0, -1), 0), ("palmerston", (1, 0), 0), ("derby", (1, 0), 0), ("disraeli", (1, 0), 0), ("peel", (1, 0), 0),
                            ("gandhi", (0.4, 1), 0), ("mandela", (0.2, 1), 1), ("fawcett", (1, 0.3), 0)):
        modern = k in ("churchill", "lloydgeorge", "smuts", "gandhi", "mandela", "fawcett")
        statue(k, face_to, "stand", (0.75, 2.4 if k == "churchill" else 1.2) if modern else (0.95, 2.9), h=3.6 if k == "churchill" else 2.6, arm=arm, stone="Ashlar")
    statue("lincoln", (1, -0.3), "stand", (1.1, 2.6), h=3.5)
    statue("canning", (1, -0.2), "stand", (1.0, 3.0), h=3.4)
    statue("cromwell", (-1, 0), "stand", (1.1, 3.4), h=3.0)
    statue("richard", (0, 1), "ride", (1.5, 3.4), h=3.6)
    statue("georgev", (1, 0), "stand", (1.1, 2.6), mat="Portland", h=3.2)
    statue("haig", (math.cos(ISLAND["haig"]), math.sin(ISLAND["haig"])), "ride", (1.2, 3.6), h=3.2)
    statue("charles", (0.15, -1), "ride", (1.2, 3.6), h=2.9)
    statue("georgevi", (0.4, -0.9), "stand", (1.0, 2.4), h=3.0)
    statue("mountbatten", (0.2, 1), "stand", (0.9, 1.8), h=2.7)
    statue("wolseley", (-1, 0), "ride", (1.3, 3.4), h=3.0)
    statue("roberts", (-1, 0), "ride", (1.3, 3.4), h=2.8)
    statue("viceroy", (-1, 0.1), "stand", (0.9, 1.5), h=2.4)
    statue("burghers", (0.2, 1), "stand", (1.6, 1.4), h=2.2)
    statue("pankhurst", (0, -1), "stand", (0.8, 2.0), h=2.6)
    # Boadicea and her daughters, by the bridge
    x, y = P.LM["boadicea"]
    f = Frame(x, y, math.radians(94), K)
    f.box("Ashlar", -2.6, -4.4, 0, 2.6, 4.4, 3.4, 2.0)
    for s in (-1, 1):
        horse(Frame(*f(s * 0.95, -1.8)[:2], f.a + s * 0.08, K + 3.4), "Bronze", 1.35, rider=False)
    f.box("Bronze", -1.2, 0.9, 4.0, 1.2, 3.0, 5.1, 2.0)
    for s in (-1, 1):
        f.lathe("Bronze", s * 1.45, 2.0, [(3.4, 0.2), (4.2, 0.95), (5.0, 0.2)], 12, 0.15, 1.0)
        figure(Frame(*f(s * 0.7, 2.3)[:2], f.a, K + 4.1), "Bronze", 2.2)
    figure(Frame(*f(0, 1.5)[:2], f.a, K + 4.2), "Bronze", 3.1, arm=1)
    # flags round the north and west sides of Parliament Square
    for i in range(7):
        q = (-184 + i * 7.2, 10.5)
        f = Frame(*q)
        f.beam("WhiteSteel", (0, 0, K), (0, 0, 9.5), 0.06, 6)
        for back in (0, 1):
            p = [f(0.05, 0, 7.6), f(2.6, 0.15, 7.5), f(2.6, 0.15, 8.8), f(0.05, 0, 8.9)]
            uv = [(0, 0), (1, 0), (1, 1), (0, 1)]
            face("FlagUnion", p[::-1] if back else p, uv[::-1] if back else uv)


def smith_square():
    """St John's: Thomas Archer's English baroque, with a round tower at every corner."""
    g = min((b for b in P.STANDING if b["g"].area > 400), key=lambda b: b["g"].centroid.distance(Point(-170, -534)))
    c, d, L, W = longest_axis(g["g"])
    f = Frame(c[0], c[1], math.atan2(d[1], d[0]), 0)
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * 12.0, sy * 8.5
            f.prism("Portland", x, y, [(14, 3.3), (18.5, 3.3), (18.7, 3.9), (19.4, 3.9), (19.5, 2.9), (27.0, 2.8), (27.2, 3.6), (28.0, 3.6), (28.4, 2.2), (30.4, 1.4), (31.0, 0.5), (32.4, 0.0)], 14)
            f.ball("Gold", x, y, 32.6, 0.45, 0.45, 0.6, 8, 5)
            for k in range(4):
                t = k * math.pi / 2 + math.pi / 4
                f.prism("WindowDark", x + 2.55 * math.cos(t), y + 2.55 * math.sin(t), [(20.4, 0.55), (25.6, 0.55)], 8)
    for s in (-1, 1):
        h = Frame(c[0], c[1], f.a + (0 if s > 0 else math.pi), 0)
        for x in (-6, -2, 2, 6):
            h.prism("Portland", x, -W / 2 - 1.3, [(1.0, 0.8), (1.6, 0.65), (12.0, 0.55), (12.8, 0.8)], 12)
        h.box("Portland", -8, -W / 2 - 2.4, 0, 8, -W / 2 + 1, 1.0)
        h.box("Portland", -8, -W / 2 - 2.2, 12.8, 8, -W / 2 + 1, 14.4, bottom=True)
        pediment(h, "Portland", "LeadRoof", -8.4, 8.4, -W / 2 - 2.2, 14.4, 3.6, 0)
    print("St John's, Smith Square at", round(c[0]), round(c[1]), "size", round(L), round(W))


def horse_guards():
    """The clock turret over Kent's archway on Whitehall."""
    spot = Point(-152, 432)
    cand = [b for b in P.STANDING if b["g"].distance(spot) < 30 and b["h"] > 8 and b["g"].area > 150]
    if not cand:
        return
    b = min(cand, key=lambda q: q["g"].centroid.distance(spot))
    c = b["g"].centroid
    f = Frame(c.x, c.y, math.radians(-8), b["h"])
    for k in range(4):
        a = math.radians(-8) + k * math.pi / 2
        CLOCKS.append(dict(p=P.U(c.x + 3.73 * math.sin(a), c.y - 3.73 * math.cos(a), b["h"] + 3.6), r=round(-math.degrees(a), 2), s=0.32))
    f.box("Portland", -3.6, -3.6, -1, 3.6, 3.6, 6.2)
    for k in range(4):
        Frame(c.x, c.y, math.radians(-8) + k * math.pi / 2, b["h"]).sign("ClockDial", 0, -3.68, 2.2, 2.8, 2.8)
    f.prism("Portland", 0, 0, [(6.2, 3.9), (6.7, 3.9), (6.8, 2.4), (10.2, 2.3), (10.6, 2.7)], 8)
    f.prism("DomeGreen", 0, 0, [(10.6, 2.6), (11.8, 2.2), (12.9, 1.2), (13.4, 0.4), (16.0, 0.0)], 8)
    print("Horse Guards turret at", round(c.x), round(c.y), b["h"])


def blue_bridge():
    """The footbridge over St James's Park Lake: the view of Whitehall one way and the Palace the other."""
    path = max((LineString(p["c"]) for p in P.DATA["paths"]), key=lambda g: g.intersection(P.LAKE).length if 20 < g.intersection(P.LAKE).length < 90 else 0)
    wet = max(P.lines(path.intersection(P.LAKE)), key=lambda q: q.length)
    a, b = np.array(wet.coords[0]), np.array(wet.coords[-1])
    d = (b - a) / np.linalg.norm(b - a)
    a, b = a - d * 3.5, b + d * 3.5
    f = Frame(a[0], a[1], math.atan2(d[1], d[0]))
    L = float(np.linalg.norm(b - a))
    n = 20
    z = lambda s: K + 0.95 * math.sin(math.pi * s / L)
    for i in range(n):
        s0, s1 = L * i / n, L * (i + 1) / n
        q = [f(s0, -1.9, z(s0)), f(s1, -1.9, z(s1)), f(s1, 1.9, z(s1)), f(s0, 1.9, z(s0))]
        face("PaleBlue", q, [(s0 / 2, 0), (s1 / 2, 0), (s1 / 2, 2), (s0 / 2, 2)])
        for s in (-1, 1):
            q = [f(s0, s * 1.9, z(s0) - 0.45), f(s1, s * 1.9, z(s1) - 0.45), f(s1, s * 1.9, z(s1)), f(s0, s * 1.9, z(s0))]
            face("PaleBlue", q if s < 0 else q[::-1], [(0, 0)] * 4)
            f.beam("PaleBlue", (s0, s * 1.85, z(s0) + 1.05), (s1, s * 1.85, z(s1) + 1.05), 0.05, 5)
            for k in range(4):
                t = s0 + (s1 - s0) * k / 4
                f.beam("PaleBlue", (t, s * 1.85, z(t)), (t, s * 1.85, z(t) + 1.05), 0.025, 4)
    for s in (L / 3, 2 * L / 3):
        f.box("PaleBlue", s - 0.5, -1.7, -0.5, s + 0.5, 1.7, z(s) - 0.05)


def river_traffic():
    """Westminster Pier and London Eye Pier, and boats tied up at them."""
    def pontoon(x, y, a, L, name):
        f = Frame(x, y, a, P.WATER_Z)
        f.box("MetalGrey", -L / 2, -4, -0.6, L / 2, 4, 1.0)
        f.box("WhiteSteel", -L / 2 + 3, -2.6, 3.6, L / 2 - 3, 2.6, 3.9, bottom=True)
        for i in range(int(L // 8)):
            for s in (-1, 1):
                f.beam("WhiteSteel", (-L / 2 + 4 + i * 8, s * 2.4, 1.0), (-L / 2 + 4 + i * 8, s * 2.4, 3.6), 0.08, 6)
        return f

    def boat(x, y, a, L, hull="WhiteSteel"):
        f = Frame(x, y, a, P.WATER_Z)
        w = L * 0.11
        ring = [(-L / 2, -w), (L * 0.28, -w), (L / 2, 0), (L * 0.28, w), (-L / 2, w)]
        c = [f(px, py) for px, py in ring]
        for p, q in zip(c, c[1:] + c[:1]):
            wall(hull, p, q, P.WATER_Z - 0.4, P.WATER_Z + 1.5, 0, 4, 4)
        face("BenchWood", [(p[0], p[1], P.WATER_Z + 1.5) for p in c], [(p[0] / 4, p[1] / 4) for p in c])
        f.box("WindowDark", -L * 0.42, -w * 0.8, 1.5, L * 0.22, w * 0.8, 3.3)
        f.box("WhiteSteel", -L * 0.44, -w * 0.88, 3.3, L * 0.25, w * 0.88, 3.55)
        f.box("WhiteSteel", L * 0.05, -w * 0.5, 3.55, L * 0.2, w * 0.5, 5.4)

    bank = P.RIVER.exterior
    for (x, y), L in ((P.LM["pier"], 74), ((318, 240), 60)):
        s = bank.project(Point(x, y))
        a, b, c = bank.interpolate(s - 12), bank.interpolate(s + 12), bank.interpolate(s)
        t = math.atan2(b.y - a.y, b.x - a.x)
        n = (-math.sin(t), math.cos(t))
        if not P.RIVER.contains(Point(c.x + n[0] * 6, c.y + n[1] * 6)):
            n = (-n[0], -n[1])
        off = 22 if x > 200 else 17
        pontoon(c.x + n[0] * off, c.y + n[1] * off, t, L, "")
        for k in (-0.28, 0.3):
            boat(c.x + n[0] * (off + 8.5) + math.cos(t) * L * k, c.y + n[1] * (off + 8.5) + math.sin(t) * L * k, t + (math.pi if k > 0 else 0), 27)
            beam("MetalGrey", (c.x + math.cos(t) * L * k, c.y + math.sin(t) * L * k, 0.9), (c.x + n[0] * off + math.cos(t) * L * (k + 0.05), c.y + n[1] * off + math.sin(t) * L * (k + 0.05), P.WATER_Z + 1.2), 0.6, 4)
    boat(178, 210, math.radians(80), 30)
    boat(150, -240, math.radians(-96), 24, "BusPaint")
    boat(196, -470, math.radians(82), 34)


def nameplates():
    """A nameplate on the building nearest each end of every street."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Textures", "westminster_signs.json"), encoding="utf8") as fh:
        index = json.load(fh)

    def uv(name):
        i = index[name]
        x, y = (i % 4) / 4, 1 - (i // 4) / 64
        return (x + 0.001, y - 1 / 64 + 0.0003, x + 0.25 - 0.001, y - 0.0003)
    n = 0
    done = []
    for r in P.ROADS:
        if r["n"] not in index or r["g"].length < 25:
            continue
        for end in (0.0, 1.0):
            t = 13.0 if end == 0 else r["g"].length - 13.0
            p, q = r["g"].interpolate(t), r["g"].interpolate(t + 1)
            for side in (1, -1):
                best = None
                for i in P._BT.query(p.buffer(20)):
                    b = P.STANDING[i]
                    if b["h"] < 5 or b["s"] in ("FacadeGothic", "FacadeAbbey"):
                        continue
                    for g in P.parts(b["g"]):
                        for a, c in ring_edges(g):
                            L = math.dist(a, c)
                            if L < 2.6:
                                continue
                            out = ((c[1] - a[1]) / L, -(c[0] - a[0]) / L)
                            s = min(max(((p.x - a[0]) * (c[0] - a[0]) + (p.y - a[1]) * (c[1] - a[1])) / L, 1.2), L - 1.2)
                            m = (a[0] + (c[0] - a[0]) * s / L, a[1] + (c[1] - a[1]) * s / L)
                            d = math.dist(m, (p.x, p.y))
                            facing = ((p.x - m[0]) * out[0] + (p.y - m[1]) * out[1]) / max(d, 1e-6)
                            if facing > 0.7 and d < 20 and (best is None or d < best[0]):
                                best = (d, m, math.atan2(c[1] - a[1], c[0] - a[0]))
                if best and all(math.dist(best[1], o) > 3 for o in done):
                    done.append(best[1])
                    f = Frame(*best[1], best[2])
                    f.box("Iron", -0.83, -0.07, 3.02 + 1.3, 0.83, 0.0, 3.46 + 1.3, 2.0, top=False)
                    f.sign("Signs", 0, -0.08, 3.05 + 1.3, 1.6, 0.38, uv(r["n"]))
                    n += 1
                break
    # station and pier signs
    for name, x, y, a in (("#WESTMINSTER STATION", -30, 32.4, 0), ("#WESTMINSTER STATION", 33, 60, math.pi / 2), ("#WESTMINSTER PIER", 60, 70, math.pi / 2), ("#ST JAMES'S PARK STATION", -652, -126, math.pi), ("#CHARING CROSS STATION", -60, 798, -0.7)):
        f = Frame(x, y, a, 0)
        for s in (-1.5, 1.5):
            f.beam("MetalGrey", (s, 0, 0), (s, 0, 3.1), 0.06, 6)
        f.box("DoorBlue", -1.7, -0.06, 2.5, 1.7, 0.06, 3.1, 2.0)
        f.sign("Signs", 0, -0.07, 2.6, 3.2, 0.4, uv(name))
        Frame(x, y, a + math.pi, 0).sign("Signs", 0, -0.07, 2.6, 3.2, 0.4, uv(name))
    print("nameplates", n)


def far_city():
    """The rest of London, out to a mile or so: real outlines and heights, no detail."""
    with group("F"):
        for b in P.FAR:
            g = P.polygon([b["p"]])
            for g in P.parts(g):
                g = orient(g)
                style = b["s"]
                z0, z = float(b.get("b", 0)), float(b["h"])
                rs = b.get("rs", 0)
                rh = float(b.get("rh", 0)) if rs in (3, 4, 5, 7) else 0.0
                rh = min(rh, z - z0 - 0.5)
                h = lambda x, y: z
                if rh > 0:
                    h = roof(g, b, z - rh, rh, rs)
                else:
                    flat("RoofFlat", g, z, 6.0)
                seed = int(abs(g.centroid.x))
                for p, q in ring_edges(g):
                    facade(style, p, q, z0, z - rh, 0, seed)
                    if rs == 4 and rh > 0:
                        hp, hq = h(*p), h(*q)
                        bay, fh = FACADES[style]
                        L = math.dist(p, q) / (bay * 8)
                        face(style, [(*p, z - rh), (*q, z - rh), (*q, hq + 1e-3), (*p, hp + 1e-3)], [(0, 0), (L, 0), (L, (hq - z + rh) / (fh * 8)), (0, (hp - z + rh) / (fh * 8))])
        # Waterloo Bridge, clean and white, just off the edge of the map
        f = Frame(492, 946, math.atan2(740 - 946, 610 - 492))
        f.box("Portland", -40, -12.5, 2.2, 250, 12.5, 4.6, bottom=True)
        for i in range(1, 5):
            f.box("Portland", i * 48 - 2, -11, P.WATER_Z - 1.5, i * 48 + 2, 11, 2.2)


# ----------------------------------------------------------------------------- moving parts

def landmark_objects(collection):
    """The Eye's wheel, modelled about its hub, and the Great Clock's hands, modelled about their pin."""
    global BUCKETS
    keep = BUCKETS
    made = []

    def finish(name, at, local):
        for (g, ix, iy, mat), bk in sorted(BUCKETS.items()):
            made.append(mesh(f"{name}_{mat}", bk, collection, mat, at))

    # the wheel: x-z plane, hub at the origin
    BUCKETS = {}
    f = Frame(0, 0, 0)
    R, n = EYE_R, 64
    at = lambda r, t, y: (r * math.cos(t), y, r * math.sin(t))
    for i in range(n):
        a, b, m = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n, 2 * math.pi * (i + 0.5) / n
        for y in (-1.9, 1.9):
            f.beam("WhiteSteel", at(R, a, y), at(R, b, y), 0.42, 5)
            f.beam("WhiteSteel", at(R, a, y), at(R - 3.6, m, 0), 0.16, 3)
            f.beam("WhiteSteel", at(R, b, y), at(R - 3.6, m, 0), 0.16, 3)
        f.beam("WhiteSteel", at(R - 3.6, a - math.pi / n, 0), at(R - 3.6, m, 0), 0.34, 5)
        f.beam("WhiteSteel", at(R, a, -1.9), at(R, a, 1.9), 0.18, 4)
        f.beam("WhiteSteel", at(1.6, a, -5.0 if i % 2 else 3.2), at(R - 3.6, a + math.pi / n, 0), 0.06, 3)
    f.beam("WhiteSteel", (0, -5.6, 0), (0, 3.8, 0), 1.6, 14)
    for i in range(32):
        t = 2 * math.pi * i / 32
        c = at(R + 4.6, t, 0)
        f.ball("EyeGlass", c[0], 0, c[2], 1.95, 4.0, 1.95, 10, 8)
        for y in (-2.0, 2.0):
            ring = [(c[0] + 2.02 * math.cos(q), y, c[2] + 2.02 * math.sin(q)) for q in [2 * math.pi * k / 12 for k in range(13)]]
            for p, q in zip(ring, ring[1:]):
                f.beam("WhiteSteel", p, q, 0.09, 3)
        f.box("MetalGrey", c[0] - 1.4, -2.8, c[2] - 1.15, c[0] + 1.4, 2.8, c[2] - 1.0, bottom=True)
        f.beam("WhiteSteel", at(R, t, -2.0), at(R + 2.7, t, -2.0), 0.14, 4)
        f.beam("WhiteSteel", at(R, t, 2.0), at(R + 2.7, t, 2.0), 0.14, 4)
    finish("EyeWheel", None, None)
    # hands: pointing up at twelve, facing -y
    for name, L, w, back in (("ClockHour", 2.05, 0.26, 0.55), ("ClockMinute", 3.1, 0.17, 0.75)):
        BUCKETS = {}
        y = 0.0 if name == "ClockHour" else -0.06
        pts = [(-w * 0.55, -back), (w * 0.55, -back), (w * 0.4, 0), (w, L * 0.62), (0, L), (-w, L * 0.62), (-w * 0.4, 0)]
        face("HandBlue", [(p[0], y - 0.02, p[1]) for p in pts], [(0, 0)] * len(pts))
        f.lathe("HandBlue", 0, 0, [(0, 0)], 4)
        ring = [(0.24 * math.cos(2 * math.pi * k / 12), y - 0.04, 0.24 * math.sin(2 * math.pi * k / 12)) for k in range(12)]
        face("HandBlue", ring, [(0, 0)] * 12)
        finish(name, None, None)
    BUCKETS = keep
    return made


# ----------------------------------------------------------------------------- street furniture

class Kit(Frame):
    """Props are modelled at the origin with their fronts towards Unity's -x, which is +x here."""

    def __init__(self):
        super().__init__(0, 0, 0)


def prop_objects(collection):
    global BUCKETS
    keep = BUCKETS
    made = {}

    def start():
        global BUCKETS
        BUCKETS = {}
        return Kit()

    def end(name):
        # the prop's front is -x in (east, north): the same as Unity's -x
        root = bpy.data.objects.new(name, None)
        collection.objects.link(root)
        for (g, ix, iy, mat) in sorted(BUCKETS):
            pass
        merged = {}
        for (g, ix, iy, mat), bk in sorted(BUCKETS.items()):
            m = merged.setdefault(mat, Bucket())
            o = len(m.v)
            m.v += bk.v
            m.f += [tuple(i + o for i in fc) for fc in bk.f]
            m.uv += bk.uv
        for mat, bk in merged.items():
            ob = mesh(f"{name}_{mat}", bk, collection, mat, normals=LEAF_NORMALS if mat == "PlaneLeaves" else None)
            ob.parent = root
        made[name] = root

    # London planes: a trunk that forks, and leaf cards scattered over a broad, open crown
    for name, h, cr, seed in (("PlaneA", 16.0, 5.6, 1), ("PlaneB", 12.5, 4.5, 2), ("PlaneC", 19.0, 6.4, 3)):
        f = start()
        r = random.Random(seed)
        f.lathe("Bark", 0, 0, [(-0.3, 0.62), (0.4, 0.44), (2.0, 0.36), (h * 0.34, 0.28)], 9, s=1.2)
        tips = []
        for k in range(6):
            t = 2 * math.pi * k / 6 + r.uniform(-0.3, 0.3)
            d = cr * r.uniform(0.45, 0.72)
            tip = (math.cos(t) * d, math.sin(t) * d, h * r.uniform(0.58, 0.80))
            mid = (math.cos(t) * d * 0.4, math.sin(t) * d * 0.4, h * 0.48)
            f.beam("Bark", (0, 0, h * 0.32), mid, 0.17, 6, 1.2)
            f.beam("Bark", mid, tip, 0.10, 5, 1.2)
            tips.append(tip)
        clumps = [(0, 0, h * 0.80, cr * 0.72)] + [(*t, cr * r.uniform(0.46, 0.60)) for t in tips]
        for cx, cy, cz, cr_ in clumps:
            for _ in range(int(9 + cr_ * 4.2)):
                u, q = r.uniform(-0.75, 1), r.uniform(0, 2 * math.pi)
                s = math.sqrt(1 - u * u)
                nrm = np.array([s * math.cos(q), s * math.sin(q), u])
                c = np.array([cx, cy, cz]) + nrm * cr_ * r.uniform(0.55, 1.0) * np.array([1, 1, 0.82])
                facing = nrm + np.array([r.uniform(-0.7, 0.7) for _ in range(3)])
                facing /= np.linalg.norm(facing)
                a = np.cross(facing, [r.uniform(-1, 1), r.uniform(-1, 1), r.uniform(-1, 1)])
                a /= np.linalg.norm(a) + 1e-9
                b = np.cross(facing, a)
                w = r.uniform(1.0, 1.5)
                face("PlaneLeaves", [tuple(c - a * w - b * w), tuple(c + a * w - b * w), tuple(c + a * w + b * w), tuple(c - a * w + b * w)], [(0, 0), (1, 0), (1, 1), (0, 1)])
        end(name)
    # a red telephone box: four glazed sides, a domed roof
    f = start()
    f.box("Concrete", -0.5, -0.5, 0, 0.5, 0.5, 0.08, 2.0)
    for sx in (-1, 1):
        for sy in (-1, 1):
            f.box("PhoneRed", sx * 0.41 - 0.05, sy * 0.41 - 0.05, 0.08, sx * 0.41 + 0.05, sy * 0.41 + 0.05, 2.2, 2.0)
    f.box("PhoneRed", -0.46, -0.46, 0.08, 0.46, 0.46, 0.42, 2.0)
    f.box("PhoneRed", -0.46, -0.46, 2.02, 0.46, 0.46, 2.32, 2.0)
    f.box("PhoneInside", -0.37, -0.37, 0.42, 0.37, 0.37, 2.02, 2.0)
    for k in range(4):
        g = Frame(0, 0, k * math.pi / 2)
        for i in range(1, 8):
            g.box("PhoneRed", -0.37, -0.405, 0.42 + i * 0.2 - 0.012, 0.37, -0.375, 0.42 + i * 0.2 + 0.012, 2.0)
        for x in (-0.24, 0.24):
            g.box("PhoneRed", x - 0.012, -0.405, 0.42, x + 0.012, -0.375, 2.02, 2.0)
        i = SIGNS["#TELEPHONE"]
        x, y = (i % 4) / 4, 1 - (i // 4) / 64
        g.sign("Signs", 0, -0.468, 2.09, 0.72, 0.14, (x + 0.02, y - 1 / 64 + 0.001, x + 0.23, y - 0.001))
    f.prism("PhoneRed", 0, 0, [(2.32, 0.48), (2.38, 0.48), (2.46, 0.40), (2.52, 0.22), (2.54, 0.0)], 4)
    end("PhoneBox")
    # bus stop flag on a pole, and a shelter
    f = start()
    f.lathe("MetalGrey", 0, 0, [(0, 0.09), (0.1, 0.05), (3.0, 0.045), (3.02, 0.0)], 8)
    f.box("BusPaint", -0.03, 0.05, 2.35, 0.03, 0.62, 2.95, 2.0)
    i = SIGNS["#BUS STOP"]
    x, y = (i % 4) / 4, 1 - (i // 4) / 64
    for a in (-math.pi / 2, math.pi / 2):
        g = Frame(0, 0.335, a)
        g.sign("Signs", 0, -0.035, 2.5, 0.54, 0.2, (x + 0.06, y - 1 / 64 + 0.0015, x + 0.19, y - 0.0015))
    f.box("TrimWhite", -0.04, -0.2, 1.1, 0.04, 0.2, 1.75, 2.0)
    end("BusStop")
    f = start()
    for y in (-1.9, 1.9):
        f.box("MetalGrey", 0.55, y - 0.04, 0, 0.63, y + 0.04, 2.45, 2.0)
        f.box("MetalGrey", -0.65, y - 0.04, 0, -0.57, y + 0.04, 2.45, 2.0)
    f.box("MetalGrey", -0.85, -2.1, 2.45, 0.75, 2.1, 2.58, 2.0, bottom=True)
    f.box("ShelterGlass", 0.57, -1.86, 0.25, 0.60, 1.86, 2.3, 2.0)
    f.box("BusPaint", 0.25, -1.3, 0.55, 0.50, 1.3, 0.62, 2.0, bottom=True)
    f.box("BusPaint", -0.86, -2.11, 2.46, -0.85, 2.11, 2.57, 2.0)
    end("BusShelter")
    # The Mall's flagpoles
    f = start()
    f.lathe("WhiteSteel", 0, 0, [(0, 0.16), (0.5, 0.12), (11.5, 0.06)], 8)
    f.ball("Gold", 0, 0, 11.6, 0.14, 0.14, 0.14, 8, 5)
    for back in (0, 1):
        p = [(-0.08, 0, 7.2), (-2.3, 0.12, 7.1), (-2.3, 0.12, 11.1), (-0.08, 0, 11.2)]
        uv = [(1, 0), (1, 1), (0, 1), (0, 0)]
        face("FlagUnion", p if back else p[::-1], uv if back else uv[::-1])
    end("FlagPole")
    # Embankment lamp: two dolphins wound round a lamp standard
    f = start()
    f.lathe("Iron", 0, 0, [(0, 0.55), (0.25, 0.5), (0.4, 0.2), (3.0, 0.11), (3.1, 0.24), (3.2, 0.24)], 10)
    for s in (0, math.pi):
        last = None
        for i in range(13):
            t = i / 12
            a = s + t * 5.2
            rr = 0.34 - 0.18 * t
            p = (rr * math.cos(a), rr * math.sin(a), 0.45 + t * 1.75)
            if last:
                f.beam("Iron", last, p, 0.16 - 0.11 * t, 6)
            last = p
        f.ball("Iron", 0.40 * math.cos(s), 0.40 * math.sin(s), 0.42, 0.22, 0.22, 0.18, 8, 5)
    f.ball("LanternGlow", 0, 0, 3.52, 0.30, 0.30, 0.34, 10, 7)
    f.prism("Iron", 0, 0, [(3.84, 0.12), (4.1, 0.0)], 6)
    end("DolphinLamp")
    f = start()
    f.lathe("Iron", 0, 0, [(0, 0.12), (0.08, 0.11), (0.85, 0.09), (0.88, 0.12), (0.95, 0.12), (1.05, 0.0)], 8)
    end("Bollard")
    f = start()
    f.box("BarrierRed", -0.05, -1.0, 0.75, 0.05, 1.0, 1.05, 2.0)
    for i in range(4):
        f.box("PaintWhite", -0.06, -0.86 + i * 0.5, 0.75, 0.06, -0.62 + i * 0.5, 1.05, 2.0)
    for y in (-0.85, 0.85):
        f.box("BarrierRed", -0.35, y - 0.04, 0, 0.35, y + 0.04, 0.1, 2.0)
        f.box("BarrierRed", -0.04, y - 0.04, 0, 0.04, y + 0.04, 0.8, 2.0)
    end("Barrier")
    # a red double-decker, for the traffic (parts named as Tools/Blender/vehicles.py names its cars')
    BUCKETS = keep
    return made


with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Textures", "westminster_signs.json"), encoding="utf8") as _f:
    SIGNS = json.load(_f)
LEAF_NORMALS = "crown"

# ----------------------------------------------------------------------------- meshes

SMOOTH = {"Bark", "Bronze", "Gold", "WhiteSteel", "EyeGlass", "Marble", "PaleBlue"}
MATERIALS = {}


def mesh(name, bk, collection, mat, at=None, normals=None):
    """A mesh from a bucket, with shared corners welded so the file stays small."""
    index, verts, faces = {}, [], []
    for fc in bk.f:
        out = []
        for i in fc:
            p = bk.v[i]
            k = (round(p[0], 3), round(p[1], 3), round(p[2], 3))
            if k not in index:
                index[k] = len(verts)
                verts.append(k)
            out.append(index[k])
        faces.append(out)
    good = [i for i, fc in enumerate(faces) if len(set(fc)) == len(fc)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], [faces[i] for i in good])
    uvl = me.uv_layers.new(name="UVMap")
    uv = [c for i in good for c in bk.uv[i]]
    uvl.data.foreach_set("uv", np.array(uv, np.float32).ravel())
    me.polygons.foreach_set("use_smooth", np.full(len(good), mat in SMOOTH or normals is not None))
    if normals == "crown":                       # light a tree like one soft ball, not a heap of cards
        co = np.array(verts)
        c = co.mean(0) - np.array([0, 0, 2.0])
        n = co - c
        n /= np.linalg.norm(n, axis=1, keepdims=True)
        me.normals_split_custom_set_from_vertices(n.tolist())
    me.update()
    ob = bpy.data.objects.new(name, me)
    collection.objects.link(ob)
    if mat not in MATERIALS:
        MATERIALS[mat] = bpy.data.materials.new(mat)
    me.materials.append(MATERIALS[mat])
    return ob


def export(path, objs):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"MESH", "EMPTY"}, mesh_smooth_type="FACE", axis_forward="-Z", axis_up="Y",
                             apply_scale_options="FBX_SCALE_NONE", path_mode="STRIP", bake_anim=False, use_mesh_modifiers=False)
    print("wrote", os.path.relpath(path, ROOT), os.path.getsize(path) // 1024, "KB")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    col = {}
    for n in ("City", "Landmarks", "Props"):
        col[n] = bpy.data.collections.new(n)
        scene.collection.children.link(col[n])

    print("streets")
    lay_ground()
    lay_embankment()
    lay_lines()
    print("bridges")
    with group("R"):
        build_bridge(P.BRIDGES[0], "BridgeGreen", "Quay")
        build_bridge(P.BRIDGES[1], "BridgeRed", "Quay")
        hungerford_bridge()
        river_traffic()
    print("buildings", len(P.BUILDINGS))
    shore = prep(P.RIVER.buffer(75))
    for b in P.BUILDINGS:
        if b["s"] == "FacadeGothic" and math.hypot(b["g"].centroid.x + 7, b["g"].centroid.y + 149.4) < 11 and (b.get("b", 0) > 20 or b["h"] > 45):
            continue                                          # the Central Tower is modelled by hand
        with group("R" if shore.intersects(b["g"]) else "W"):
            build(b)
    print("landmarks")
    islands()
    with group("R"):
        raise_pinnacles()
        elizabeth_tower()
        victoria_tower()
        central_tower()
        london_eye()
        columns_and_memorials()
    abbey_details()
    nelson()
    national_gallery()
    buckingham_palace()
    victoria_memorial()
    admiralty_arch()
    cenotaph()
    downing_street()
    horse_guards()
    smith_square()
    statues()
    blue_bridge()
    nameplates()
    print("skyline", len(P.FAR))
    far_city()

    parts_ = []
    for (g, ix, iy, mat), bk in sorted(BUCKETS.items()):
        if bk.f:
            parts_.append(mesh(f"{g}{ix}x{iy}_{mat}", bk, col["City"], mat))
    tris = lambda obs: sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in obs if o.type == "MESH")
    print(len(parts_), "city parts,", tris(parts_), "triangles")
    moving = landmark_objects(col["Landmarks"])
    props = prop_objects(col["Props"])
    for n, o in props.items():
        print("  ", n, tris(o.children))
    print("moving parts", tris(moving))

    os.makedirs(OUT, exist_ok=True)
    P.write_json(os.path.join(OUT, "Westminster.json"), clocks=CLOCKS, wheel=dict(p=[EYE[0], EYE_H, EYE[1]], r=round(-math.degrees(EYE_A), 3), s=1.0))
    P.paint_map(os.path.join(ROOT, "Assets/_BigG/UI/Map_Westminster.png"))
    export(os.path.join(OUT, "Westminster.fbx"), parts_)
    export(os.path.join(OUT, "Westminster_Landmarks.fbx"), moving)
    export(os.path.join(OUT, "Westminster_Props.fbx"), list(col["Props"].objects))
    print("Eye hub (Unity)", EYE[0], EYE_H, EYE[1], "turned", math.degrees(EYE_A), " clock", CLOCK, CLOCK_Z, math.degrees(PALACE))
    if BLEND:
        bpy.ops.wm.save_as_mainfile(filepath=BLEND)
        print("saved", BLEND)


if __name__ == "__main__":
    main()
