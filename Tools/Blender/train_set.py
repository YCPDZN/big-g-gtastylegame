"""
The train carriage and the London that slides past it.

    blender -b -P Tools/Blender/train_set.py -- <project root> [--blend out.blend]

Writes Environment/Train/Train.fbx. Objects are named In_<material> (the carriage) and Out_<material> (one 240 m stretch of
trackside, which the game repeats and moves). Gareth sits at the origin facing -Y; the window is at his left, +X.
"""
import math
import os
import random
import sys

import bpy
import bmesh
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ROOT = argv[0] if argv else os.getcwd()
BLEND = argv[argv.index("--blend") + 1] if "--blend" in argv else None
sys.path.insert(0, os.path.join(ROOT, "Tools/Blender"))
import lundown_plan as plan
rnd = random.Random(11)
bpy.ops.wm.read_factory_settings(use_empty=True)

XC, HALF = -.98, 1.38                    # middle of the carriage, and half its width inside
WALL = XC + HALF
BAY = 2.14
WIN = -.62                               # middle of Gareth's window
BAYS = range(-4, 4)
Y0, Y1 = WIN - 4.5 * BAY, WIN + 3.5 * BAY
SILL, HEAD, WW = .80, 1.63, 1.74         # window: bottom, top, width
parts = {}


def bucket(mat):
    if mat not in parts:
        bm = bmesh.new()
        bm.loops.layers.uv.new("UVMap")
        parts[mat] = bm
    return parts[mat]


def add(mat, verts, faces, scale=1.0, uvs=None, smooth=False, bevel=0.0):
    """Adds a mesh. Without uvs it is mapped by projection, one repeat every `scale` metres."""
    bm = bmesh.new()
    vs = [bm.verts.new(v) for v in verts]
    fs = [bm.faces.new([vs[i] for i in f]) for f in faces]
    if uvs is None:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=3, profile=.6, affect="EDGES", clamp_overlap=True)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    out = bucket(mat)
    layer = out.loops.layers.uv.active
    new = {v: out.verts.new(v.co) for v in bm.verts}
    for i, f in enumerate(list(bm.faces)):
        g = out.faces.new([new[v] for v in f.verts])
        g.smooth = smooth or bevel > 0
        n = f.normal
        for k, (lp, v) in enumerate(zip(g.loops, f.verts)):
            if uvs is not None:
                lp[layer].uv = uvs[i][k]
                continue
            c = v.co
            ax = max(range(3), key=lambda a: abs(n[a]))
            lp[layer].uv = ((c.y, c.z), (c.x, c.z), (c.x, c.y))[ax][0] / scale, ((c.y, c.z), (c.x, c.z), (c.x, c.y))[ax][1] / scale
    bm.free()


def box(mat, x0, y0, z0, x1, y1, z1, bevel=0.0, scale=1.0):
    x0, x1 = sorted((x0, x1)); y0, y1 = sorted((y0, y1))
    v = [(x, y, z) for z in (z0, z1) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    add(mat, v, [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], scale, None, False, bevel)


def prism(mat, profile, x0, x1, bevel=0.0, scale=1.0, smooth=False):
    """A (y, z) outline stretched from x0 to x1."""
    n = len(profile)
    v = [(x0, y, z) for y, z in profile] + [(x1, y, z) for y, z in profile]
    add(mat, v, [tuple(range(n))[::-1], tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], scale, None, smooth, bevel)


def tube(mat, a, b, r, n=10):
    a, b = Vector(a), Vector(b)
    d = (b - a).normalized()
    u = d.orthogonal().normalized()
    w = d.cross(u)
    ring = [u * math.cos(6.2832 * i / n) * r + w * math.sin(6.2832 * i / n) * r for i in range(n)]
    add(mat, [a + p for p in ring] + [b + p for p in ring], [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)] + [tuple(range(n))[::-1], tuple(range(n, 2 * n))], .2, None, True)


