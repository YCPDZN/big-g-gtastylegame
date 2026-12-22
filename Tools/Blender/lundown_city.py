"""
Builds the open city of Lundown around Threadneedless Street and writes it out for Unity.

    blender -b -P Tools/Blender/lundown_city.py -- <project root> [--blend <file.blend>]

Writes
  Assets/_BigG/Environment/City/Lundown.fbx        roads, pavements, buildings, parks, river walls, hills,
                                                   in 200 m tiles; each part is named L<x>x<y>_<Material>
  Assets/_BigG/Environment/City/Lundown_Props.fbx  one of each street prop, at the origin
  Assets/_BigG/Environment/City/Lundown.json       traffic lanes, footpaths, parking, prop positions
  Assets/_BigG/UI/Map.png                          the radar map
--blend also saves a .blend with the street, the river set and every prop placed, for rendering.
"""
import math
import os
import random
import sys

import bpy
import bmesh  # noqa: F401  (loaded after bpy on purpose)
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lundown_plan as P  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ROOT = argv[0] if argv else os.getcwd()
BLEND = argv[argv.index("--blend") + 1] if "--blend" in argv else None
ENV = os.path.join(ROOT, "Assets/_BigG/Environment")
TEX = os.path.join(ROOT, "Assets/_BigG/Textures")
TILE = 200.0

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
rnd = random.Random(P.SEED + 7)


# ----------------------------------------------------------------------------- mesh buckets

class Bucket:
    def __init__(self):
        self.v, self.f, self.uv = [], [], []

    def poly(self, pts, uvs):
        i = len(self.v)
        self.v.extend(pts)
        self.f.append(tuple(range(i, i + len(pts))))
        self.uv.append(uvs)


BUCKETS = {}


def bucket(mat, x, y, group="L"):
    ix = int(math.floor((x - P.WORLD[0]) / TILE)) if group == "L" else 0
    iy = int(math.floor((y - P.WORLD[1]) / TILE)) if group == "L" else 0
    key = (group, ix, iy, mat)
    if key not in BUCKETS:
        BUCKETS[key] = Bucket()
    return BUCKETS[key]


def quad(mat, a, b, c, d, uva, uvb, uvc, uvd, group="L"):
    """a b c d counter-clockwise seen from the front."""
    cx = (a[0] + b[0] + c[0] + d[0]) / 4
    cy = (a[1] + b[1] + c[1] + d[1]) / 4
    bucket(mat, cx, cy, group).poly([a, b, c, d], [uva, uvb, uvc, uvd])


def ground(mat, x0, y0, x1, y1, z, scale, group="L"):
    """A horizontal rectangle, split at tile borders so each tile owns its own ground."""
    xs = [x0] + [t for t in frange_tiles(x0, x1, P.WORLD[0])] + [x1]
    ys = [y0] + [t for t in frange_tiles(y0, y1, P.WORLD[1])] + [y1]
    for xa, xb in zip(xs, xs[1:]):
        for ya, yb in zip(ys, ys[1:]):
            if xb - xa < 1e-3 or yb - ya < 1e-3:
                continue
            quad(mat, (xa, ya, z), (xb, ya, z), (xb, yb, z), (xa, yb, z),
                 (xa / scale, ya / scale), (xb / scale, ya / scale), (xb / scale, yb / scale), (xa / scale, yb / scale), group)


def frange_tiles(a, b, origin):
    t = origin + math.ceil((a - origin) / TILE + 1e-9) * TILE
    while t < b - 1e-6:
        yield t
        t += TILE


def wall(mat, p0, p1, z0, z1, u0, u_scale, v0, v_scale, group="L"):
    """Vertical wall from p0 to p1 (outside is on the right when walking p0->p1 seen from above)."""
    L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    a, b = (p0[0], p0[1], z0), (p1[0], p1[1], z0)
    c, d = (p1[0], p1[1], z1), (p0[0], p0[1], z1)
    ua, ub = u0, u0 + L / u_scale
    va, vb = v0, v0 + (z1 - z0) / v_scale
    quad(mat, a, b, c, d, (ua, va), (ub, va), (ub, vb), (ua, vb), group)


