"""
Models a modern London double-decker and writes it to Assets/_BigG/Vehicles/Bus.fbx.

    blender -b -P Tools/Blender/bus.py -- <project root>

Same layout as the cars in vehicles.py (one object per material, a wheel at each corner, the front towards -Y),
so the game drives it like any other vehicle. It is nobody's bus in particular: no operator names or badges.
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import vehicles as V  # noqa: E402

OUT = os.path.join(V.ROOT, "Assets/_BigG/Vehicles/Bus.fbx")
L, W, H = 10.9, 2.52, 4.36
AXLES = (-2.75, 2.75)
C = dict(r=0.48, W=W, L=L)

# height, how far the body is drawn in there, and what the band above it is made of: front, sides, rear
LEVELS = [
    (0.30, 0.04, ("Trim", "Trim", "Trim")),
    (0.44, 0.00, ("Paint", "Paint", "Paint")),
    (1.08, 0.00, ("Glass", "Paint", "Paint")),
    (1.18, 0.00, ("Glass", "Glass", "Paint")),
    (2.02, 0.00, ("Glass", "Paint", "Paint")),
    (2.16, 0.00, ("Trim", "Paint", "Paint")),
    (2.58, 0.00, ("Paint", "Paint", "Paint")),
    (2.74, 0.00, ("Glass", "Glass", "Glass")),
    (3.62, 0.04, ("Paint", "Paint", "Paint")),
    (4.04, 0.09, ("Paint", "Paint", "Paint")),
    (4.24, 0.20, ("Paint", "Paint", "Paint")),
    (4.33, 0.45, ("Paint", "Paint", "Paint")),
    (H, 0.95, None),
]
CORNER = 0.34

# 5 x 7 dots, for the blind on the front
FONT = {
    "1": "00100 01100 00100 00100 00100 00100 01110", "2": "01110 10001 00001 00110 01000 10000 11111",
    "V": "10001 10001 10001 10001 10001 01010 00100", "I": "01110 00100 00100 00100 00100 00100 01110",
    "C": "01110 10001 10000 10000 10000 10001 01110", "T": "11111 00100 00100 00100 00100 00100 00100",
    "O": "01110 10001 10001 10001 10001 10001 01110", "R": "11110 10001 10001 11110 10100 10010 10001",
    "A": "01110 10001 10001 11111 10001 10001 10001", " ": "00000 " * 7,
}


def outline(inset):
    """Anticlockwise from above, starting on the nearside front corner; tags say which side each stretch is on."""
    x, y = W / 2 - inset, L / 2 - inset
    r = max(0.06, CORNER - inset * 0.2)
    pts, tags = [], []
    for cx, cy, a0 in ((x - r, -y + r, -90), (x - r, y - r, 0), (-x + r, y - r, 90), (-x + r, -y + r, 180)):
        for k in range(7):
            a = math.radians(a0 + 15 * k)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    n = len(pts)
    for i in range(n):
        (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % n]
        nx, ny = y1 - y0, x0 - x1
        tags.append(0 if ny < -abs(nx) * 0.35 else 2 if ny > abs(nx) else 1)
    return pts, tags


def body(root):
    v, f, t = [], [], []
    for (z0, i0, mats), (z1, i1, _) in zip(LEVELS, LEVELS[1:]):
        lower, tags = outline(i0)
        upper, _ = outline(i1)
        n, o = len(lower), len(v)
        v += [(x, y, z0) for x, y in lower] + [(x, y, z1) for x, y in upper]
        for i in range(n):
            j = (i + 1) % n
            f.append((o + i, o + j, o + n + j, o + n + i))
            t.append(mats[tags[i]])
    top, _ = outline(LEVELS[-1][1])
    o = len(v)
    v += [(x, y, H) for x, y in top]
    f.append(tuple(range(o, o + len(top))))
    t.append("Paint")
    low, _ = outline(LEVELS[0][1])
    o = len(v)
    v += [(x, y, LEVELS[0][0]) for x, y in low]
    f.append(tuple(reversed(range(o, o + len(low)))))
    t.append("Trim")
    V.add_mesh("Bus_Body", v, f, t, root, smooth=True, subdiv=0)


def details(root):
    s = []
    e = 0.012
    side = lambda sx, y0, z0, y1, z1, mat, d=e: s.append((mat, (min(sx * W / 2, sx * (W / 2 + d)), y0, z0), (max(sx * W / 2, sx * (W / 2 + d)), y1, z1)))
    # floors, stairs and seats, seen through the glass
    s.append(("Trim", (-1.18, -5.1, 0.36), (1.18, 5.2, 0.42)))
    s.append(("Trim", (-1.2, -5.2, 2.2), (1.2, 5.25, 2.3)))
    s.append(("Trim", (-1.2, 4.3, 0.42), (1.2, 5.2, 2.2)))
    for deck, rows, first in ((0.42, 7, -2.4), (2.3, 11, -4.2)):
        for i in range(rows):
            y = first + i * 0.82
            for x0, x1 in ((-1.12, -0.28), (0.28, 1.12)):
                s.append(("Trim", (x0, y, deck), (x1, y + 0.42, deck + 0.45)))
                s.append(("Trim", (x0, y + 0.36, deck + 0.45), (x1, y + 0.46, deck + 1.0)))
    # window pillars, both decks and both sides
    for sx in (-1, 1):
        for k in range(8):
            y = -4.2 + k * 1.28
            side(sx, y - 0.04, 2.72, y + 0.04, 3.64, "Trim", 0.006)
            if not (sx > 0 and (y < -3.5 or -0.2 < y < 1.3)):
                side(sx, y - 0.04, 1.16, y + 0.04, 2.04, "Trim", 0.006)
    # doors on the kerb side: the front one and the middle one
    for y0, y1 in ((-4.95, -3.75), (-0.75, 0.75)):
        side(1, y0 - 0.06, 0.40, y1 + 0.06, 2.30, "Trim", 0.008)
        for a, b in ((y0, (y0 + y1) / 2 - 0.03), ((y0 + y1) / 2 + 0.03, y1)):
            side(1, a, 0.52, b, 2.22, "Chrome", 0.010)
            side(1, a + 0.03, 0.56, b - 0.03, 2.18, "Trim", 0.013)
    # front: windscreen divider, wipers, lamps, number plate, mirrors
    yf = -L / 2
    s += [
        ("Trim", (-1.0, yf - 0.012, 0.44), (1.0, yf + 0.05, 0.62)),
        ("Trim", (-0.02, yf - 0.006, 1.08), (0.02, yf + 0.03, 2.16)),
        ("Trim", (-0.02, yf - 0.006, 2.74), (0.02, yf + 0.06, 3.60)),
        ("Trim", (0.10, yf - 0.03, 1.10), (0.75, yf - 0.01, 1.13)), ("Trim", (-0.75, yf - 0.03, 1.10), (-0.10, yf - 0.01, 1.13)),
        ("Plate", (-0.26, yf - 0.025, 0.48), (0.26, yf + 0.02, 0.59)),
        ("Trim", (0.98, yf - 0.32, 1.72), (1.02, yf + 0.1, 1.76)), ("Trim", (0.92, yf - 0.38, 1.35), (1.14, yf - 0.30, 1.76)),
        ("Trim", (-1.02, yf - 0.32, 1.72), (-0.98, yf + 0.1, 1.76)), ("Trim", (-1.14, yf - 0.38, 1.35), (-0.92, yf - 0.30, 1.76)),
    ]
    for sx in (-1, 1):
        a, b = sorted((sx * 0.62, sx * 0.94))
        s.append(("Chrome", (a - 0.02, yf - 0.008, 0.72), (b + 0.02, yf + 0.05, 0.94)))
        s.append(("Head", (a, yf - 0.018, 0.74), (b, yf + 0.05, 0.92)))
    # rear: engine cover, lamps and plate
    yr = L / 2
    s += [("Trim", (-0.85, yr - 0.05, 0.62), (0.85, yr + 0.010, 1.55)), ("Plate", (-0.26, yr - 0.05, 1.72), (0.26, yr + 0.02, 1.83))]
    for k in range(6):
        s.append(("Paint", (-0.8, yr - 0.05, 0.70 + k * 0.135), (0.8, yr + 0.018, 0.75 + k * 0.135)))
    for sx in (-1, 1):
        a, b = sorted((sx * 0.94, sx * 1.04))
        s.append(("Tail", (a, yr - 0.1, 0.95), (b, yr + 0.012, 1.45)))
        s.append(("Tail", (a, yr - 0.1, 2.30), (b, yr + 0.012, 2.45)))
    v, f, t = V.box_parts(s)

    # wheel arches: dark half-discs behind the wheels
    for sx in (-1, 1):
        for y in AXLES:
            o, n, r = len(v), 16, 0.60
            ring = [(sx * (W / 2 + 0.006), y + r * math.cos(math.pi * k / n), 0.46 + r * math.sin(math.pi * k / n)) for k in range(n + 1)]
            ring += [(sx * (W / 2 + 0.006), y - r, 0.30), (sx * (W / 2 + 0.006), y + r, 0.30)]
            v += ring
            idx = list(range(o, o + len(ring)))
            f.append(tuple(idx if sx > 0 else idx[::-1]))
            t.append("Trim")

    # the route blind, in amber dots: 11 goes along Victoria Street
    def write(text, x, z, d):
        for ch in text:
            for r, row in enumerate(FONT[ch].split()):
                for c, bit in enumerate(row):
                    if bit == "1":
                        x0, z0, o = x + c * d, z - r * d, len(v)
                        yy, k = yf - 0.006, d * 0.78
                        v.extend([(x0, yy, z0 - k), (x0 + k, yy, z0 - k), (x0 + k, yy, z0), (x0, yy, z0)])
                        f.append((o, o + 1, o + 2, o + 3))
                        t.append("TaxiSign")
            x += 6 * d
    write("11", -0.86, 2.53, 0.044)
    write("VICTORIA", -0.26, 2.48, 0.0215)
    V.add_mesh("Bus_Details", v, f, t, root, smooth=False, subdiv=0)


def main():
    root = bpy.data.objects.new("Bus", None)
    V.scene.collection.objects.link(root)
    body(root)
    details(root)
    track = W / 2 - 0.075
    for tag, x, y in (("FL", track, AXLES[0]), ("FR", -track, AXLES[0]), ("RL", track, AXLES[1]), ("RR", -track, AXLES[1])):
        V.wheel(f"Bus_Wheel{tag}", C, root, x, y)
    V.split_by_material(root)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    bpy.ops.export_scene.fbx(filepath=OUT, use_selection=False, object_types={"MESH", "EMPTY"}, mesh_smooth_type="FACE",
                             axis_forward="-Z", axis_up="Y", apply_scale_options="FBX_SCALE_NONE", path_mode="STRIP", bake_anim=False)
    print("wrote", OUT, sorted(o.name for o in root.children), sum(len(o.data.polygons) for o in root.children))
    if "--picture" in sys.argv:
        picture(sys.argv[sys.argv.index("--picture") + 1])


def picture(path):
    from mathutils import Vector
    V.bpy.data.materials["Paint"].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.55, .012, .012, 1)
    g = bpy.data.materials["Glass"].node_tree.nodes["Principled BSDF"]
    g.inputs["Alpha"].default_value = 0.45
    s = bpy.data.materials["TaxiSign"].node_tree.nodes["Principled BSDF"]
    s.inputs["Emission Strength"].default_value = 2
    sc = V.scene
    w = bpy.data.worlds.new("w")
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (.6, .7, .8, 1)
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 3
    sun.rotation_euler = (0.8, 0.3, 0.6)
    sc.collection.objects.link(sun)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    cam.location = (7.5, -12, 2.6)
    cam.rotation_euler = (Vector((0, -0.6, 2.0)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = 38
    sc.camera = cam
    bpy.ops.mesh.primitive_plane_add(size=80)
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 24
    sc.render.resolution_x, sc.render.resolution_y = 1100, 760
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