# ----------------------------------------------------------------------------- carriage
def shell():
    box("In_Floor", XC - HALF, Y0, -.04, XC + HALF, Y1, 0, scale=.6)
    outline = [(HALF, 1.98), (1.30, 2.12), (1.12, 2.22), (.80, 2.27), (.40, 2.29), (0, 2.30)]
    outline = outline + [(-x, z) for x, z in outline[-2::-1]]
    v = [(XC + x, Y0, z) for x, z in outline] + [(XC + x, Y1, z) for x, z in outline]
    n = len(outline)
    add("In_Ceiling", v, [(i, i + 1, n + i + 1, n + i) for i in range(n - 1)], 1, [[(0, 0)] * 4] * (n - 1), smooth=True)
    for s in (-1, 1):                                                       # both side walls
        face = XC + s * HALF
        skin = XC + s * (HALF + .075)
        rng_ = [(WIN + k * BAY - WW / 2, WIN + k * BAY + WW / 2) for k in BAYS]
        for a, b, m in ((face, face + s * .045, "In_Wall"), (face + s * .045, skin, "In_Paint")):
            box(m, a, Y0, -.25 if m == "In_Paint" else 0, b, Y1, SILL)
            box(m, a, Y0, HEAD, b, Y1, 2.02 if m == "In_Wall" else 2.35)
            edges = [Y0] + [e for r in rng_ for e in r] + [Y1]
            for y0, y1 in zip(edges[::2], edges[1::2]):
                box(m, a, y0, SILL, b, y1, HEAD)
        box("In_Stripe", skin, Y0, .62, skin + s * .004, Y1, .74)
        for y0, y1 in rng_:                                                 # rubber surround, sill and glass
            r = .035
            for a in (face - s * .006, skin - s * .02):
                x0, x1 = a, a + s * .026
                box("In_Rubber", x0, y0 - .004, SILL - .004, x1, y1 + .004, SILL + r)
                box("In_Rubber", x0, y0 - .004, HEAD - r, x1, y1 + .004, HEAD + .004)
                box("In_Rubber", x0, y0 - .004, SILL, x1, y0 + r, HEAD)
                box("In_Rubber", x0, y1 - r, SILL, x1, y1 + .004, HEAD)
            gx = face + s * .04
            add("In_Glass", [(gx, y0, SILL), (gx, y1, SILL), (gx, y1, HEAD), (gx, y0, HEAD)], [(0, 1, 2, 3)], 1, [[(0, 0), (1, 0), (1, 1), (0, 1)]])
        # heater grille along the floor, and the luggage rack
        box("In_Trim", face, Y0, .02, face - s * .06, Y1, .17, .01)
        for k in BAYS:
            y = WIN + k * BAY + BAY / 2
            prism("In_Trim", [(y - .02, 1.70), (y + .02, 1.70), (y + .02, 1.93), (y - .02, 1.93)], face, face - s * .06)
            box("In_Trim", face, y - .018, 1.735, face - s * .36, y + .018, 1.76)
        for d in (.36, .30, .20, .10, .03):
            tube("In_Steel", (face - s * d, Y0, 1.768), (face - s * d, Y1, 1.768), .013 if d == .36 else .007)
        tube("In_Steel", (face - s * .37, Y0, 1.81), (face - s * .37, Y1, 1.81), .009)
        # light strips
        lx = XC + s * .56
        box("In_Light", lx - .05, Y0 + .1, 2.258, lx + .05, Y1 - .1, 2.272)
        box("In_Trim", lx - .07, Y0, 2.266, lx + .07, Y1, 2.30)
    for y, s in ((Y0, 1), (Y1, -1)):                                        # ends, each with a door and a board over it
        box("In_Wall", XC - HALF, y, 0, XC - .42, y + s * .06, 2.3)
        box("In_Wall", XC + .42, y, 0, XC + HALF, y + s * .06, 2.3)
        box("In_Wall", XC - .42, y, 2.0, XC + .42, y + s * .06, 2.3)
        box("In_Trim", XC - .42, y, 0, XC + .42, y + s * .03, 2.0)
        box("In_Dark", XC - .26, y + s * .03, .95, XC + .26, y + s * .036, 1.8)
        tube("In_Rail", (XC + .33, y + s * .075, .8), (XC + .33, y + s * .075, 1.4), .014)
        box("In_Dark", XC - .40, y + s * .06, 2.03, XC + .40, y + s * .10, 2.17)
        q = y + s * .102
        a, b = (XC + .37, XC - .37) if s > 0 else (XC - .37, XC + .37)       # reads left to right from inside
        add("In_Board", [(a, q, 2.054), (b, q, 2.054), (b, q, 2.146), (a, q, 2.146)], [(0, 1, 2, 3)], 1, [[(0, 0), (1, 0), (1, 1), (0, 1)]])