def box(mat, x0, y0, x1, y1, z0, z1, scale=4.0, top=True, group="L", top_mat=None):
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    u = 0.0
    for p, q in zip(corners, corners[1:] + corners[:1]):
        wall(mat, p, q, z0, z1, u, scale, z0 / scale, scale, group)
        u += math.hypot(q[0] - p[0], q[1] - p[1]) / scale
    if top:
        tm = top_mat or mat
        quad(tm, (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
             (x0 / scale, y0 / scale), (x1 / scale, y0 / scale), (x1 / scale, y1 / scale), (x0 / scale, y1 / scale), group)


# ----------------------------------------------------------------------------- ground

ROAD_TILE, PAVE_TILE = 7.0, 3.6
K = P.KERB


def lay_roads():
    for r in P.ROADS:
        w = r.width / 2
        if r.axis == "x":
            ja, jb = P.JMAP[(r.at, r.a)], P.JMAP[(r.at, r.b)]
            ground("Road", r.at - w, r.a + ja.hy, r.at + w, r.b - jb.hy, 0.0, ROAD_TILE)
        else:
            ja, jb = P.JMAP[(r.a, r.at)], P.JMAP[(r.b, r.at)]
            ground("Road", r.a + ja.hx, r.at - w, r.b - jb.hx, r.at + w, 0.0, ROAD_TILE)
    for j in P.JUNCTIONS:
        ground("Road", j.x - j.hx, j.y - j.hy, j.x + j.hx, j.y + j.hy, 0.0, ROAD_TILE)


def slab(rect, mat="Paving", z=K, scale=PAVE_TILE, kerb=True):
    x0, y0, x1, y1 = rect
    ground(mat, x0, y0, x1, y1, z, scale)
    if kerb and z > 0:
        corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        for p, q in zip(corners, corners[1:] + corners[:1]):
            wall("Concrete", p, q, 0.0, z, 0, 2.0, 0, 2.0)


def lay_blocks():
    for blk in P.ALL_BLOCKS:
        if blk["cell"] == P.SET_CELL:
            continue
        slab(blk["rect"])
    # the set's own block: flush paving around the hand-built street, out to the river
    x0, y0, x1, y1 = (-40.5, -144.5, 40.5, P.RIVER_Y)
    for r in P.subtract((x0, y0, x1, y1), P.SET_RECTS + [(-40.5, -14.0, -36.0, -5.0), (36.0, -14.0, 40.5, -5.0)]):
        ground("Paving", *r, 0.0, PAVE_TILE)
    for r in ((-40.5, -14.0, -36.0, -5.0), (36.0, -14.0, 40.5, -5.0)):
        ground("Paving", *r, 0.0, PAVE_TILE)
    # the riverside promenade
    for xa, xb in ((P.WORLD[0], -40.5), (40.5, P.WORLD[2])):
        slab((xa, -5.5, xb, P.RIVER_Y))
    # the verge between the outermost roads and the edge of the world
    ox0, oy0, ox1 = P.XS[0] - P.MINOR_W / 2, P.YS[-1] - P.MINOR_W / 2, P.XS[-1] + P.MINOR_W / 2
    for r in ((P.WORLD[0], P.WORLD[1], ox0, -5.5), (ox1, P.WORLD[1], P.WORLD[2], -5.5), (ox0, P.WORLD[1], ox1, oy0)):
        slab(r, "Grass", K, 6.0)


def lay_river():
    # embankment wall and coping, from the wharves out to the edge of the world
    for xa, xb in ((P.WORLD[0] - 300, -36.0), (36.0, P.WORLD[2] + 300)):
        wall("Quay", (xb, P.RIVER_Y), (xa, P.RIVER_Y), P.WATER_Z - 1.5, K + 0.05, 0, 4.0, 0, 4.0)
        ground("Concrete", xa, P.RIVER_Y - 0.5, xb, P.RIVER_Y, K + 0.05, 2.0)
    for xa, xb in ((-1800.0, -600.0), (600.0, 1800.0)):
        ground("Water", xa, P.RIVER_Y, xb, 232.0, P.WATER_Z, 40.0, group="W")
    # the north bank under the skyline set
    ground("Concrete", -340.0, 228.0, 380.0, 560.0, -0.02, 8.0, group="W")


def lay_hills():
    """A ring of wooded hills closes the world in; the river cuts through them east and west."""
    xs = sorted(set([-1800, -1400, -1100, -900, -800, -760, -730, 730, 760, 800, 900, 1100, 1400, 1800] +
                    list(range(-720, 721, 80))))
    ys = sorted(set([-1900, -1500, -1250, -1080, -990, -950, -920] + list(range(-910, 1, 70)) + [-14.0, -5.5, 0.0] +
                    [3.4, 9.0, 225.0, 232.0, 300.0, 420.0, 560.0, 640.0, 760.0, 900.0, 1100.0, 1500.0]))
    hm = {}
    for x in xs:
        for y in ys:
            hm[(x, y)] = P.terrain_height(x, y)
    for xa, xb in zip(xs, xs[1:]):
        for ya, yb in zip(ys, ys[1:]):
            if all(P.WORLD[0] <= x <= P.WORLD[2] and P.WORLD[1] <= y <= P.WORLD[3] for x in (xa, xb) for y in (ya, yb)):
                continue
            if -340 <= xa and xb <= 380 and 232 <= ya and yb <= 560:
                continue   # under the skyline set
            pts = [(xa, ya), (xb, ya), (xb, yb), (xa, yb)]
            quad("Grass", *[(x, y, hm[(x, y)]) for x, y in pts], *[(x / 10, y / 10) for x, y in pts], group="H")


def lay_lines():
    W, Y = "PaintWhite", "PaintYellow"
    z = 0.012

    def strip(mat, ax, ay, bx, by, width):
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy)
        if L < 0.05:
            return
        nx, ny = -dy / L * width / 2, dx / L * width / 2
        quad(mat, (ax - nx, ay - ny, z), (bx - nx, by - ny, z), (bx + nx, by + ny, z), (ax + nx, ay + ny, z),
             (0, 0), (L, 0), (L, 1), (0, 1))

    def dashes(mat, ax, ay, bx, by, width, on, off):
        L = math.hypot(bx - ax, by - ay)
        t = off / 2
        while t + on < L:
            u0, u1 = t / L, (t + on) / L
            strip(mat, ax + (bx - ax) * u0, ay + (by - ay) * u0, ax + (bx - ax) * u1, ay + (by - ay) * u1, width)
            t += on + off

    for r in P.ROADS:
        if r.axis == "x":
            ja, jb = P.JMAP[(r.at, r.a)], P.JMAP[(r.at, r.b)]
            s0, s1 = r.a + ja.hy, r.b - jb.hy
            pt = lambda off, t: (r.at + off, t)  # noqa: E731
        else:
            ja, jb = P.JMAP[(r.a, r.at)], P.JMAP[(r.b, r.at)]
            s0, s1 = r.a + ja.hx, r.b - jb.hx
            pt = lambda off, t: (t, r.at + off)  # noqa: E731
        w = r.width / 2
        if r.main:
            for o in (-0.12, 0.12):
                strip(W, *pt(o, s0 + 6), *pt(o, s1 - 6), 0.1)
            for o in (-3.5, 3.5):
                dashes(W, *pt(o, s0 + 3), *pt(o, s1 - 3), 0.1, 3.0, 6.0)
        else:
            dashes(W, *pt(0, s0 + 2), *pt(0, s1 - 2), 0.1, 3.0, 6.0)
            for side in (-1, 1):
                for o in (w - 0.3, w - 0.5):
                    strip(Y, *pt(side * o, s0 + 1), *pt(side * o, s1 - 1), 0.08)
        # stop lines and zebra crossings at each end
        for end, j, sign in ((s0, ja, 1), (s1, jb, -1)):
            if j.signal:
                for k in range(int(r.width / 1.0)):
                    o = -w + 0.6 + k * 1.0
                    if o + 0.5 > w - 0.4:
                        break
                    strip(W, *pt(o + 0.25, end + sign * 1.0), *pt(o + 0.25, end + sign * 4.0), 0.5)
                # stop line across the arriving half. Traffic keeps left in game, which is right in these
                # mirrored coordinates.
                side = -sign if r.axis == "x" else sign
                a = pt(0, end + sign * 5.2)
                b = pt(side * (w - 0.3), end + sign * 5.2)
                strip(W, a[0], a[1], b[0], b[1], 0.3)
            else:
                a = pt(0, end + sign * 0.6)
                side = -sign if r.axis == "x" else sign
                b = pt(side * (w - 0.3), end + sign * 0.6)
                dashes(W, a[0], a[1], b[0], b[1], 0.25, 0.6, 0.4)


