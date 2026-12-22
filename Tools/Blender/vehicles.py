"""
Models Lundown's cars and writes them to Assets/_BigG/Vehicles/Vehicles.fbx.

    blender -b -P Tools/Blender/vehicles.py -- <project root>

Each car is lofted from a side profile and a cross-section, smoothed, and split by material:
  <Car>               empty at ground level, between the axles; the front faces -Y (Unity +Z)
    <Car>_Paint       body, tinted per car in game
    <Car>_Glass, <Car>_Trim, <Car>_Chrome, <Car>_Head (headlights), <Car>_Tail (rear lights), <Car>_Plate
    <Car>_WheelFL/FR/RL/RR   tyre, origin at the hub (so it can spin), with a _Rim child
Sizes are real-world metres.
"""
import math
import os
import sys

import bpy
import bmesh  # noqa: F401
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ROOT = argv[0] if argv else os.getcwd()
OUT = os.path.join(ROOT, "Assets/_BigG/Vehicles/Vehicles.fbx")

CARS = {
    # length, width, height, belt, bonnet top, boot top, windscreen from..to, roof to, rear screen to,
    # wheel radius, wheelbase, roof width (fraction), clearance
    "Hatch": dict(L=4.05, W=1.76, H=1.46, belt=0.92, nose=0.72, tail=1.0, ws=(0.24, 0.42), roof=0.82, back=0.97,
                  r=0.31, wb=2.55, rw=0.8, clr=0.15),
    "Saloon": dict(L=4.75, W=1.82, H=1.44, belt=0.9, nose=0.74, tail=0.95, ws=(0.27, 0.43), roof=0.68, back=0.82,
                   r=0.33, wb=2.85, rw=0.8, clr=0.15),
    "Cab": dict(L=4.6, W=1.9, H=1.83, belt=1.0, nose=0.86, tail=1.02, ws=(0.24, 0.36), roof=0.86, back=0.95,
                r=0.33, wb=2.9, rw=0.86, clr=0.18),
    "Van": dict(L=5.25, W=2.0, H=2.25, belt=1.08, nose=0.95, tail=2.15, ws=(0.12, 0.25), roof=0.99, back=1.0,
                r=0.35, wb=3.3, rw=0.92, clr=0.2),
    "Sports": dict(L=4.45, W=1.92, H=1.2, belt=0.78, nose=0.6, tail=0.86, ws=(0.3, 0.5), roof=0.66, back=0.86,
                   r=0.34, wb=2.65, rw=0.74, clr=0.12),
}

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
MATS = ["Paint", "Glass", "Trim", "Chrome", "Head", "Tail", "Plate", "Rubber", "Rim", "TaxiSign"]


def smoothstep(a, b, t):
    t = max(0.0, min(1.0, (t - a) / (b - a)))
    return t * t * (3 - 2 * t)


def profile(c, t):
    """Top of the body at fraction t from the front bumper (0) to the rear (1)."""
    ws0, ws1 = c["ws"]
    if t < ws0:                                   # bonnet, rising gently from the nose
        k = smoothstep(0, ws0, t)
        z = c["nose"] + (c["belt"] + 0.04 - c["nose"]) * (0.35 * k + 0.65 * math.sin(k * math.pi / 2))
        if t < 0.04:
            z -= (0.04 - t) * 2.2
        return z, "bonnet"
    if t < ws1:                                   # windscreen
        k = (t - ws0) / (ws1 - ws0)
        return c["belt"] + 0.04 + (c["H"] - c["belt"] - 0.04) * math.sin(k * math.pi / 2) ** 0.9, "screen"
    if t < c["roof"]:
        return c["H"] - 0.02 * math.sin((t - ws1) / (c["roof"] - ws1) * math.pi), "roof"
    if t < c["back"]:                             # rear screen
        k = (t - c["roof"]) / (c["back"] - c["roof"])
        return c["H"] + (c["tail"] - c["H"]) * k ** 1.3, "rear"
    k = (t - c["back"]) / max(1e-3, 1 - c["back"])
    return c["tail"] - 0.08 * k * k, "boot"


def half_width(c, t):
    end = min(t, 1 - t)
    taper = 1 - 0.09 * (1 - smoothstep(0, 0.12, end)) - 0.03 * (1 - smoothstep(0, 0.3, end))
    return c["W"] / 2 * taper


def bottom(c, t):
    end = min(t, 1 - t)
    return c["clr"] + 0.2 * (1 - smoothstep(0, 0.08, end))