def seat(x, y, f, aisle):
    """One seat at x with the sitter's hips at y, facing -Y (f = 1) or +Y (f = -1). aisle: which side the aisle is on."""
    Y = lambda v: y + f * v
    w = .222
    cushion = [(Y(-.40), .37), (Y(-.41), .43), (Y(-.36), .465), (Y(.10), .445), (Y(.16), .40), (Y(.14), .35)]
    prism("In_Seat", cushion, x - w, x + w, .022, .4)
    back = [(Y(.115), .43), (Y(.135), .60), (Y(.175), .85), (Y(.235), 1.06), (Y(.30), 1.05), (Y(.27), .80), (Y(.22), .43)]
    prism("In_Seat", back, x - w, x + w, .022, .4)
    prism("In_Head", [(Y(.232), 1.055), (Y(.236), 1.14), (Y(.262), 1.215), (Y(.315), 1.21), (Y(.32), 1.05)], x - w * .82, x + w * .82, .02, .4)
    shell_ = [(Y(.215), .30), (Y(.265), .62), (Y(.31), .95), (Y(.335), 1.20), (Y(.352), 1.20), (Y(.335), .92), (Y(.29), .58), (Y(.25), .30)]
    prism("In_Trim", shell_, x - w - .006, x + w + .006, .006)
    prism("In_Trim", [(Y(-.38), .33), (Y(-.38), .365), (Y(.24), .365), (Y(.24), .30)], x - w, x + w, .005)
    box("In_Dark", x - .05, Y(-.12), 0, x + .05, Y(.12), .34)
    if aisle:
        ax = x + aisle * (w + .022)
        box("In_Trim", ax - .02, Y(-.24), .615, ax + .02, Y(.17), .645, .009)
        box("In_Trim", ax - .012, Y(.05), .36, ax + .012, Y(.15), .63, .004)
        hx = x + aisle * .13
        tube("In_Rail", (hx, Y(.335), 1.17), (hx, Y(.335), 1.255), .012)     # grab handle on the corner
        tube("In_Rail", (hx, Y(.335), 1.25), (hx + aisle * .11, Y(.335), 1.25), .012)
        tube("In_Rail", (hx + aisle * .11, Y(.335), 1.255), (hx + aisle * .11, Y(.335), 1.13), .012)


def bays():
    for k in BAYS:
        o = k * BAY
        for s in (1, -1):                                                   # window side, far side
            xs = [0, -.485] if s > 0 else [2 * XC, 2 * XC + .485]
            for j, x in enumerate(xs):
                aisle = -s if j == 1 else 0
                seat(x, o, 1, aisle)
                seat(x, o - 1.56, -1, aisle)
            # table
            tx0, tx1 = (WALL, -.60) if s > 0 else (2 * XC - WALL, 2 * XC + .60)
            box("In_Table", tx0, o - 1.09, .718, tx1, o - .47, .745, .012)
            box("In_Trim", tx0, o - .82, .55, tx0 - s * .5, o - .74, .72, .006)
            tube("In_Steel", (tx1 + s * .28, o - .78, 0), (tx1 + s * .28, o - .78, .72), .02)