# ----------------------------------------------------------------------------- buildings

STYLE_TRIM = {"FacadeStock": "TrimWhite", "FacadeRed": "TrimWhite", "FacadeStucco": "TrimWhite",
              "FacadeStone": "Concrete", "FacadeConcrete": "Concrete", "FacadeWarehouse": "BrickRed",
              "FacadeGlass": "Concrete", "FacadeGlassBlue": "Concrete"}


def facade_walls(b, x0, y0, x1, y1, z0, z1, u_off, base_z, shop_front=None):
    """Four facade walls. Window rows start at base_z, so every side of a building lines up."""
    bay, fh = P.FACADES[b.style]
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    sides = ["S", "E", "N", "W"]
    for (p, q), side in zip(zip(corners, corners[1:] + corners[:1]), sides):
        L = math.hypot(q[0] - p[0], q[1] - p[1])
        za = z0
        if shop_front == side and z0 == 0:
            n = max(1, round(L / 4.0))
            for k in range(n):
                a = (p[0] + (q[0] - p[0]) * k / n, p[1] + (q[1] - p[1]) * k / n)
                c = (p[0] + (q[0] - p[0]) * (k + 1) / n, p[1] + (q[1] - p[1]) * (k + 1) / n)
                variant = rnd.randrange(8)
                u0, v0 = (variant % 4) * 0.25, 0.5 if variant < 4 else 0.0
                quad("Shopfront", (a[0], a[1], 0), (c[0], c[1], 0), (c[0], c[1], P.SHOP_H), (a[0], a[1], P.SHOP_H),
                     (u0, v0), (u0 + 0.25, v0), (u0 + 0.25, v0 + 0.5), (u0, v0 + 0.5))
            za = P.SHOP_H
        wall(b.style, p, q, za, z1, u_off, bay * 8, (za - base_z) / (fh * 8), fh * 8)
        u_off += L / (bay * 8)


def flat_roof(b, x0, y0, x1, y1, z, parapet=0.9, trim=None):
    ground("RoofFlat", x0, y0, x1, y1, z, 6.0)
    trim = trim or STYLE_TRIM[b.style]
    t = 0.3
    for r in ((x0, y0, x1, y0 + t), (x0, y1 - t, x1, y1), (x0, y0 + t, x0 + t, y1 - t), (x1 - t, y0 + t, x1, y1 - t)):
        box(trim, *r, z, z + parapet, scale=2.0)
    # plant on the roof
    w, h = x1 - x0, y1 - y0
    for _ in range(rnd.randint(0, 3) if min(w, h) > 8 else 0):
        bw, bd, bh = rnd.uniform(1.5, 4), rnd.uniform(1.5, 4), rnd.uniform(1.0, 2.6)
        cx, cy = rnd.uniform(x0 + 2 + bw / 2, x1 - 2 - bw / 2), rnd.uniform(y0 + 2 + bd / 2, y1 - 2 - bd / 2)
        box("MetalGrey", cx - bw / 2, cy - bd / 2, cx + bw / 2, cy + bd / 2, z, z + bh, scale=2.0)


def pitched_roof(b, x0, y0, x1, y1, z):
    """Gabled slate roof with its ridge along the street front, and chimney stacks at the party walls."""
    along_x = b.front in ("N", "S") or b.front is None
    pitch = 0.75
    if along_x:
        depth = y1 - y0
        rise = min(depth / 2 * pitch, 5.0)
        ym = (y0 + y1) / 2
        ridge = z + rise
        quad("RoofSlate", (x0, y0, z), (x1, y0, z), (x1, ym, ridge), (x0, ym, ridge),
             (x0 / 4, 0), (x1 / 4, 0), (x1 / 4, depth / 2 / 4 * 1.25), (x0 / 4, depth / 2 / 4 * 1.25))
        quad("RoofSlate", (x1, y1, z), (x0, y1, z), (x0, ym, ridge), (x1, ym, ridge),
             (x1 / 4, 0), (x0 / 4, 0), (x0 / 4, depth / 2 / 4 * 1.25), (x1 / 4, depth / 2 / 4 * 1.25))
        for x, yo in ((x0, (y0, y1)), (x1, (y1, y0))):
            bucket(b.style, x, ym).poly([(x, yo[0], z), (x, yo[1], z), (x, ym, ridge)] if x == x0 else
                                        [(x, yo[1], z), (x, yo[0], z), (x, ym, ridge)],
                                        [(0, 0), (depth / 24, 0), (depth / 48, rise / 27)])
        if rnd.random() < 0.8:
            cx = x0 + 0.1
            box("BrickRed", cx, ym - 1.2, cx + 0.9, ym + 1.2, ridge - 1.0, ridge + 1.4, scale=1.8)
    else:
        depth = x1 - x0
        rise = min(depth / 2 * pitch, 5.0)
        xm = (x0 + x1) / 2
        ridge = z + rise
        quad("RoofSlate", (x1, y0, z), (x1, y1, z), (xm, y1, ridge), (xm, y0, ridge),
             (y0 / 4, 0), (y1 / 4, 0), (y1 / 4, depth / 8 * 1.25), (y0 / 4, depth / 8 * 1.25))
        quad("RoofSlate", (x0, y1, z), (x0, y0, z), (xm, y0, ridge), (xm, y1, ridge),
             (y1 / 4, 0), (y0 / 4, 0), (y0 / 4, depth / 8 * 1.25), (y1 / 4, depth / 8 * 1.25))
        bucket(b.style, xm, y0).poly([(x0, y0, z), (x1, y0, z), (xm, y0, ridge)], [(0, 0), (depth / 24, 0), (depth / 48, rise / 27)])
        bucket(b.style, xm, y1).poly([(x1, y1, z), (x0, y1, z), (xm, y1, ridge)], [(0, 0), (depth / 24, 0), (depth / 48, rise / 27)])


