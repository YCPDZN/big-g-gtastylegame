"""
Josiah's office at 70 Whitehall, for the second scene.

    blender -b -P Tools/Blender/office_set.py -- <project root> [--blend out.blend]

Writes Environment/Office/Office.fbx. Objects are named In_<material> (the room) and Out_<material> (Whitehall across the road).
x runs along the window wall, y towards the windows, z up. Josiah stands at (-.60, .90), Peter at (.75, .60).
The mesh helpers come from train_set.py.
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
rnd = random.Random(70)
bpy.ops.wm.read_factory_settings(use_empty=True)
parts = {}
_src = open(os.path.join(ROOT, "Tools/Blender/train_set.py")).read()
exec(_src[_src.index("def bucket(mat):"):_src.index("# ----------------------------------------------------------------------------- carriage")])
exec(_src[_src.index("def wall(mat"):_src.index("def building(")])

X0, X1, Y0, Y1, H = -3.3, 3.0, -2.8, 1.95, 3.45
WINDOWS, WW, SILL, HEAD = (-1.15, 1.15), 1.24, .62, 2.86      # middles, width, bottom, top
DOOR = (.22, 1.14, 2.16)                                      # from, to, height, in the wall at X1


# ----------------------------------------------------------------------------- the room
def slab(mat, side, a0, a1, z0, z1, out=0.0, thick=.02, bevel=0.0, scale=1.0):
    """A board on one of the walls, `out` metres clear of it."""
    if side == "N": box(mat, a0, Y1 - out - thick, z0, a1, Y1 - out, z1, bevel, scale)
    if side == "S": box(mat, a0, Y0 + out, z0, a1, Y0 + out + thick, z1, bevel, scale)
    if side == "E": box(mat, X1 - out - thick, a0, z0, X1 - out, a1, z1, bevel, scale)
    if side == "W": box(mat, X0 + out, a0, z0, X0 + out + thick, a1, z1, bevel, scale)


def panel(side, a0, a1, z0, z1, w=.045):
    """A raised moulding round a panel."""
    for q in ((a0, a1, z0, z0 + w), (a0, a1, z1 - w, z1), (a0, a0 + w, z0 + w, z1 - w), (a1 - w, a1, z0 + w, z1 - w)):
        slab("In_Wall", side, *q, 0, .018, .006)


def shell():
    add("In_Floor", [(X0, Y0, 0), (X1, Y0, 0), (X1, Y1, 0), (X0, Y1, 0)], [(0, 1, 2, 3)], 1.0)
    add("In_Ceiling", [(X0, Y0, H), (X0, Y1, H), (X1, Y1, H), (X1, Y0, H)], [(0, 1, 2, 3)], 1.0)
    t = .32                                                   # window wall, in pieces round the windows
    edges = [X0] + [v for c in WINDOWS for v in (c - WW / 2, c + WW / 2)] + [X1]
    for a, b in zip(edges[::2], edges[1::2]):
        box("In_Wall", a, Y1, 0, b, Y1 + t, H)
    for c in WINDOWS:
        box("In_Wall", c - WW / 2, Y1, 0, c + WW / 2, Y1 + t, SILL)
        box("In_Wall", c - WW / 2, Y1, HEAD, c + WW / 2, Y1 + t, H)
    box("In_Wall", X0 - .1, Y0, 0, X0, Y1, H)
    box("In_Wall", X0, Y0 - .1, 0, X1, Y0, H)
    box("In_Wall", X1, Y0, 0, X1 + .1, DOOR[0], H)
    box("In_Wall", X1, DOOR[1], 0, X1 + .1, Y1, H)
    box("In_Wall", X1, DOOR[0], DOOR[2], X1 + .1, DOOR[1], H)
    # skirting, dado rail, cornice
    runs = {"N": [(X0, X1)], "S": [(X0, X1)], "W": [(Y0, Y1)], "E": [(Y0, DOOR[0] - .13), (DOOR[1] + .13, Y1)]}
    for side, spans in runs.items():
        for a, b in spans:
            slab("In_Trim", side, a, b, 0, .20, 0, .028, .008)
        for a, b in ([(X0, WINDOWS[0] - .78), (WINDOWS[0] + .78, WINDOWS[1] - .78), (WINDOWS[1] + .78, X1)] if side == "N" else spans):
            slab("In_Trim", side, a, b, .93, 1.0, 0, .035, .012)
        a, b = {"N": (X0, X1), "S": (X0, X1), "W": (Y0, Y1), "E": (Y0, Y1)}[side]
        for z, o, h in ((H - .06, .20, .06), (H - .12, .13, .06), (H - .20, .07, .08), (H - .30, .03, .05)):
            slab("In_Ceiling", side, a, b, z, z + h, 0, o, .008)
    for side, spans in {"E": [(-2.7, -1.75), (-1.65, -.75), (-.65, .02), (1.34, 1.88)], "S": [(-3.2, -1.7), (-1.6, .1), (.2, 1.6), (1.7, 2.9)], "N": [(-3.2, -2.02), (-.36, .36), (2.02, 2.92)],
                        "W": [(-2.7, -1.75), (1.5, 1.88)]}.items():
        for a, b in spans:
            panel(side, a + .06, b - .06, 1.12, 3.02)
            panel(side, a + .06, b - .06, .29, .85)


def windows():
    for c in WINDOWS:
        a, b, y = c - WW / 2, c + WW / 2, Y1 + .20
        for q in ((a - .12, a, 0, HEAD + .12), (b, b + .12, 0, HEAD + .12), (a, b, HEAD, HEAD + .12)):
            slab("In_Trim", "N", *q, 0, .035, .010)
        box("In_Trim", a - .06, Y1 - .10, SILL - .05, b + .06, Y1 + .24, SILL, .012)
        mid = (SILL + HEAD) / 2
        for z0, z1, dy in ((SILL, mid + .02, 0), (mid - .02, HEAD, .045)):
            for q in ((a, a + .055, z0, z1), (b - .055, b, z0, z1), (a, b, z0, z0 + .06), (a, b, z1 - .05, z1)):
                box("In_Trim", q[0], y + dy, q[2], q[1], y + dy + .042, q[3], .004)
            for k in (1, 2):
                x = a + (b - a) * k / 3
                box("In_Trim", x - .011, y + dy + .008, z0, x + .011, y + dy + .034, z1)
            z = (z0 + z1) / 2
            box("In_Trim", a, y + dy + .008, z - .011, b, y + dy + .034, z + .011)
            add("In_Glass", [(a, y + dy + .02, z0), (b, y + dy + .02, z0), (b, y + dy + .02, z1), (a, y + dy + .02, z1)], [(0, 1, 2, 3)])
        for s in (-1, 1):                                     # curtains, drawn back
            v, f, n, x0 = [], [], 44, c + s * (WW / 2 + .02)
            for k in range(n + 1):
                u = k / n
                for z, sq in ((.04, 1.0), (1.05, .62), (1.12, .60), (HEAD + .16, 1.05)):
                    v.append((x0 + s * (.03 + u * .34 * sq), Y1 - .10 + .034 * math.sin(u * 38) * (1 if sq > .7 else .7), z))
            for k in range(n):
                for r in range(3):
                    f.append((k * 4 + r, (k + 1) * 4 + r, (k + 1) * 4 + r + 1, k * 4 + r + 1))
            add("In_Curtain", v, f, .5, None, True)
        tube("In_Brass", (a - .45, Y1 - .10, HEAD + .19), (b + .45, Y1 - .10, HEAD + .19), .016, 10)


def door():
    a, b, h = DOOR
    for q in ((a - .13, a, 0, h + .13), (b, b + .13, 0, h + .13), (a, b, h, h + .13)):
        slab("In_Trim", "E", *q, 0, .04, .012)
    box("In_Wood", X1 + .02, a, 0, X1 + .065, b, h, 0, .9)
    m = (a + b) / 2
    for y0, y1 in ((a + .10, m - .04), (m + .04, b - .10)):
        for z0, z1 in ((.22, .84), (1.0, 1.98)):
            for q in ((y0, y1, z0, z0 + .03), (y0, y1, z1 - .03, z1), (y0, y0 + .03, z0, z1), (y1 - .03, y1, z0, z1)):
                box("In_Wood", X1 + .008, q[0], q[2], X1 + .03, q[1], q[3], .005, .9)
    y = a + .07
    box("In_Brass", X1 + .012, y - .022, .93, X1 + .022, y + .022, 1.12, .004)
    tube("In_Brass", (X1 + .015, y, 1.03), (X1 - .035, y, 1.03), .010, 10)
    ball((X1 - .052, y, 1.03), .027, "In_Brass")


def ball(c, r, mat, sz=1.0, n=14):
    v, f = [], []
    for i in range(n // 2 + 1):
        for j in range(n):
            t, p = math.pi * i / (n // 2), 2 * math.pi * j / n
            v.append((c[0] + r * math.sin(t) * math.cos(p), c[1] + r * math.sin(t) * math.sin(p), c[2] + r * sz * math.cos(t)))
    for i in range(n // 2):
        for j in range(n):
            f.append((i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j))
    add(mat, v, f, .2, None, True)


def turned(mat, c, profile, n=24):
    """A lathe: (radius, height) pairs."""
    v = [(c[0] + r * math.cos(6.2832 * j / n), c[1] + r * math.sin(6.2832 * j / n), c[2] + z) for r, z in profile for j in range(n)]
    f = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(len(profile) - 1) for j in range(n)]
    add(mat, v, f, .3, None, True)


def lamp(x, y, z, s=1.0):
    turned("In_Brass", (x, y, z), [(.001, 0), (.075 * s, 0), (.075 * s, .015), (.022 * s, .035), (.016 * s, .12 * s), (.034 * s, .17 * s), (.016 * s, .23 * s), (.010 * s, .33 * s), (.001, .33 * s)])
    turned("In_Shade", (x, y, z), [(.150 * s, .27 * s), (.095 * s, .50 * s)])


def books():
    d, y0, y1, top = .30, -1.66, 1.42, 2.46
    x = X0 + d
    box("In_Wood", X0, y0, 0, X0 + .02, y1, top, 0, .9)
    bays = [y0 + (y1 - y0) * k / 3 for k in range(4)]
    for y in bays:
        box("In_Wood", X0, y - .022, 0, x, y + .022, top, .004, .9)
    box("In_Wood", X0, y0 - .05, top, x + .05, y1 + .05, top + .07, .012, .9)
    shelves = [.10, .46, .80, 1.14, 1.47, 1.80, 2.12]
    for z in shelves:
        box("In_Wood", X0, y0, z - .022, x, y1, z, .003, .9)
    for a, b in zip(bays, bays[1:]):
        for z, nxt in zip(shelves, shelves[1:] + [top]):
            y = a + .03
            stop = b - .03 - (rnd.uniform(.05, .35) if rnd.random() < .5 else 0)
            while y < stop:
                run, mat = rnd.choice((1, 1, 2, 4, 6)), rnd.choice(("In_BookRed", "In_BookBlue", "In_BookGreen", "In_BookTan", "In_BookBlack", "In_BookTan", "In_BookRed"))
                w, h, dp = rnd.uniform(.022, .052), rnd.uniform(.20, .27), rnd.uniform(.17, .23)
                for _ in range(run):
                    if y + w > stop:
                        y = stop
                        break
                    box(mat, X0 + .03, y, z, X0 + .03 + dp, y + w - .0015, z + min(h, nxt - z - .05), .003)
                    if h > .24:
                        for k in (.18, .8):
                            box("In_Brass", X0 + .03 + dp - .002, y + .003, z + h * k, X0 + .031 + dp, y + w - .0045, z + h * k + .006)
                    y += w


def desk():
    x0, x1, y0, y1, h = -2.36, -1.52, -.52, 1.12, .765
    box("In_Wood", x0, y0, h - .045, x1, y1, h, .010, .9)
    box("In_Leather", x0 + .09, y0 + .09, h, x1 - .09, y1 - .09, h + .0025)
    for a, b in ((y0 + .05, y0 + .47), (y1 - .47, y1 - .05)):
        box("In_Wood", x0 + .05, a, .06, x1 - .05, b, h - .045, .006, .9)
        box("In_Wood", x0 + .03, a - .02, 0, x1 - .03, b + .02, .08, .008, .9)
        for k in range(3):
            z = .13 + k * .195
            box("In_Wood", x0 + .036, a + .03, z, x0 + .05, b - .03, z + .17, .005, .9)
            tube("In_Brass", (x0 + .02, (a + b) / 2 - .05, z + .09), (x0 + .02, (a + b) / 2 + .05, z + .09), .006, 8)
        for q in ((x0 + .12, x1 - .12, .14, .165), (x0 + .12, x1 - .12, .62, .645)):
            for y in (a - .006, b + .006):
                box("In_Wood", q[0], y - .006, q[2], q[1], y + .006, q[3], .003, .9)
    box("In_Wood", x1 - .08, y0 + .47, .20, x1 - .06, y1 - .47, h - .045, 0, .9)
    t = h + .003
    lamp(x0 + .22, y1 - .22, t, 1.05)
    # the red box, open papers, a phone, pens and a cup
    box("In_RedBox", -1.98, -.42, t, -1.63, .02, t + .13, .012)
    box("In_Brass", -1.634, -.235, t + .06, -1.624, -.165, t + .10, .004)
    tube("In_Dark", (-1.62, -.27, t + .115), (-1.62, -.13, t + .115), .007, 8)
    for k, (x, y, a) in enumerate(((-1.95, .34, 5), (-1.94, .345, 2), (-1.72, .50, -11), (-1.71, .505, -8))):
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        p = [(x + u * c - v * s, y + u * s + v * c) for u, v in ((-.105, -.148), (.105, -.148), (.105, .148), (-.105, .148))]
        z = t + .001 * (k + 1)
        add("In_Paper", [(*q, z) for q in p] + [(*q, z + .0012) for q in p], [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
    tube("In_Dark", (-1.80, .30, t + .012), (-1.74, .42, t + .012), .0045, 8)
    box("In_Dark", -1.72, .74, t, -1.60, .92, t + .035, .010)
    box("In_Dark", -1.735, .725, t + .038, -1.70, .935, t + .065, .012)
    turned("In_Cup", (-1.66, .30, t), [(.001, .002), (.026, .002), (.036, .03), (.040, .085), (.037, .085), (.033, .03), (.001, .012)])
    # his chair, pushed back
    cx, cy = -2.66, .30
    box("In_Leather", cx - .24, cy - .27, .42, cx + .24, cy + .27, .52, .035)
    box("In_Leather", cx - .30, cy - .26, .56, cx - .21, cy + .26, 1.16, .035)
    for y in (cy - .29, cy + .29):
        box("In_Wood", cx - .22, y - .02, .66, cx + .16, y + .02, .70, .008, .9)
        box("In_Wood", cx + .10, y - .015, .46, cx + .14, y + .015, .66, .004, .9)
    tube("In_Dark", (cx, cy, .10), (cx, cy, .42), .03, 10)
    for k in range(5):
        a = 6.2832 * k / 5
        tube("In_Dark", (cx, cy, .10), (cx + .28 * math.cos(a), cy + .28 * math.sin(a), .06), .018, 8)


def rest():
    add("In_Rug", [(-1.35, -1.35, .012), (1.75, -1.35, .012), (1.75, 1.45, .012), (-1.35, 1.45, .012)], [(0, 1, 2, 3)], 1, [[(0, 0), (1, 0), (1, 1), (0, 1)]])
    box("In_RugEdge", -1.35, -1.35, .001, 1.75, 1.45, .0115)
    # a sideboard by the door, with a lamp and the cards people have sent
    y0, y1, h = -1.72, -.32, .86
    box("In_Wood", X1 - .46, y0, h - .035, X1 - .03, y1, h, .010, .9)
    box("In_Wood", X1 - .43, y0 + .04, .12, X1 - .03, y1 - .04, h - .035, .004, .9)
    for y in (y0 + .07, y1 - .07):
        for x in (X1 - .40, X1 - .07):
            box("In_Wood", x - .025, y - .025, 0, x + .025, y + .025, .13, .006, .9)
    for k in range(3):
        a = y0 + .07 + k * .425
        box("In_Wood", X1 - .445, a, .17, X1 - .43, a + .40, h - .07, .006, .9)
        ball((X1 - .455, a + .20, .62), .012, "In_Brass")
    lamp(X1 - .25, y0 + .22, h, 1.0)
    for k, (y, m, a) in enumerate(((-1.18, "In_CardRed", 12), (-1.02, "In_CardGreen", -9), (-.86, "In_Paper", 6), (-.66, "In_CardRed", -14), (-.50, "In_CardBlue", 8))):
        w, hh = .055 + .012 * (k % 2), .15 + .02 * (k % 3)
        s = math.tan(math.radians(a)) * w
        x = X1 - .26 + .03 * (k % 2)
        for sgn in (-1, 1):
            add(m, [(x + sgn * .035 + s, y - w, h), (x + sgn * .035 - s, y + w, h), (x - s, y + w, h + hh), (x + s, y - w, h + hh)], [(3, 2, 1, 0) if sgn < 0 else (0, 1, 2, 3)], 1,
                [[(0, 0), (1, 0), (1, 1), (0, 1)]])
    # the painting over it
    y0, y1, z0, z1 = -1.56, -.50, 1.42, 2.14
    add("In_Painting", [(X1 - .035, y1, z0), (X1 - .035, y0, z0), (X1 - .035, y0, z1), (X1 - .035, y1, z1)], [(0, 1, 2, 3)], 1, [[(0, 0), (1, 0), (1, 1), (0, 1)]])
    for q in ((y0 - .07, y1 + .07, z0 - .07, z0), (y0 - .07, y1 + .07, z1, z1 + .07), (y0 - .07, y0, z0, z1), (y1, y1 + .07, z0, z1)):
        slab("In_Gilt", "E", *q, .012, .05, .016)
    # a leather armchair in the corner by the window
    cx, cy = 2.38, 1.36
    box("In_Leather", cx - .36, cy - .36, .16, cx + .30, cy + .36, .44, .05)
    box("In_Leather", cx + .16, cy - .36, .30, cx + .38, cy + .36, .98, .07)
    for y in (cy - .36, cy + .36):
        box("In_Leather", cx - .36, y - .08, .16, cx + .30, y + .08, .62, .06)
    # radiators under the windows
    for c in WINDOWS:
        for k in range(16):
            x = c - .48 + k * .064
            box("In_Trim", x - .024, Y1 - .13, .10, x + .024, Y1 - .04, .54, .018)


def outside():
    g = -5.6
    for x0, x1, style, y, top in ((-46, -9, "FacadePortland", 19.0, 5), (-9, 13, "FacadeStone", 18.4, 6), (13, 48, "FacadePortland", 19.0, 5)):
        bay, fh = 3.0, 3.6
        wall(style, (x0, y), (x1, y), g, g + top * fh, 0, bay * 8, 0, fh * 8)
        box("Concrete", x0, y - .5, g + top * fh, x1, y + 1, g + top * fh + .7, scale=2.0)
    add("Ground", [(-60, 2.6, g), (60, 2.6, g), (60, 40, g), (-60, 40, g)], [(0, 1, 2, 3)], 8.0)


shell()
windows()
door()
books()
desk()
rest()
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
    if label not in ("In_Curtain", "In_Shade") and not label.startswith("Out_"):
        me.set_sharp_from_angle(angle=math.radians(40))
print({o.name: len(o.data.polygons) for o in bpy.data.objects})
if BLEND:
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)
os.makedirs(os.path.join(ROOT, "Assets/_BigG/Environment/Office"), exist_ok=True)
out = os.path.join(ROOT, "Assets/_BigG/Environment/Office/Office.fbx")
bpy.ops.export_scene.fbx(filepath=out, use_selection=False, object_types={"MESH"}, bake_anim=False, mesh_smooth_type="FACE",
                         apply_scale_options="FBX_SCALE_NONE", axis_forward="-Z", axis_up="Y", path_mode="STRIP", embed_textures=False)
print("wrote", out, os.path.getsize(out) // 1024, "KB")