def props():
    """What he has with him: a coffee, a folder and a pen."""
    n = 28
    cx, cy, z = -.235, -.90, .745
    prof = [(.026, 0), (.028, .004), (.038, .100), (.0385, .102)]
    v, f = [], []
    for r, h in prof:
        v += [(cx + r * math.cos(6.2832 * i / n), cy + r * math.sin(6.2832 * i / n), z + h) for i in range(n)]
    for j in range(len(prof) - 1):
        f += [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for i in range(n)]
    add("In_Cup", v, f + [tuple(range(n))[::-1]], .1, None, True)
    v, f = [], []
    prof = [(.041, .100), (.041, .107), (.036, .109), (.034, .115), (.0, .115)]
    for r, h in prof:
        v += [(cx + max(r, .0005) * math.cos(6.2832 * i / n), cy + max(r, .0005) * math.sin(6.2832 * i / n), z + h) for i in range(n)]
    for j in range(len(prof) - 1):
        f += [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for i in range(n)]
    add("In_Dark", v, f, .1, None, True)
    a = math.radians(14)
    def turned(mat, w, l, z0, z1, ox=0, oy=0):
        c, s = math.cos(a), math.sin(a)
        pts = [(ox + x, oy + y) for x, y in ((-w / 2, -l / 2), (w / 2, -l / 2), (w / 2, l / 2), (-w / 2, l / 2))]
        p = [(.16 + x * c - y * s, -.84 + x * s + y * c) for x, y in pts]
        add(mat, [(x, y, z0) for x, y in p] + [(x, y, z1) for x, y in p], [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], .3)
    turned("In_Folder", .235, .32, .745, .748)
    turned("In_Paper", .21, .297, .748, .752, .004, .006)
    turned("In_Folder", .235, .32, .752, .7545)
    tube("In_Dark", (.03, -.76, .7595), (.10, -.64, .7595), .0042)


# ----------------------------------------------------------------------------- outside
G = -7.0            # street level; the railway is up on a viaduct
L = 240.0


def wall(mat, p0, p1, z0, z1, u0, us, v0, vs):
    d = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    add(mat, [(*p0, z0), (*p1, z0), (*p1, z1), (*p0, z1)], [(0, 1, 2, 3)], 1,
        [[(u0, v0), (u0 + d / us, v0), (u0 + d / us, v0 + (z1 - z0) / vs), (u0, v0 + (z1 - z0) / vs)]])


def building(style, x0, y0, x1, y1, floors, pitched):
    bay, fh = plan.FACADES[style]
    top = G + floors * fh
    u = rnd.randrange(8) / 8
    c = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for p, q in ((c[3], c[0]), (c[0], c[1]), (c[2], c[3])):                 # the three sides a passenger can see
        wall(style, p, q, G, top, u, bay * 8, rnd.randrange(8) / 8, fh * 8)
    if pitched:
        d = x1 - x0
        r = top + d * .36
        m = (x0 + x1) / 2
        s = math.hypot(d / 2, r - top)
        add("RoofSlate", [(x0 - .3, y0, top - .15), (x0 - .3, y1, top - .15), (m, y1, r), (m, y0, r)], [(3, 2, 1, 0)], 1,
            [[(0, s / 3), ((y1 - y0) / 3, s / 3), ((y1 - y0) / 3, 0), (0, 0)]])
        for y in (y0, y1):
            wall_ = [(x0, y, top), (x1, y, top), (m, y, r)]
            add("Brick", wall_, [(0, 1, 2) if y == y0 else (2, 1, 0)], 2.0)
        for y in (y0 + .5, y1 - .5):
            box("Brick", m - .5, y - .4, r - .8, m + .5, y + .4, r + 1.5, scale=2.0)
            for k in (-.25, .25):
                tube("Pot", (m + k, y, r + 1.5), (m + k, y, r + 2.0), .13, 8)
    else:
        add("RoofFlat", [(x0, y0, top), (x1, y0, top), (x1, y1, top), (x0, y1, top)], [(0, 1, 2, 3)], 6.0)
        box("Concrete", x0 - .1, y0 - .1, top, x0 + .3, y1 + .1, top + .9, scale=2.0)
        for _ in range(2):
            w = rnd.uniform(2, 4)
            cx, cy = rnd.uniform(x0 + 3, x1 - 3), rnd.uniform(y0 + 3, y1 - 3)
            box("Metal", cx - w / 2, cy - w / 2, top, cx + w / 2, cy + w / 2, top + rnd.uniform(1.2, 2.8), scale=2.0)