def cornice(b, x0, y0, x1, y1, z, trim):
    o = 0.35
    for r in ((x0 - o, y0 - o, x1 + o, y0 + 0.4), (x0 - o, y1 - 0.4, x1 + o, y1 + o),
              (x0 - o, y0 + 0.4, x0 + 0.4, y1 - 0.4), (x1 - 0.4, y0 + 0.4, x1 + o, y1 - 0.4)):
        box(trim, *r, z - 0.45, z, scale=1.5)


def build(b):
    u_off = rnd.randrange(8) / 8
    v_off = 0.0
    x0, y0, x1, y1 = b.x0, b.y0, b.x1, b.y1
    trim = STYLE_TRIM[b.style]
    if b.kind == "splinter":
        return splinter(b)
    if b.kind == "pickle":
        return pickle(b)
    facade_walls(b, x0, y0, x1, y1, 0.0, b.height, u_off, P.SHOP_H if b.shop else 0.0, shop_front=b.front if b.shop else None)
    if b.shop:
        f = b.front
        o = 0.25
        ledge = {"N": (x0, y1, x1, y1 + o), "S": (x0, y0 - o, x1, y0), "E": (x1, y0, x1 + o, y1), "W": (x0 - o, y0, x0, y1)}[f]
        box("TrimWhite", *ledge, P.SHOP_H - 0.1, P.SHOP_H + 0.25, scale=1.5)
    z = b.height
    if b.kind == "tower":
        cx0, cy0, cx1, cy1 = x0, y0, x1, y1
        for inset, floors in b.setbacks:
            box("Concrete", cx0, cy0, cx1, cy1, z, z + 0.5, scale=2.0)
            cx0, cy0, cx1, cy1 = cx0 + inset, cy0 + inset, cx1 - inset, cy1 - inset
            fh = P.FACADES[b.style][1]
            facade_walls(b, cx0, cy0, cx1, cy1, z, z + floors * fh, u_off, 0.0)
            z += floors * fh
        flat_roof(b, cx0, cy0, cx1, cy1, z, parapet=1.4, trim="Concrete")
        if b.top > 120:
            w = (cx1 - cx0) * 0.3
            box("MetalGrey", (cx0 + cx1) / 2 - w / 2, (cy0 + cy1) / 2 - w / 2, (cx0 + cx1) / 2 + w / 2, (cy0 + cy1) / 2 + w / 2,
                z, z + 6, scale=2.0)
            mast = 0.4
            box("MetalGrey", (cx0 + cx1) / 2 - mast, (cy0 + cy1) / 2 - mast, (cx0 + cx1) / 2 + mast, (cy0 + cy1) / 2 + mast,
                z + 6, z + 26, scale=2.0)
        return
    if b.roof == "pitched":
        if b.style in ("FacadeStock", "FacadeRed", "FacadeStucco"):
            cornice(b, x0, y0, x1, y1, z, trim)
        pitched_roof(b, x0, y0, x1, y1, z)
    else:
        if b.kind in ("oldtown", "soho", "midtown"):
            cornice(b, x0, y0, x1, y1, z, trim)
        flat_roof(b, x0, y0, x1, y1, z, trim=trim if b.kind != "docks" else "BrickRed")


