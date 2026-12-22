"""
Opens Threadneedless Street onto the rest of Lundown: cuts an alley through each terrace and
closes the cut ends with brick party walls, then writes Street.fbx back out.

    blender -b -P Tools/Blender/street_alleys.py -- <project root>

Safe to run twice: the cut is a no-op once the alleys are open, and the walls are replaced.
Coordinates are the ones the street was modelled in: x across, y along (towards the river is +y), z up.
"""
import os
import sys

import bpy
import bmesh  # after bpy, which loads it
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ROOT = argv[0] if argv else os.getcwd()
FBX = os.path.join(ROOT, "Assets/_BigG/Environment/Street/Street.fbx")

# One alley each side, opposite the zebra crossing.
ALLEY_Y = (-51.0, -45.0)
ALLEY_X = (6.55, 17.2)          # from the shop fronts to beyond the back wall
KEEP = {"St_Road", "St_Pavement", "St_Kerb", "St_LinesWhite", "St_LinesYellow"}

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=FBX)

section = {}   # (side, y) -> {x bin: highest z on the cut}, to shape the party walls
BIN = 0.2
for o in bpy.data.objects:
    if o.type != "MESH" or o.name in KEEP:
        continue
    bm = bmesh.new()
    bm.from_mesh(o.data)
    inv = o.matrix_world.inverted()
    for y in ALLEY_Y:
        geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
        co = inv @ Vector((0, y, 0))
        no = (inv.to_3x3() @ Vector((0, 1, 0))).normalized()
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=co, plane_no=no)
    if o.name in ("St_Slate", "St_BrickStock", "St_BrickRed", "St_Stucco", "St_Trim"):
        for v in bm.verts:
            w = o.matrix_world @ v.co
            for y in ALLEY_Y:
                if abs(w.y - y) < 0.01 and ALLEY_X[0] <= abs(w.x) <= ALLEY_X[1] - 0.6:
                    key = (1 if w.x > 0 else -1, y)
                    b = round(abs(w.x) / BIN)
                    section.setdefault(key, {})
                    section[key][b] = max(section[key].get(b, 0.0), w.z)
    inner = 4.6 if o.name == "St_Iron" else ALLEY_X[0]   # the area railings stand in front of the houses
    doomed = []
    for f in bm.faces:
        c = o.matrix_world @ f.calc_center_median()
        if ALLEY_Y[0] < c.y < ALLEY_Y[1] and inner < abs(c.x) < ALLEY_X[1]:
            doomed.append(f)
    bmesh.ops.delete(bm, geom=doomed, context="FACES")
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bm.to_mesh(o.data)
    bm.free()
    if doomed:
        print(f"{o.name}: removed {len(doomed)} faces")

# The brick texture's world size, measured on the terrace itself.
def brick_tile():
    o = bpy.data.objects["St_BrickStock"]
    me = o.data
    uv = me.uv_layers.active.data
    best = None
    for p in me.polygons:
        if abs(p.normal.z) > 0.1 or p.area < 4:
            continue
        a, b = p.loop_indices[0], p.loop_indices[1]
        dw = ((o.matrix_world @ me.vertices[me.loops[a].vertex_index].co) - (o.matrix_world @ me.vertices[me.loops[b].vertex_index].co)).length
        du = (Vector(uv[a].uv) - Vector(uv[b].uv)).length
        if du > 1e-4:
            best = dw / du
            break
    return best or 3.0


BRICK_TILE = brick_tile()
print("brick tile", BRICK_TILE)

# Party walls follow the outline of the cut: brick from the pavement up to the roof line.
verts, faces = [], []
for (side, y), bins in section.items():
    xs = sorted(bins)
    pts = [(b * BIN, bins[b]) for b in xs]
    # keep the outline only (drop dips left by window reveals), and seal it a little into the roof
    top = []
    for x, z in pts:
        if z > 2.0:
            top.append((x, z + 0.05))
    facing = 1 if y == ALLEY_Y[0] else -1
    yy = y + 0.02 * facing
    for (xa, za), (xb, zb) in zip(top, top[1:]):
        if xb - xa > 3.0:
            continue
        a, b = Vector((side * xa, yy, 0)), Vector((side * xb, yy, 0))
        c, d = Vector((side * xb, yy, zb)), Vector((side * xa, yy, za))
        i = len(verts)
        verts.extend([a, b, c, d])
        faces.append((i, i + 1, i + 2, i + 3) if (side * facing) < 0 else (i + 1, i, i + 3, i + 2))
    print("party wall", side, y, [(round(x,1), round(z,1)) for x, z in top])

mesh = bpy.data.meshes.new("St_AlleyWalls")
mesh.from_pydata([tuple(v) for v in verts], [], faces)
uv = mesh.uv_layers.new(name="UVMap")
for poly in mesh.polygons:
    for li in poly.loop_indices:
        v = verts[mesh.loops[li].vertex_index]
        uv.data[li].uv = (abs(v.x) / BRICK_TILE, v.z / BRICK_TILE)
mesh.update()
walls = bpy.data.objects.new("AlleyWalls", mesh)
bpy.context.scene.collection.objects.link(walls)
brick = bpy.data.objects["St_BrickStock"]
walls.matrix_world = brick.matrix_world.copy()
mesh.transform(brick.matrix_world.inverted())
bpy.ops.object.select_all(action="DESELECT")
walls.select_set(True)
brick.select_set(True)
bpy.context.view_layer.objects.active = brick
bpy.ops.object.join()

bpy.ops.export_scene.fbx(filepath=FBX, use_selection=False, object_types={"MESH"}, mesh_smooth_type="FACE",
                         axis_forward="-Z", axis_up="Y", apply_scale_options="FBX_SCALE_NONE", path_mode="STRIP")
print("wrote", FBX)