def ring(c, t):
    """Right half of the cross-section, from the bottom centre round to the top centre, with segment tags."""
    top, zone = profile(c, t)
    w = half_width(c, t)
    zb = bottom(c, t)
    belt = min(c["belt"], top - 0.02)
    glass = zone in ("screen", "roof", "rear")
    wr = w * (c["rw"] if glass else 0.96)
    if zone in ("screen", "rear"):
        k = (top - belt) / max(0.01, c["H"] - belt)
        wr = w * (0.96 + (c["rw"] - 0.96) * k)
    pts = [
        ((0.0, zb), "under"), ((w * 0.86, zb), "under"), ((w * 0.98, zb + 0.1), "sill"),
        ((w, zb + 0.32), "side"), ((w * 1.0, belt - 0.12), "side"), ((w * 0.985, belt), "shoulder"),
        ((wr + (w * 0.985 - wr) * 0.15, belt + (top - belt) * 0.85), "upper"),
        ((wr * 0.82, top), "roofedge"), ((0.0, top), "roof"),
    ]
    return pts, zone


def build_body(name, c):
    N = 44
    verts, faces, tags = [], [], []
    rings = []
    for i in range(N + 1):
        t = i / N
        y = -c["L"] / 2 + c["L"] * t     # front at -Y
        half, zone = ring(c, t)
        full = [(x, z, tag) for (x, z), tag in half] + [(-x, z, tag) for (x, z), tag in reversed(half[:-1])]
        idx = []
        for x, z, tag in full:
            verts.append((x, y, z))
            idx.append(len(verts) - 1)
        rings.append((idx, [tg for _, _, tg in full], zone, t))
    M = len(rings[0][0])
    wheel_t = [(c["L"] / 2 - c["wb"] / 2) / c["L"], (c["L"] / 2 + c["wb"] / 2) / c["L"]]
    for i in range(N):
        ia, ta, zone, t = rings[i]
        ib = rings[i + 1][0]
        tm = (t + rings[i + 1][3]) / 2
        zone = profile(c, tm)[1]
        for j in range(M - 1):
            faces.append((ia[j], ib[j], ib[j + 1], ia[j + 1]))
            tag = ta[j] if ta[j] == ta[j + 1] else ta[j + 1] if ta[j] in ("under",) else ta[j]
            seg = (ta[j], ta[j + 1])
            mat = "Paint"
            if "under" in seg and seg != ("under", "sill") and seg != ("sill", "under"):
                mat = "Trim"
            if zone in ("screen", "roof", "rear") and ("upper" in seg and "shoulder" in seg or "upper" in seg and "roofedge" in seg):
                mat = "Glass"
                if zone == "roof" and abs(tm - (c["ws"][1] + c["roof"]) / 2) < 0.025:
                    mat = "Trim"   # B pillar
                if zone == "roof" and "roofedge" in seg:
                    mat = "Paint"
            if zone in ("screen", "rear") and ("roofedge" in seg and "roof" in seg):
                mat = "Glass"
            if zone in ("screen", "rear") and "upper" in seg and "roofedge" in seg:
                mat = "Glass"
            if (tm < 0.035 or tm > 0.965) and "side" in seg and "sill" in seg:
                mat = "Trim"     # bumpers
            for wt in wheel_t:
                if abs(tm - wt) * c["L"] < c["r"] * 1.15 and seg in (("sill", "side"), ("side", "sill"), ("side", "side")):
                    zlow = bottom(c, tm)
                    mat = "Trim"   # wheel arch shadow
            tags.append(mat)
    # end caps
    for (idx, _, _, t), flip in ((rings[0], True), (rings[-1], False)):
        loop = idx[:]
        if flip:
            loop = loop[::-1]
        faces.append(tuple(loop))
        tags.append("Trim")
    return verts, faces, tags


def add_mesh(name, verts, faces, tags, parent, smooth=True, subdiv=1):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    for m in MATS:
        me.materials.append(material(m))
    for poly, tag in zip(me.polygons, tags):
        poly.material_index = MATS.index(tag)
        poly.use_smooth = smooth
    if subdiv:
        mod = ob.modifiers.new("s", "SUBSURF")
        mod.levels = subdiv
        mod.render_levels = subdiv
        bpy.context.view_layer.objects.active = ob
        ob.select_set(True)
        bpy.ops.object.modifier_apply(modifier="s")
    ob.parent = parent
    return ob