def row(x, depth, gap, widths, floors, styles, pitched):
    y = -L / 2
    while y < L / 2 - 4:
        w = min(rnd.choice(widths), L / 2 - y)
        if L / 2 - (y + w) < min(widths) * .6:
            w = L / 2 - y
        style = rnd.choice(styles)
        x0 = x + rnd.uniform(0, 1.5) * (0 if pitched else 2)
        building(style, x0, y, x0 + depth * rnd.uniform(.85, 1.15), y + w - (gap if rnd.random() < .4 else .02), rnd.choice(floors), pitched)
        y += w


def outside():
    h = L / 2
    add("Gravel", [(.75, -h, -1.28), (8.6, -h, -1.28), (8.6, h, -1.28), (.75, h, -1.28)], [(0, 1, 2, 3)], 3.0)
    for x in (2.75, 4.185):
        box("Rail", x - .035, -h, -1.2, x + .035, h, -1.03)
    y = -h
    while y < h:
        box("Concrete", 2.2, y, -1.27, 4.75, y + .26, -1.17, scale=2.0)
        y += .8
    box("Brick", 8.6, -h, G, 9.0, h, -.35, scale=2.0)
    box("Concrete", 8.5, -h, -.35, 9.1, h, -.2, scale=2.0)
    add("Ground", [(9, -h, G), (200, -h, G), (200, h, G), (9, h, G)], [(0, 1, 2, 3)], 8.0)
    for y in (-96, -48, 0, 48, 96):                                          # lamp posts and a signal along the parapet
        tube("Rail", (7.7, y, -1.3), (7.7, y, 4.4), .07, 8)
        box("Rail", 6.5, y - .06, 4.32, 7.75, y + .06, 4.42)
    box("Rail", 6.0, -70.3, -1.3, 6.2, -70.1, 2.6)
    box("Rail", 5.85, -70.45, 1.5, 6.35, -70.0, 2.75)
    row(15, 9, 3, (5.6, 5.6, 6.2, 11.2), (3, 3, 4), ("FacadeStock", "FacadeStock", "FacadeRed", "FacadeStucco"), True)
    row(38, 16, 9, (18, 24, 30), (5, 6, 7), ("FacadeWarehouse", "FacadeConcrete", "FacadeRed", "FacadeStone"), False)
    row(78, 24, 16, (26, 34, 40), (8, 11, 15, 19), ("FacadeConcrete", "FacadeGlass", "FacadeGlassBlue", "FacadeStone"), False)
    row(140, 30, 22, (36, 48), (14, 20, 27, 34), ("FacadeGlass", "FacadeGlassBlue", "FacadeConcrete"), False)


shell()
bays()
props()
inside = set(parts)
outside()
col = bpy.context.scene.collection
for name, bm in parts.items():
    label = name if name in inside else "Out_" + name
    me = bpy.data.meshes.new(label)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(label, me)
    col.objects.link(o)
    if name in ("In_Seat", "In_Head", "In_Trim", "In_Table", "In_Rail", "In_Steel", "In_Cup"):
        me.set_sharp_from_angle(angle=math.radians(40))
print({o.name: len(o.data.polygons) for o in bpy.data.objects})
if BLEND:
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)
out = os.path.join(ROOT, "Assets/_BigG/Environment/Train/Train.fbx")
bpy.ops.export_scene.fbx(filepath=out, use_selection=False, object_types={"MESH"}, bake_anim=False, mesh_smooth_type="FACE",
                         apply_scale_options="FBX_SCALE_NONE", axis_forward="-Z", axis_up="Y", path_mode="STRIP", embed_textures=False)
print("wrote", out, os.path.getsize(out) // 1024, "KB")