def splinter(b):
    """A tapering glass shard: four faces leaning in to a broken crown 250 m up."""
    cx, cy = (b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2
    half = (b.x1 - b.x0) / 2
    H = 250.0
    bay, fh = P.FACADES[b.style]
    rings = 18
    tops = [0.9, 0.6, 1.0, 0.75]   # each face stops at a different height, like shards
    for face in range(4):
        a0 = math.radians(45 + face * 90)
        a1 = math.radians(45 + (face + 1) * 90)
        for k in range(rings):
            t0, t1 = k / rings, (k + 1) / rings
            if t0 >= tops[face]:
                break
            t1 = min(t1, tops[face])
            r0 = half * math.sqrt(2) * (1 - 0.92 * t0)
            r1 = half * math.sqrt(2) * (1 - 0.92 * t1)
            p = [(cx + r0 * math.cos(a0), cy + r0 * math.sin(a0), H * t0), (cx + r0 * math.cos(a1), cy + r0 * math.sin(a1), H * t0),
                 (cx + r1 * math.cos(a1), cy + r1 * math.sin(a1), H * t1), (cx + r1 * math.cos(a0), cy + r1 * math.sin(a0), H * t1)]
            w0 = math.dist(p[0][:2], p[1][:2]) / (bay * 8)
            w1 = math.dist(p[3][:2], p[2][:2]) / (bay * 8)
            quad(b.style, *p, (0.5 - w0 / 2, H * t0 / (fh * 8)), (0.5 + w0 / 2, H * t0 / (fh * 8)),
                 (0.5 + w1 / 2, H * t1 / (fh * 8)), (0.5 - w1 / 2, H * t1 / (fh * 8)))
    # cap the inside of the open crown
    r = half * math.sqrt(2) * (1 - 0.92 * 0.6)
    z = H * 0.6
    ring = [(cx + r * math.cos(math.radians(45 + i * 90)), cy + r * math.sin(math.radians(45 + i * 90)), z) for i in range(4)]
    bucket("MetalGrey", cx, cy).poly(ring, [(0, 0), (1, 0), (1, 1), (0, 1)])


def pickle(b):
    """An egg of blue glass, 180 m tall."""
    cx, cy = (b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2
    R = (b.x1 - b.x0) / 2
    H = 180.0
    bay, fh = P.FACADES[b.style]
    seg, rings = 28, 26

    def radius(t):
        return R * max(0.04, math.sin(math.pi * (0.12 + 0.88 * t) ** 0.9) * (1 - 0.2 * t)) * (1.0 if t > 0 else 0.92)

    circumference = 2 * math.pi * R
    for k in range(rings):
        t0, t1 = k / rings, (k + 1) / rings
        r0, r1 = radius(t0), radius(t1)
        for s in range(seg):
            a0, a1 = 2 * math.pi * s / seg, 2 * math.pi * (s + 1) / seg
            p = [(cx + r0 * math.cos(a0), cy + r0 * math.sin(a0), H * t0), (cx + r0 * math.cos(a1), cy + r0 * math.sin(a1), H * t0),
                 (cx + r1 * math.cos(a1), cy + r1 * math.sin(a1), H * t1), (cx + r1 * math.cos(a0), cy + r1 * math.sin(a0), H * t1)]
            u0, u1 = s / seg * circumference / (bay * 8), (s + 1) / seg * circumference / (bay * 8)
            quad(b.style, *p, (u0, H * t0 / (fh * 8)), (u1, H * t0 / (fh * 8)), (u1, H * t1 / (fh * 8)), (u0, H * t1 / (fh * 8)))
    top = [(cx + radius(1) * math.cos(2 * math.pi * s / seg), cy + radius(1) * math.sin(2 * math.pi * s / seg), H) for s in range(seg)]
    bucket("MetalGrey", cx, cy).poly(top, [(0.5 + 0.5 * math.cos(2 * math.pi * s / seg), 0.5 + 0.5 * math.sin(2 * math.pi * s / seg)) for s in range(seg)])


# ----------------------------------------------------------------------------- park

def lay_park():
    x0, y0, x1, y1 = P.PARK["rect"]
    sw = P.SIDEWALK_MINOR
    slab((x0, y0, x1, y1), "Paving")
    gx0, gy0, gx1, gy1 = x0 + sw, y0 + sw, x1 - sw, y1 - sw
    cx, cy, rx, ry = P.LAKE
    z = K + 0.01
    n = 48
    # grass: fan from the lake's edge out to the park's edge
    rim = []
    for i in range(n):
        a = 2 * math.pi * i / n
        ex, ey = cx + (rx + 2.5) * math.cos(a), cy + (ry + 2.5) * math.sin(a)
        dx, dy = math.cos(a), math.sin(a)
        ts = []
        if dx > 1e-6: ts.append((gx1 - ex) / dx)
        if dx < -1e-6: ts.append((gx0 - ex) / dx)
        if dy > 1e-6: ts.append((gy1 - ey) / dy)
        if dy < -1e-6: ts.append((gy0 - ey) / dy)
        t = min(ts)
        rim.append(((ex, ey), (ex + dx * t, ey + dy * t)))
    corners = [(gx1, gy1), (gx0, gy1), (gx0, gy0), (gx1, gy0)]
    for i in range(n):
        (ia, oa), (ib, ob) = rim[i], rim[(i + 1) % n]
        pts = [ia, oa]
        aa, ab = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        for c in corners:   # include a corner when the fan sweeps past it
            ca = math.atan2(c[1] - cy, c[0] - cx) % (2 * math.pi)
            if aa < ca <= ab:
                pts.append(c)
        pts += [ob, ib]
        bucket("Grass", ia[0], ia[1]).poly([(p[0], p[1], z) for p in pts], [(p[0] / 6, p[1] / 6) for p in pts])
    # the lake: stone edge, then water a little lower
    for i in range(n):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        o0 = (cx + (rx + 2.5) * math.cos(a0), cy + (ry + 2.5) * math.sin(a0))
        o1 = (cx + (rx + 2.5) * math.cos(a1), cy + (ry + 2.5) * math.sin(a1))
        i0 = (cx + rx * math.cos(a0), cy + ry * math.sin(a0))
        i1 = (cx + rx * math.cos(a1), cy + ry * math.sin(a1))
        quad("Concrete", (i0[0], i0[1], z), (i1[0], i1[1], z), (o1[0], o1[1], z), (o0[0], o0[1], z),
             (0, 0), (1, 0), (1, 0.3), (0, 0.3))
        wall("Concrete", i0, i1, -0.4, z, 0, 2, 0, 2)
    water = [(cx + rx * math.cos(2 * math.pi * i / n), cy + ry * math.sin(2 * math.pi * i / n), -0.25) for i in range(n)]
    bucket("PondWater", cx, cy).poly(water, [(w[0] / 20, w[1] / 20) for w in water])
    # gravel paths
    for (ax, ay), (bx, by) in P.PARK_PATHS:
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy)
        nx, ny = -dy / L * 3, dx / L * 3
        segs = int(L // 20) + 1
        for k in range(segs):
            t0, t1 = k / segs, (k + 1) / segs
            pa = (ax + dx * t0, ay + dy * t0)
            pb = (ax + dx * t1, ay + dy * t1)
            if P.in_lake((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2, 1):
                continue
            zz = z + 0.02
            quad("Gravel", (pa[0] - nx, pa[1] - ny, zz), (pb[0] - nx, pb[1] - ny, zz), (pb[0] + nx, pb[1] + ny, zz),
                 (pa[0] + nx, pa[1] + ny, zz), (0, t0 * L / 4), (0, t1 * L / 4), (1.5, t1 * L / 4), (1.5, t0 * L / 4))


def lay_greens():
    for g in P.GREENS:
        ground("Grass", *g, K + 0.005, 6.0)


# ----------------------------------------------------------------------------- props

def mesh_object(name, parts, collection):
    """parts: {material: Bucket}. Returns a parent empty with one child mesh per material."""
    root = bpy.data.objects.new(name, None)
    collection.objects.link(root)
    for mat, bk in parts.items():
        me = bpy.data.meshes.new(f"{name}_{mat}")
        me.from_pydata(bk.v, [], bk.f)
        uvl = me.uv_layers.new(name="UVMap")
        k = 0
        for poly, uvs in zip(me.polygons, bk.uv):
            for li, uv in zip(poly.loop_indices, uvs):
                uvl.data[li].uv = uv
        if mat in ("Foliage", "Leaves", "Bark", "MetalGrey", "Iron", "LanternGlow"):
            for poly in me.polygons:
                poly.use_smooth = True
        me.update()
        ob = bpy.data.objects.new(f"{name}_{mat}", me)
        ob.parent = root
        collection.objects.link(ob)
        assign(ob, mat)
    return root


class PropMaker:
    def __init__(self):
        self.parts = {}

    def b(self, mat):
        return self.parts.setdefault(mat, Bucket())

    def box(self, mat, x0, y0, z0, x1, y1, z1, s=1.0):
        bk = self.b(mat)
        c = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        for (px, py), (qx, qy) in zip(c, c[1:] + c[:1]):
            L = math.hypot(qx - px, qy - py)
            bk.poly([(px, py, z0), (qx, qy, z0), (qx, qy, z1), (px, py, z1)], [(0, 0), (L * s, 0), (L * s, (z1 - z0) * s), (0, (z1 - z0) * s)])
        bk.poly([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], [(0, 0), (1, 0), (1, 1), (0, 1)])
        bk.poly([(x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0)], [(0, 0), (1, 0), (1, 1), (0, 1)])

    def cyl(self, mat, x, y, z0, z1, r0, r1, n=8, cap=True, s=1.0):
        bk = self.b(mat)
        for i in range(n):
            a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
            p = [(x + r0 * math.cos(a0), y + r0 * math.sin(a0), z0), (x + r0 * math.cos(a1), y + r0 * math.sin(a1), z0),
                 (x + r1 * math.cos(a1), y + r1 * math.sin(a1), z1), (x + r1 * math.cos(a0), y + r1 * math.sin(a0), z1)]
            bk.poly(p, [(i / n * s, 0), ((i + 1) / n * s, 0), ((i + 1) / n * s, (z1 - z0) * s / 2), (i / n * s, (z1 - z0) * s / 2)])
        if cap:
            bk.poly([(x + r1 * math.cos(2 * math.pi * i / n), y + r1 * math.sin(2 * math.pi * i / n), z1) for i in range(n)],
                    [(0.5 + 0.5 * math.cos(2 * math.pi * i / n), 0.5 + 0.5 * math.sin(2 * math.pi * i / n)) for i in range(n)])

    def blob(self, mat, cx, cy, cz, rx, ry, rz, seed, rough=0.22, sub=2):
        """A lumpy ellipsoid (an icosphere pushed about by noise)."""
        rr = random.Random(seed)
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1.0)
        bk = self.b(mat)
        bumps = [(Vector((rr.uniform(-1, 1), rr.uniform(-1, 1), rr.uniform(-1, 1))).normalized(), rr.uniform(0.1, rough)) for _ in range(7)]
        pos = {}
        for v in bm.verts:
            n = v.co.normalized()
            k = 1.0 + sum(a * max(0.0, n.dot(d)) ** 3 for d, a in bumps) - rough * 0.4
            pos[v.index] = (cx + n.x * rx * k, cy + n.y * ry * k, cz + n.z * rz * k)
        for f in bm.faces:
            pts = [pos[v.index] for v in f.verts]
            uvs = [(0.5 + 0.5 * math.atan2(v.co.y, v.co.x) / math.pi, 0.5 + 0.5 * v.co.z) for v in f.verts]
            uvs = [(u * 2.5, w * 2.5) for u, w in uvs]
            bk.poly(pts, uvs)
        bm.free()


def make_props(collection):
    protos = {}
    for name, h, crown, seed in (("TreeA", 11.0, 4.2, 1), ("TreeB", 8.5, 3.4, 2), ("TreeC", 13.0, 4.8, 3)):
        m = PropMaker()
        m.cyl("Bark", 0, 0, 0, h * 0.55, 0.32, 0.2, n=9, cap=False, s=1.0)
        rr = random.Random(seed)
        for k in range(3):   # main limbs
            a = 2 * math.pi * k / 3 + rr.random()
            m.cyl("Bark", math.cos(a) * 0.5, math.sin(a) * 0.5, h * 0.5, h * 0.72, 0.16, 0.08, n=6, cap=False)
        clumps = [(0, 0, h * 0.72, crown, crown, crown * 0.75)]
        for k in range(5):
            a = 2 * math.pi * k / 5 + rr.random() * 0.6
            d = crown * rr.uniform(0.45, 0.7)
            clumps.append((math.cos(a) * d, math.sin(a) * d, h * rr.uniform(0.62, 0.85), crown * 0.62, crown * 0.62, crown * 0.5))
        for i, (x, y, z, rx, ry, rz) in enumerate(clumps):
            m.blob("Foliage", x, y, z, rx * 0.9, ry * 0.9, rz * 0.9, seed * 10 + i, sub=1)
            m.blob("Leaves", x, y, z, rx * 1.04, ry * 1.04, rz * 1.06, seed * 10 + i + 5, rough=0.3, sub=2)
        protos[name] = m
    # street lamp: tall grey pole with a flat LED head over the road (+x is towards the road)
    m = PropMaker()
    m.cyl("MetalGrey", 0, 0, 0, 0.5, 0.16, 0.12, n=10)
    m.cyl("MetalGrey", 0, 0, 0.5, 8.0, 0.09, 0.065, n=10)
    m.box("MetalGrey", 0, -0.05, 7.8, 1.6, 0.05, 7.9)
    m.box("MetalGrey", 1.2, -0.22, 7.72, 2.2, 0.22, 7.92)
    m.box("LampGlow", 1.25, -0.18, 7.70, 2.15, 0.18, 7.72)
    protos["StreetLamp"] = m
    # riverside lamp: black iron post and a lantern
    m = PropMaker()
    m.cyl("Iron", 0, 0, 0, 0.6, 0.2, 0.14, n=10)
    m.cyl("Iron", 0, 0, 0.6, 3.6, 0.07, 0.06, n=10)
    m.cyl("Iron", 0, 0, 3.6, 3.75, 0.2, 0.2, n=8)
    m.cyl("LanternGlow", 0, 0, 3.75, 4.25, 0.18, 0.23, n=8)
    m.cyl("Iron", 0, 0, 4.25, 4.45, 0.26, 0.04, n=8)
    protos["RiverLamp"] = m
    # traffic signal: pole with a three-lamp head facing +x
    m = PropMaker()
    m.cyl("Iron", 0, 0, 0, 3.4, 0.07, 0.07, n=8)
    m.box("Iron", -0.15, -0.18, 2.2, 0.15, 0.18, 3.4)
    for i, mat in enumerate(("SignalGreen", "SignalAmber", "SignalRed")):
        z = 2.4 + i * 0.36
        m.box(mat, 0.15, -0.11, z, 0.17, 0.11, z + 0.22)
    protos["TrafficSignal"] = m
    # bench
    m = PropMaker()
    for x in (-0.8, 0.8):
        m.box("Iron", x - 0.04, -0.25, 0, x + 0.04, 0.25, 0.45)
        m.box("Iron", x - 0.04, 0.2, 0.45, x + 0.04, 0.26, 0.9)
    for k in range(3):
        m.box("BenchWood", -1.0, -0.25 + k * 0.16, 0.42, 1.0, -0.13 + k * 0.16, 0.46)
    for k in range(2):
        m.box("BenchWood", -1.0, 0.24, 0.55 + k * 0.17, 1.0, 0.27, 0.67 + k * 0.17)
    protos["Bench"] = m
    m = PropMaker()
    m.cyl("Iron", 0, 0, 0, 0.95, 0.26, 0.28, n=10)
    m.cyl("PaintYellow", 0, 0, 0.8, 0.86, 0.285, 0.285, n=10, cap=False)
    protos["Bin"] = m
    # riverside railing, 4 m long
    m = PropMaker()
    for k in range(17):
        x = -2 + k * 0.25
        m.box("Iron", x - 0.012, -0.012, 0, x + 0.012, 0.012, 1.05)
    m.box("Iron", -2, -0.03, 1.02, 2, 0.03, 1.1)
    m.box("Iron", -2, -0.02, 0.1, 2, 0.02, 0.14)
    protos["Railing"] = m
    out = {}
    for name, m in protos.items():
        out[name] = mesh_object(name, m.parts, collection)
    return out


# ----------------------------------------------------------------------------- materials (for renders)

def image(path, colour=True):
    img = bpy.data.images.load(path, check_existing=True)
    if not colour:
        img.colorspace_settings.name = "Non-Color"
    return img


MATS = {}


def material(name):
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]

    def tex(path, colour=True, alpha=False):
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = image(path, colour)
        return n

    def textured(prefix, emission=False, folder="City", smooth_scale=1.0, tint=None):
        base = tex(os.path.join(TEX, folder, f"{prefix}_BaseColor.jpg"))
        if tint:
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.inputs[0].default_value = 1.0
            nt.links.new(base.outputs[0], mix.inputs[6])
            mix.inputs[7].default_value = (*tint, 1)
            nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
        else:
            nt.links.new(base.outputs[0], bsdf.inputs["Base Color"])
        nrm = tex(os.path.join(TEX, folder, f"{prefix}_Normal.png"), colour=False)
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(nrm.outputs[0], nm.inputs[1])
        nt.links.new(nm.outputs[0], bsdf.inputs["Normal"])
        mask = tex(os.path.join(TEX, folder, f"{prefix}_Mask.png"), colour=False)
        inv = nt.nodes.new("ShaderNodeMath")
        inv.operation = "SUBTRACT"
        inv.inputs[0].default_value = 1.0
        nt.links.new(mask.outputs["Alpha"], inv.inputs[1])
        nt.links.new(inv.outputs[0], bsdf.inputs["Roughness"])
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(mask.outputs[0], sep.inputs[0])
        nt.links.new(sep.outputs[0], bsdf.inputs["Metallic"])
        if emission:
            em = tex(os.path.join(TEX, folder, f"{prefix}_Emission.png"))
            nt.links.new(em.outputs[0], bsdf.inputs["Emission Color"])
            bsdf.inputs["Emission Strength"].default_value = 0.0
            m["night_emission"] = 1

    flat = {
        "TrimWhite": ((0.62, 0.61, 0.57), 0.5), "MetalGrey": ((0.32, 0.33, 0.34), 0.55), "Iron": ((0.02, 0.025, 0.028), 0.6),
        "BenchWood": ((0.2, 0.11, 0.06), 0.4), "PaintWhite": ((0.75, 0.75, 0.72), 0.45), "PaintYellow": ((0.75, 0.52, 0.04), 0.45),
        "BrickRed": ((0.35, 0.14, 0.09), 0.25),
    }
    if name in flat:
        c, s = flat[name]
        bsdf.inputs["Base Color"].default_value = (*[v ** 2.2 for v in c], 1)
        bsdf.inputs["Roughness"].default_value = 1 - s
        if name in ("MetalGrey", "Iron"):
            bsdf.inputs["Metallic"].default_value = 0.6
    elif name.startswith("Facade") or name == "Shopfront":
        textured(name, emission=True)
    elif name in ("Paving", "Grass", "Gravel", "RoofFlat", "RoofSlate", "Concrete", "Bark"):
        textured(name)
    elif name == "Foliage":
        textured("Grass", tint=(0.55, 0.85, 0.45))
    elif name == "Leaves":
        base = tex(os.path.join(TEX, "City/Leaves_BaseColor.png"))
        nt.links.new(base.outputs[0], bsdf.inputs["Base Color"])
        nt.links.new(base.outputs["Alpha"], bsdf.inputs["Alpha"])
        bsdf.inputs["Roughness"].default_value = 0.6
        m.blend_method = "CLIP" if hasattr(m, "blend_method") else None
    elif name == "Road":
        base = tex(os.path.join(TEX, "Road_BaseColor.jpg"))
        nt.links.new(base.outputs[0], bsdf.inputs["Base Color"])
        nrm = tex(os.path.join(TEX, "Road_Normal.png"), colour=False)
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(nrm.outputs[0], nm.inputs[1])
        nt.links.new(nm.outputs[0], bsdf.inputs["Normal"])
        mask = tex(os.path.join(TEX, "Road_MetallicSmoothness.png"), colour=False)
        inv = nt.nodes.new("ShaderNodeMath")
        inv.operation = "SUBTRACT"
        inv.inputs[0].default_value = 1.0
        nt.links.new(mask.outputs["Alpha"], inv.inputs[1])
        nt.links.new(inv.outputs[0], bsdf.inputs["Roughness"])
        m["wet"] = 1
    elif name == "Quay":
        base = tex(os.path.join(TEX, "Quay_BaseColor.jpg"))
        nt.links.new(base.outputs[0], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.5
    elif name in ("Water", "PondWater"):
        bsdf.inputs["Base Color"].default_value = (0.01, 0.018, 0.022, 1)
        bsdf.inputs["Roughness"].default_value = 0.04
        nrm = tex(os.path.join(TEX, "Water_Normal.png"), colour=False)
        mp = nt.nodes.new("ShaderNodeMapping")
        tc = nt.nodes.new("ShaderNodeTexCoord")
        nt.links.new(tc.outputs["UV"], mp.inputs[0])
        mp.inputs["Scale"].default_value = (3, 3, 3)
        nt.links.new(mp.outputs[0], nrm.inputs[0])
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs[0].default_value = 0.35
        nt.links.new(nrm.outputs[0], nm.inputs[1])
        nt.links.new(nm.outputs[0], bsdf.inputs["Normal"])
    elif name in ("LampGlow", "LanternGlow", "SignalRed", "SignalAmber", "SignalGreen"):
        col = {"LampGlow": (1.0, 0.82, 0.6), "LanternGlow": (1.0, 0.62, 0.3), "SignalRed": (1, 0.05, 0.03),
               "SignalAmber": (1, 0.45, 0.02), "SignalGreen": (0.1, 1, 0.45)}[name]
        bsdf.inputs["Base Color"].default_value = (*[c * 0.3 for c in col], 1)
        bsdf.inputs["Emission Color"].default_value = (*col, 1)
        bsdf.inputs["Emission Strength"].default_value = 0.0
        m["lamp"] = 1
    MATS[name] = m
    return m


def assign(ob, mat):
    ob.data.materials.clear()
    ob.data.materials.append(material(mat))


# ----------------------------------------------------------------------------- build it

def objects_from_buckets(collection, group):
    made = []
    for (g, ix, iy, mat), bk in sorted(BUCKETS.items()):
        if g != group or not bk.f:
            continue
        name = f"{g}{ix}x{iy}_{mat}"
        me = bpy.data.meshes.new(name)
        me.from_pydata(bk.v, [], bk.f)
        uvl = me.uv_layers.new(name="UVMap")
        for poly, uvs in zip(me.polygons, bk.uv):
            for li, uv in zip(poly.loop_indices, uvs):
                uvl.data[li].uv = uv
        me.validate()
        me.update()
        ob = bpy.data.objects.new(name, me)
        collection.objects.link(ob)
        assign(ob, mat)
        made.append(ob)
    return made


def main():
    city = bpy.data.collections.new("City")
    scene.collection.children.link(city)
    props = bpy.data.collections.new("Props")
    scene.collection.children.link(props)

    print("roads"); lay_roads(); lay_lines()
    print("blocks"); lay_blocks(); lay_greens(); lay_park()
    print("river and hills"); lay_river(); lay_hills()
    print("buildings", len(P.BUILDINGS))
    for b in P.BUILDINGS:
        build(b)
    made = []
    for g in ("L", "W", "H"):
        made += objects_from_buckets(city, g)
    tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in made)
    print(f"{len(made)} city parts, {tris} triangles")

    protos = make_props(props)

    os.makedirs(os.path.join(ENV, "City"), exist_ok=True)
    P.write_json(os.path.join(ENV, "City/Lundown.json"))
    P.paint_map(os.path.join(ROOT, "Assets/_BigG/UI/Map.png"))

    def export(path, objs):
        bpy.ops.object.select_all(action="DESELECT")
        for o in objs:
            o.select_set(True)
        bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"MESH", "EMPTY"}, mesh_smooth_type="FACE",
                                 axis_forward="-Z", axis_up="Y", apply_scale_options="FBX_SCALE_NONE", path_mode="STRIP",
                                 bake_anim=False, use_mesh_modifiers=False)
        print("wrote", path)

    export(os.path.join(ENV, "City/Lundown.fbx"), made)
    export(os.path.join(ENV, "City/Lundown_Props.fbx"), [o for o in props.objects])

    if BLEND:
        place_for_render(protos)
        bpy.ops.wm.save_as_mainfile(filepath=BLEND)
        print("saved", BLEND)


def place_for_render(protos):
    """Linked copies of every prop, and the hand-built street and river set, for still renders."""
    placed = bpy.data.collections.new("Placed")
    scene.collection.children.link(placed)
    hidden = bpy.data.collections["Props"]
    hidden.hide_render = True
    hidden.hide_viewport = True
    for kind, x, y, z, yaw in P.PROPS:
        root = protos[kind]
        for child in root.children:
            ob = bpy.data.objects.new(f"{kind}", child.data)
            ob.location = (x, y, z)
            ob.rotation_euler = (0, 0, math.radians(yaw))
            placed.objects.link(ob)
    for f in ("Street/Street.fbx", "Harbour/Harbour.fbx"):
        bpy.ops.import_scene.fbx(filepath=os.path.join(ENV, f))


if __name__ == "__main__":
    main()