def box_parts(specs):
    """specs: (material, (x0,y0,z0), (x1,y1,z1)). Returns verts, faces, tags."""
    v, f, t = [], [], []
    for mat, a, b in specs:
        i = len(v)
        x0, y0, z0 = a
        x1, y1, z1 = b
        v += [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        for q in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            f.append(tuple(i + k for k in q))
            t.append(mat)
    return v, f, t


def details(name, c, parent):
    L, W = c["L"], c["W"]
    yf, yr = -L / 2, L / 2
    zl = c["nose"] - 0.12
    zt = min(c["tail"], c["belt"]) - 0.12
    w = half_width(c, 0.02)
    specs = [
        ("Head", (w * 0.45, yf + 0.03, zl - 0.07), (w * 0.86, yf + 0.12, zl + 0.05)),
        ("Head", (-w * 0.86, yf + 0.03, zl - 0.07), (-w * 0.45, yf + 0.12, zl + 0.05)),
        ("Trim", (-w * 0.4, yf + 0.0, zl - 0.2), (w * 0.4, yf + 0.1, zl + 0.02)),             # grille
        ("Chrome", (-w * 0.4, yf - 0.005, zl + 0.0), (w * 0.4, yf + 0.1, zl + 0.03)),
        ("Plate", (-0.26, yf - 0.02, c["clr"] + 0.25), (0.26, yf + 0.05, c["clr"] + 0.37)),
        ("Tail", (w * 0.55, yr - 0.1, zt - 0.08), (w * 0.9, yr - 0.02, zt + 0.06)),
        ("Tail", (-w * 0.9, yr - 0.1, zt - 0.08), (-w * 0.55, yr - 0.02, zt + 0.06)),
        ("Plate", (-0.26, yr - 0.05, c["clr"] + 0.3), (0.26, yr + 0.02, c["clr"] + 0.42)),
    ]
    # wing mirrors
    ym = -L / 2 + L * c["ws"][0] + 0.15
    for s in (1, -1):
        x0 = half_width(c, c["ws"][0]) * 0.98
        specs.append(("Paint", (min(s * x0, s * (x0 + 0.18)), ym, c["belt"] + 0.05), (max(s * x0, s * (x0 + 0.18)), ym + 0.1, c["belt"] + 0.17)))
    if name == "Cab":
        y = -L / 2 + L * (c["ws"][1] + 0.05)
        specs.append(("TaxiSign", (-0.25, y, c["H"] - 0.01), (0.25, y + 0.14, c["H"] + 0.13)))
    v, f, t = box_parts(specs)
    return add_mesh(f"{name}_Details", v, f, t, parent, smooth=False, subdiv=0)


def wheel(name, c, parent, x, y):
    r, wdt = c["r"], 0.23
    n = 24
    prof = [(r * 0.62, -wdt / 2), (r * 0.9, -wdt / 2 - 0.01), (r, -wdt / 2 + 0.04), (r, wdt / 2 - 0.04),
            (r * 0.9, wdt / 2 + 0.01), (r * 0.62, wdt / 2)]
    v, f, t = [], [], []
    for i in range(n):
        a = 2 * math.pi * i / n
        for rr, xx in prof:
            v.append((xx, rr * math.cos(a), rr * math.sin(a)))
    P = len(prof)
    for i in range(n):
        for j in range(P - 1):
            a, b = i * P + j, ((i + 1) % n) * P + j
            f.append((a, a + 1, b + 1, b))
            t.append("Rubber")
    tyre = add_mesh(name, v, f, t, parent, smooth=True, subdiv=0)
    # rim: dished disc with five spokes, on the outer face (+x for the right-hand wheels)
    side = 1 if x > 0 else -1
    rv, rf, rt = [], [], []
    rr = r * 0.62
    face = side * (wdt / 2 - 0.02)
    centre = len(rv)
    rv.append((face + side * 0.015, 0, 0))
    for i in range(n):
        a = 2 * math.pi * i / n
        rv.append((face, rr * math.cos(a), rr * math.sin(a)))
    for i in range(n):
        a, b = 1 + i, 1 + (i + 1) % n
        rf.append((centre, a, b) if side > 0 else (centre, b, a))
        rt.append("Rim" if (i % (n // 6)) < 2 else "Trim")   # six spokes
    rim = add_mesh(name + "_Rim", rv, rf, rt, None, smooth=False, subdiv=0)
    tyre.location = (x, y, r)
    rim.parent = tyre
    return tyre


MAT_COLOURS = {
    "Paint": ((0.6, 0.6, 0.62), 0.12, 0.6), "Glass": ((0.02, 0.025, 0.03), 0.02, 0.0), "Trim": ((0.02, 0.02, 0.022), 0.5, 0.0),
    "Chrome": ((0.8, 0.8, 0.82), 0.08, 1.0), "Head": ((0.9, 0.9, 0.85), 0.05, 0.0), "Tail": ((0.5, 0.02, 0.02), 0.1, 0.0),
    "Plate": ((0.85, 0.8, 0.2), 0.4, 0.0), "Rubber": ((0.03, 0.03, 0.03), 0.75, 0.0), "Rim": ((0.55, 0.56, 0.58), 0.25, 1.0),
    "TaxiSign": ((1.0, 0.6, 0.1), 0.3, 0.0),
}


def material(name):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    col, rough, metal = MAT_COLOURS[name]
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if name == "Paint":
        b.inputs["Coat Weight"].default_value = 1.0
        b.inputs["Coat Roughness"].default_value = 0.03
    if name in ("Head", "Tail", "TaxiSign"):
        b.inputs["Emission Color"].default_value = (*col, 1)
        b.inputs["Emission Strength"].default_value = 0.0
        m["lamp"] = 1
    return m


def build_car(name, c, x_offset):
    root = bpy.data.objects.new(name, None)
    scene.collection.objects.link(root)
    v, f, t = build_body(name, c)
    body = add_mesh(f"{name}_Body", v, f, t, root, subdiv=2)
    details(name, c, root)
    track = c["W"] / 2 - 0.13
    for tag, x, y in (("FL", track, -c["wb"] / 2), ("FR", -track, -c["wb"] / 2), ("RL", track, c["wb"] / 2), ("RR", -track, c["wb"] / 2)):
        # Unity flips x: the model's +x side is the car's left in game
        wheel(f"{name}_Wheel{tag}", c, root, x, y)
    root.location = (x_offset, 0, 0)
    return root


def split_by_material(root):
    """One object per material, named <Car>_<Material>, so the game can give each its own material."""
    name = root.name
    parts = [o for o in root.children if o.type == "MESH" and not o.name.startswith(f"{name}_Wheel")]
    bpy.ops.object.select_all(action="DESELECT")
    for o in parts:
        o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    joined = bpy.context.view_layer.objects.active
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.separate(type="MATERIAL")
    bpy.ops.object.mode_set(mode="OBJECT")
    for o in list(root.children):
        if o.type == "MESH" and not o.name.startswith(f"{name}_Wheel"):
            used = {o.data.materials[p.material_index].name for p in o.data.polygons}
            if len(used) != 1:
                continue
            mat = used.pop()
            o.name = o.data.name = f"{name}_{mat}"
            # keep just the one material slot
            m = o.data.materials[[s.name for s in o.data.materials].index(mat)]
            for p in o.data.polygons:
                p.material_index = 0
            o.data.materials.clear()
            o.data.materials.append(m)
    for o in root.children_recursive:
        if o.type == "MESH" and len(o.data.materials) > 1:
            used = {o.data.materials[p.material_index].name for p in o.data.polygons}
            # Keep only the slots in use, in their original order (a rim ends up Trim then Rim).
            keep = [s for s in o.data.materials if s.name in used]
            index = [keep.index(s) if s in keep else 0 for s in o.data.materials]
            remapped = [index[p.material_index] for p in o.data.polygons]
            o.data.materials.clear()
            for m in keep:
                o.data.materials.append(m)
            for p, i in zip(o.data.polygons, remapped):
                p.material_index = i


def main():
    roots = []
    for k, (name, c) in enumerate(CARS.items()):
        root = build_car(name, c, k * 3.0)
        split_by_material(root)
        roots.append(root)
    for k, root in enumerate(roots):
        root.location = (0, 0, 0)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    bpy.ops.export_scene.fbx(filepath=OUT, use_selection=False, object_types={"MESH", "EMPTY"}, mesh_smooth_type="FACE",
                             axis_forward="-Z", axis_up="Y", apply_scale_options="FBX_SCALE_NONE", path_mode="STRIP",
                             bake_anim=False)
    print("wrote", OUT)
    for o in bpy.data.objects:
        if o.parent is None:
            print(o.name, [c.name for c in o.children])


if __name__ == "__main__":
    main()
