"""
Gareth in his suit, rigged and acting the phone call in the train intro.

    blender -b -P Tools/Blender/train_gareth.py -- <project root> [--blend out.blend]

Takes Big G's skeleton from BigG.fbx (same 22 bone names), moves the joints to fit the suited model
(gareth_suit_unrigged.fbx), skins it, and writes Characters/Gareth/GarethTrain.fbx with:
  * the body, its lips cut apart, with a mouth and teeth behind them and five mouth shapes (Open, Wide, Round, Teeth,
    Press) that Scripts/Intro/LipSync.cs drives from the words and the voice;
  * the phone, held in his right hand;
  * "Call", one long clip timed to Assets/_BigG/Intro/TrainIntro.json.
The pose maths comes from bigg_moves.py. office_cast.py rigs the other suited characters with the same code: everything
down to "the phone" reads who it is working on from ACTOR.
"""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ROOT = argv[0] if argv else os.getcwd()
BLEND = argv[argv.index("--blend") + 1] if "--blend" in argv else None
A = os.path.join(ROOT, "Assets/_BigG/")
T = json.load(open(A + "Intro/TrainIntro.json"))

# Where things are on this model, in metres, once it is 1.83 m tall. x to his left, y behind him, z up.
if "ACTOR" not in globals():
    ACTOR = dict(
        name="Gareth", model="gareth_suit_unrigged.fbx", colour="Characters/Gareth/Suit_BaseColor.png",
        mouth=(-.0045, .0295), face=0.0, body_seed=.175,      # middle and half width of the mouth; how much further forward the face is than Gareth's
        lips=[(-.034, 1.6082), (-.031, 1.6083), (-.028, 1.6082), (-.025, 1.6078), (-.022, 1.6074), (-.019, 1.6072), (-.016, 1.6072), (-.013, 1.6068),
              (-.010, 1.6067), (-.007, 1.6067), (-.004, 1.6065), (-.001, 1.6069), (.002, 1.6072), (.005, 1.6077), (.008, 1.6083), (.011, 1.6089),
              (.014, 1.6092), (.017, 1.6100), (.020, 1.6108), (.025, 1.6122)],
        joints={"Hips": (-.012, .03, .965), "Spine": (-.010, .035, 1.06), "Chest": (-.008, .045, 1.19), "UpperChest": (-.006, .055, 1.33),
                "Neck": (-.004, .05, 1.505), "Head": (-.008, .03, 1.60)},
        limbs={"Left": dict(Shoulder=(.035, .05, 1.455), UpperArm=(.182, .07, 1.455), LowerArm=(.246, .085, 1.195), Hand=(.268, .012, .945), HandTip=(.252, -.04, .77),
                            UpperLeg=(.092, .03, .925), LowerLeg=(.098, .018, .50), Foot=(.100, .058, .095), Toes=(.122, -.085, .03), ToeTip=(.135, -.175, .03)),
               "Right": dict(Shoulder=(-.045, .05, 1.455), UpperArm=(-.188, .07, 1.455), LowerArm=(-.250, .085, 1.195), Hand=(-.268, .015, .945), HandTip=(-.252, -.035, .77),
                             UpperLeg=(-.112, .03, .925), LowerLeg=(-.141, .018, .50), Foot=(-.172, .055, .095), Toes=(-.205, -.085, .03), ToeTip=(-.225, -.165, .03))})
FACE = ACTOR["face"]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=A + "Characters/BigG/BigG.fbx")
rig = next(o for o in bpy.data.objects if o.type == "ARMATURE")
bpy.data.objects.remove(next(o for o in bpy.data.objects if o.type == "MESH"))
rig.animation_data_clear()
for act in list(bpy.data.actions):
    bpy.data.actions.remove(act)
for p in rig.pose.bones:
    p.matrix_basis.identity()
rig.name = rig.data.name = ACTOR["name"] + "_Rig"
bpy.ops.import_scene.fbx(filepath=os.path.join(ROOT, "Tools/Blender", ACTOR["model"]))
body = next(o for o in bpy.data.objects if o.type == "MESH")
bpy.context.view_layer.objects.active = body
bpy.ops.object.select_all(action="DESELECT")
body.select_set(True)
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
body.name = body.data.name = ACTOR["name"]
tall = 1.83 / max(v.co.z for v in body.data.vertices)
if abs(tall - 1) > .002:
    body.data.transform(Matrix.Scale(tall, 4))
body.data.materials.clear()

# ----------------------------------------------------------------------------- the mouth: finer mesh, then lips cut apart
import bmesh
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform
XM, HW = ACTOR["mouth"]
LIPS = np.polyfit(*zip(*ACTOR["lips"]), 4)
LIP = float(np.polyval(LIPS, XM)) - 1.6065                    # how much higher the mouth is than Gareth's
def lip_z(x): return float(np.polyval(LIPS, max(XM - .0315, min(XM + .0325, x))))


PLAIN = body.data.copy()                                      # untouched, for the skinning further down
_src = body.data
_vn = [Vector((0, 0, 0)) for _ in _src.vertices]
for l in _src.loops:
    _vn[l.vertex_index] = _vn[l.vertex_index] + _src.corner_normals[l.index].vector
OLD_CO = [v.co.copy() for v in _src.vertices]
OLD_N = [n.normalized() for n in _vn]
OLD_F = [tuple(f.vertices) for f in _src.polygons]
OLD_BVH = BVHTree.FromPolygons(OLD_CO, OLD_F)


def restore_normals():
    """The baked detail relies on the scan's own normals, so put them back after changing the mesh."""
    out = []
    for v in body.data.vertices:
        co, _, k, _ = OLD_BVH.find_nearest(v.co)
        a, b, c = OLD_F[k]
        n_ = barycentric_transform(co, OLD_CO[a], OLD_CO[b], OLD_CO[c], OLD_N[a], OLD_N[b], OLD_N[c]).normalized()
        if not n_.length > .9 or n_.dot(OLD_N[a]) < .2:       # a sliver of a triangle: take the nearest corner instead
            n_ = OLD_N[min((a, b, c), key=lambda q: (OLD_CO[q] - v.co).length)]
        out.append(n_)
    for name in ("custom_normal", "sharp_edge", "sharp_face"):
        if name in body.data.attributes:
            body.data.attributes.remove(body.data.attributes[name])
    body.data.polygons.foreach_set("use_smooth", [True] * len(body.data.polygons))
    body.data.normals_split_custom_set_from_vertices(out)


bm = bmesh.new()
bm.from_mesh(body.data)
near_mouth = lambda c: abs(c.x - XM) < .052 and 1.562 < c.z - LIP < 1.632 and c.y < FACE - .045
while True:                                                   # halve the longest edges, one at a time, so no slivers are left
    long_ = [e for e in bm.edges if e.calc_length() > .0026 and near_mouth(e.verts[0].co) and near_mouth(e.verts[1].co)]
    if not long_:
        break
    longest = max(e.calc_length() for e in long_)
    for e in [e for e in long_ if e.calc_length() > longest * .8]:
        if not e.is_valid:
            continue
        faces = [(f, next(v for v in f.verts if v not in e.verts)) for f in e.link_faces]
        _, v = bmesh.utils.edge_split(e, e.verts[0], .5)
        for f, opposite in faces:
            bmesh.utils.face_split(f, v, opposite)
zone = lambda c: XM - HW - .001 < c.x < XM + HW + .001 and abs(c.z - lip_z(c.x)) < .012 and c.y < FACE - .055
shifted = [v for v in bm.verts if abs(v.co.x - XM) < .06 and 1.55 < v.co.z - LIP < 1.66 and v.co.y < FACE - .03]
for v in shifted:
    v.co.z -= lip_z(v.co.x)
    if abs(v.co.z) < .0004 and abs(v.co.x - XM) < HW + .002 and v.co.y < FACE - .055:
        v.co.z = 0                                            # nearly on the line: put it on the line
flat = lambda c: XM - HW - .001 < c.x < XM + HW + .001 and abs(c.z) < .012 and c.y < FACE - .055
fs = [f for f in bm.faces if all(v in set_ for v in f.verts) and all(flat(v.co) for v in f.verts)] if (set_ := set(shifted)) else []
es = {e for f in fs for e in f.edges}
vs = {v for f in fs for v in f.verts}
cut = bmesh.ops.bisect_plane(bm, geom=list(vs) + list(es) + fs, dist=2e-5, plane_co=(0, 0, 0), plane_no=(0, 0, 1))
seam = [e for e in cut["geom_cut"] if isinstance(e, bmesh.types.BMEdge) and all(XM - HW < v.co.x < XM + HW for v in e.verts)]
on_cut = {v for e in seam for v in e.verts}
new_verts = {v for v in cut["geom_cut"] if isinstance(v, bmesh.types.BMVert)}
back_again = set_ | new_verts                                 # only what was moved down, and what the cut made
for v in back_again:
    v.co.z += lip_z(v.co.x)
bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
seam = [e for e in seam if e.is_valid and len(e.link_faces) == 2]
print("lip edges cut", len(seam))
bmesh.ops.split_edges(bm, edges=seam)
# which side of the cut is each lip vertex on?
bm.verts.index_update()
SIDE = bm.verts.layers.int.new("lip_side")                    # 1 upper lip edge, 2 lower lip edge
for v in bm.verts:
    if abs(v.co.z - lip_z(v.co.x)) < 4e-5 and XM - HW - .0005 < v.co.x < XM + HW + .0005 and v.co.y < FACE - .055 and v.is_boundary:
        m = sum((f.calc_center_median().z - lip_z(f.calc_center_median().x) for f in v.link_faces), 0.0)
        v[SIDE] = 1 if m > 0 else 2
bm.to_mesh(body.data)
bm.free()
for v in body.data.vertices:                                  # the cut must not have moved anything off the old surface
    assert (OLD_BVH.find_nearest(v.co)[0] - v.co).length < .003, ("the mouth cut moved", tuple(v.co))

# ----------------------------------------------------------------------------- joints
J, SIDES = ACTOR["joints"], ACTOR["limbs"]
bpy.ops.object.select_all(action="DESELECT")
bpy.context.view_layer.objects.active = rig
rig.select_set(True)
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
bpy.ops.object.mode_set(mode="EDIT")
eb = rig.data.edit_bones
for b in eb:
    b.use_connect = False
chain = ["Hips", "Spine", "Chest", "UpperChest", "Neck", "Head"]
for a, b in zip(chain, chain[1:] + [None]):
    eb[a].head = J[a]
    eb[a].tail = J[b] if b else (J["Head"][0], J["Head"][1], 1.82)
for side, d in SIDES.items():
    for a, b in (("Shoulder", "UpperArm"), ("UpperArm", "LowerArm"), ("LowerArm", "Hand"), ("Hand", "HandTip"),
                 ("UpperLeg", "LowerLeg"), ("LowerLeg", "Foot"), ("Foot", "Toes"), ("Toes", "ToeTip")):
        eb[side + a].head, eb[side + a].tail = d[a], d[b]
bpy.ops.object.mode_set(mode="OBJECT")

# ----------------------------------------------------------------------------- skin
# Heat weights need a joined-up mesh, so they are worked out on a welded copy and read back by position.
weld = body.copy()
weld.data = PLAIN
bpy.context.scene.collection.objects.link(weld)
bpy.ops.object.select_all(action="DESELECT")
bpy.context.view_layer.objects.active = weld
weld.select_set(True)
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.mesh.remove_doubles(threshold=2e-5)
bpy.ops.object.mode_set(mode="OBJECT")
rig.select_set(True)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.parent_set(type="ARMATURE_AUTO")
NAMES = [b.name for b in rig.data.bones]
ix = {n: i for i, n in enumerate(NAMES)}
WP = np.array([v.co for v in weld.data.vertices])
W = np.zeros((len(WP), len(NAMES)))
gname = {g.index: g.name for g in weld.vertex_groups}
for v in weld.data.vertices:
    for g in v.groups:
        if gname[g.group] in ix:
            W[v.index, ix[gname[g.group]]] = g.weight
if (W.sum(1) < .01).mean() > .5:                              # heat can't cope with loose parts such as glasses: use a fused copy
    fused = weld.copy()
    fused.data = PLAIN.copy()
    fused.parent = None
    fused.modifiers.clear()
    fused.vertex_groups.clear()
    bpy.context.scene.collection.objects.link(fused)
    fused.modifiers.new("Fuse", "REMESH").voxel_size = .007
    bpy.ops.object.select_all(action="DESELECT")
    fused.select_set(True)
    bpy.context.view_layer.objects.active = fused
    bpy.ops.object.modifier_apply(modifier="Fuse")
    fb = bmesh.new()
    fb.from_mesh(fused.data)
    left, parts = set(fb.verts), []
    while left:                                               # only the largest joined-up piece
        part, todo = set(), [left.pop()]
        while todo:
            v = todo.pop()
            part.add(v)
            for e in v.link_edges:
                o_ = e.other_vert(v)
                if o_ in left:
                    left.discard(o_)
                    todo.append(o_)
        parts.append(part)
    parts.sort(key=len, reverse=True)
    print("fused pieces", [len(q) for q in parts[:6]])
    bmesh.ops.delete(fb, geom=[v for q in parts[1:] for v in q], context="VERTS")
    fb.to_mesh(fused.data)
    fb.free()
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    names_ = {g.index: g.name for g in fused.vertex_groups}
    FW = np.zeros((len(fused.data.vertices), len(NAMES)))
    for v in fused.data.vertices:
        for g in v.groups:
            if names_[g.group] in ix:
                FW[v.index, ix[names_[g.group]]] = g.weight
    from scipy.spatial import cKDTree
    d_, i_ = cKDTree(np.array([v.co for v in fused.data.vertices])).query(WP, k=6)
    w_ = 1 / (d_ + 1e-4)
    W = (FW[i_] * w_[:, :, None]).sum(1) / w_.sum(1, keepdims=True)
    bpy.data.objects.remove(fused)
print("unweighted", (W.sum(1) < .01).sum(), "of", len(W))
from mathutils.kdtree import KDTree
lost = np.nonzero(W.sum(1) < .01)[0]
if len(lost):
    good = np.nonzero(W.sum(1) >= .01)[0]
    kd = KDTree(len(good))
    for k in good:
        kd.insert(WP[k], int(k))
    kd.balance()
    for k in lost:
        W[k] = W[kd.find(WP[k])[1]]
W /= W.sum(1, keepdims=True)
# the head is one solid piece above the collar, and nothing above the shoulders belongs to an arm
z = WP[:, 2]
chin = np.clip((FACE - .015 - WP[:, 1]) / .045, 0, 1)                # the chin hangs lower than the back of the skull
t = np.clip((z - 1.565 + .040 * chin) / (.05 - .022 * chin), 0, 1)[:, None]
solid = np.zeros_like(W)
solid[:, ix["Head"]] = 1
W = W * (1 - t) + solid * t
# Which surface is arm and which is jacket or trousers? Walk outwards over the mesh from the fingertips and from the
# body at the same time; whoever arrives first owns the vertex.
import heapq
E = np.array([e.vertices[:] for e in weld.data.edges])
near = [[] for _ in WP]
for a, b in E:
    d = float(np.linalg.norm(WP[a] - WP[b])) + 1e-5
    near[a].append((b, d))
    near[b].append((a, d))
label = np.zeros(len(WP), int)
dist = np.full(len(WP), 1e9)
heap = []
def seed(k, lab):
    dist[k] = 0
    label[k] = lab
    heapq.heappush(heap, (0.0, int(k)))
for lab, s in ((1, 1), (2, -1)):
    for k in np.nonzero((s * WP[:, 0] > .228) & (z > .955) & (z < 1.17))[0]:      # clear of the jacket: certainly sleeve
        seed(k, lab)
    seed(np.argmin(np.linalg.norm(WP - np.array(SIDES["Left" if s > 0 else "Right"]["HandTip"]), axis=1)), lab)
for k in np.nonzero(((np.abs(WP[:, 0]) < ACTOR["body_seed"]) & (z > .74) & (z < 1.3)) | (z < .74))[0]:
    seed(k, 3)
while heap:
    d, a = heapq.heappop(heap)
    if d > dist[a]:
        continue
    for b, w in near[a]:
        if d + w < dist[b]:
            dist[b], label[b] = d + w, label[a]
            heapq.heappush(heap, (d + w, b))
# skin, from the colour texture
img = bpy.data.images.load(A + ACTOR["colour"])
px = np.array(img.pixels[:], np.float32).reshape(img.size[1], img.size[0], 4)
uv_at = {}
for l in weld.data.loops:
    uv_at[l.vertex_index] = weld.data.uv_layers[0].data[l.index].uv
rgb = np.array([px[int(uv_at[v][1] * img.size[1]) % img.size[1], int(uv_at[v][0] * img.size[0]) % img.size[0], :3] if v in uv_at else (0, 0, 0) for v in range(len(WP))])
skin = ((rgb[:, 0] > .3) & (rgb[:, 0] > rgb[:, 2] * 1.25)).astype(float)
for _ in range(2):
    acc, cnt = np.zeros(len(WP)), np.zeros(len(WP))
    np.add.at(acc, E[:, 0], skin[E[:, 1]]); np.add.at(acc, E[:, 1], skin[E[:, 0]])
    np.add.at(cnt, E.ravel(), 1)
    skin = np.where(acc / np.maximum(cnt, 1) > .5, 1.0, 0.0)
legs = [i for n, i in ix.items() if "Leg" in n or "Foot" in n or "Toes" in n]
arms = [i for n, i in ix.items() if "Arm" in n or "Hand" in n]
for lab, side in ((1, "Left"), (2, "Right")):
    mine = label == lab
    cloth = mine & (z < 1.10)
    W[cloth] = 0                                              # sleeve and shirt cuff ride on the forearm...
    W[cloth, ix[side + "LowerArm"]] = 1
    hand = mine & (z < .985) & ((skin > .5) | (z < .885))
    W[hand] = 0                                               # ...and the hand turns inside them
    W[hand, ix[side + "Hand"]] = 1
    above = np.nonzero(mine & (z >= 1.10))[0]
    others = [i for n, i in ix.items() if n not in (side + "UpperArm", side + "LowerArm", side + "Shoulder", "UpperChest", "Chest")]
    W[np.ix_(above, others)] = 0
trunk = label == 3
W[np.ix_(np.nonzero(trunk)[0], arms)] *= np.clip((z[trunk] - 1.2) / .14, 0, 1)[:, None]
W[np.ix_(trunk & (z > 1.12), legs)] = 0
bare = W.sum(1) < 1e-6
W[bare, ix["Spine"]] = 1
W /= W.sum(1, keepdims=True)
arm_side = ~trunk
print("sleeve and hand", int((label == 1).sum()), int((label == 2).sum()), "skin", int(skin.sum()))
# smooth along the surface, so the jacket bends softly over the hips
deg = np.bincount(E.ravel(), minlength=len(W))[:, None]
hip = np.clip(1 - np.abs(z - .93) / .2, 0, 1)[:, None] * (~arm_side)[:, None]
for _ in range(40):
    S = np.zeros_like(W)
    np.add.at(S, E[:, 0], W[E[:, 1]])
    np.add.at(S, E[:, 1], W[E[:, 0]])
    W = W * (1 - .5 * hip) + S / np.maximum(deg, 1) * .5 * hip
pit = np.clip(1 - np.abs(z - 1.235) / .13, 0, 1)[:, None] * np.clip(1 - np.abs(np.abs(WP[:, 0]) - .195) / .06, 0, 1)[:, None]
for _ in range(60):                                           # and under the arms
    S = np.zeros_like(W)
    np.add.at(S, E[:, 0], W[E[:, 1]])
    np.add.at(S, E[:, 1], W[E[:, 0]])
    W = W * (1 - .8 * pit) + S / np.maximum(deg, 1) * .8 * pit
top = np.argsort(-W, 1)[:, :4]
keep = np.zeros_like(W)
np.put_along_axis(keep, top, np.take_along_axis(W, top, 1), 1)
W = keep / keep.sum(1, keepdims=True)
kd = KDTree(len(WP))
for k, p in enumerate(WP):
    kd.insert(p, k)
kd.balance()
body.vertex_groups.clear()
groups = [body.vertex_groups.new(name=n) for n in NAMES]
for v in body.data.vertices:
    for g in np.nonzero(W[kd.find(v.co)[1]] > .004)[0]:
        groups[g].add([v.index], float(W[kd.find(v.co)[1]][g]), "REPLACE")
lab_of = [int(label[kd.find(v.co)[1]]) for v in body.data.vertices]
bm = bmesh.new()
bm.from_mesh(body.data)
bm.faces.ensure_lookup_table()
torn = [f for f in bm.faces if len({lab_of[v.index] for v in f.verts}) > 1 and max(v.co.z for v in f.verts) < 1.19]
print("faces cut between hand and jacket", len(torn))
if torn:
    bmesh.ops.delete(bm, geom=torn, context="FACES_ONLY")
    bm.to_mesh(body.data)
bm.free()
bpy.data.objects.remove(weld)
body.parent = rig
body.modifiers.new("Armature", "ARMATURE").object = rig

# ----------------------------------------------------------------------------- mouth shapes
restore_normals()
lip_side = [d.value for d in body.data.attributes["lip_side"].data]
body.data.attributes.remove(body.data.attributes["lip_side"])
JAW = Vector((XM + .0045, FACE + .018, 1.655 + LIP))                                # hinge, just in front of the ears
SHAPES = ("Open", "Wide", "Round", "Teeth", "Press")
def ss(t): t = max(0.0, min(1.0, t)); return t * t * (3 - 2 * t)


def jaw_turn(c, deg):
    return JAW + Matrix.Rotation(math.radians(deg), 3, "X") @ (c - JAW) - c


def lip_move(c, side):
    """How far a point of the face moves in each shape. side: 1 upper lip, 2 lower lip, 0 work it out from the height."""
    f = lip_z(c.x)
    d = c.z - f
    lower = side == 2 or (side == 0 and d < 0)
    r = abs(c.x - XM) / HW
    front = 1 - ss((c.y - FACE + .070) / .035)
    # jaw: everything under the lips, fading out over the cheeks and under the chin
    inside = max(0.0, 1 - min(r, 1) ** 2)
    edge = .30
    lip_jaw = edge + (1 - edge) * inside ** .55
    cheek = ss((.010 - d) / .032)
    away = ss((r - .92) / .55)
    if lower:
        full = 1 + (cheek - 1) * ss((r - .55) / .6)
        j = lip_jaw + (full - lip_jaw) * ss(-d / .015)
        j = j * (1 - away) + cheek * ss((2.3 - r) / 1.1) * away
    else:
        j = edge * min(r, 1) ** 3 * (1 - ss(d / .014)) * (1 - away) + cheek * ss((2.3 - r) / 1.1) * away * .8
    j *= 1 - ss((c.y - FACE + .072) / .075)
    lip = math.exp(-(d / .0095) ** 2) * math.exp(-(max(0, r - 1) * HW / .011) ** 2) * front
    mid = inside ** .5
    sgn = (1 if c.x > XM else -1) * min(r, 1.15)
    up = 0 if lower else 1
    return {
        "Open": jaw_turn(c, 5.2) * j + Vector((0, 0, .0016)) * lip * up * mid - Vector((sgn * .0022, 0, 0)) * lip,
        "Wide": jaw_turn(c, 1.1) * j + Vector((sgn * .0042, .0022 * r, .0008 * r)) * lip + Vector((0, .0008, .0014)) * lip * up * mid - Vector((0, 0, .0010)) * lip * (1 - up) * mid,
        "Round": jaw_turn(c, 1.7) * j + Vector((-sgn * .0088, -.0052 * (.35 + .65 * mid), 0)) * lip,
        "Teeth": jaw_turn(c, .5) * j + (Vector((0, -.0004, .0019)) * up + Vector((0, .0034, .0016)) * (1 - up)) * lip * (.3 + .7 * mid),
        "Press": (Vector((0, .0012, -.0007)) * up + Vector((0, .0012, .0007)) * (1 - up)) * lip * (.3 + .7 * mid) + Vector((sgn * .0008, 0, 0)) * lip,
    }


def add_shapes(o, moves):
    o.shape_key_add(name="Basis")
    for name in SHAPES:
        k = o.shape_key_add(name=name)
        for i, m in enumerate(moves):
            if m:
                k.data[i].co = o.data.vertices[i].co + m[name]


moves = [lip_move(v.co, lip_side[v.index]) if abs(v.co.x - XM) < .085 and 1.53 < v.co.z - LIP < 1.66 and v.co.y < FACE + .01 else None for v in body.data.vertices]
add_shapes(body, moves)


def head_part(name, verts, faces, moves):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    o.parent = rig
    o.vertex_groups.new(name="Head").add(list(range(len(verts))), 1, "REPLACE")
    o.modifiers.new("Armature", "ARMATURE").object = rig
    add_shapes(o, moves)
    return o


# the inside of the mouth: a pocket hung from the two lip edges
rows = {1: {}, 2: {}}
for v in body.data.vertices:
    if lip_side[v.index]:
        rows[lip_side[v.index]].setdefault(round(v.co.x, 5), v.co.copy())
xs = np.linspace(XM - HW + .0006, XM + HW - .0006, 25)
def along(row, x):
    ks = sorted(row)
    return Vector((x, float(np.interp(x, ks, [row[k].y for k in ks])), lip_z(x)))
V, M = [], []
LAYERS = [(-.0002, 0), (.004, .0035), (.011, .009), (.024, .012), (.036, .008), (.040, 0)]
for side in (1, 2):
    for depth, open_ in LAYERS:
        for x in xs:
            p0 = along(rows[side], x)
            r = abs(x - XM) / HW
            co = p0 + Vector(((XM - x) * depth * 9, depth * (1 - .25 * r), (open_ if side == 1 else -open_) * (1 - r * r) ** .5))
            V.append(co)
            m0 = lip_move(p0, side)
            k = min(1, depth / .012)
            jaw = {"Open": 5.2, "Wide": 1.1, "Round": 1.7, "Teeth": .5, "Press": 0}
            M.append({n: m0[n].lerp(jaw_turn(co, jaw[n]) * (1 if side == 2 else 0) * (1 - r * r * .7) * (1 if depth < .039 else .5), k) for n in SHAPES})
n, L_ = len(xs), len(LAYERS)
F = []
for s_ in range(2):
    for a in range(L_ - 1):
        for b in range(n - 1):
            q = [s_ * L_ * n + a * n + b, s_ * L_ * n + a * n + b + 1, s_ * L_ * n + (a + 1) * n + b + 1, s_ * L_ * n + (a + 1) * n + b]
            F.append(q if s_ == 0 else q[::-1])
for a in range(L_ - 1):                                       # and its sides
    for b in (0, n - 1):
        F.append([a * n + b, (a + 1) * n + b, L_ * n + (a + 1) * n + b, L_ * n + a * n + b])
for b in range(n - 1):
    F.append([(L_ - 1) * n + b, (L_ - 1) * n + b + 1, (2 * L_ - 1) * n + b + 1, (2 * L_ - 1) * n + b])
head_part("Mouth_Inside", V, F, M)

# teeth: eight above, eight below, on a curve behind the lips
V, F, M = [], [], []
y_front = along(rows[1], XM).y
for upper in (True, False):
    w = [.0044, .0036, .0039, .0036] if upper else [.0028, .0030, .0034, .0036]          # half widths, from the middle out
    for sg in (1, -1):
        at = 0.0
        for k, hw in enumerate(w):
            u = at + hw
            at += 2 * hw + .0001
            R_ = .0235
            a = u / R_
            cx, cy = XM + sg * R_ * math.sin(a), y_front + (.0062 if upper else .0082) + R_ * (1 - math.cos(a)) * 1.25
            t_ = Vector((math.cos(a), sg * math.sin(a) * 1.25, 0)).normalized()
            n_ = Vector((t_.y, -t_.x, 0))
            top, bottom = (.0085, (-.0012 if k != 1 else -.0005)) if upper else (-.0016, -.0095)
            base = len(V)
            prof = [(-1, .0010), (-.72, 0), (.72, 0), (1, .0010)]
            for h in (0, .12, .88, 1):
                zz_ = bottom + (top - bottom) * h
                tip = (h == 0 and upper) or (h == 1 and not upper)
                for px_, dep in prof:
                    c = Vector((cx, cy, lip_z(XM) + zz_)) + t_ * px_ * hw * (.86 if tip else 1) - n_ * (dep + (.0009 if tip else 0))
                    V.append(c)
                    M.append({"Open": jaw_turn(c, 0 if upper else 5.2), "Wide": jaw_turn(c, 0 if upper else 1.1), "Round": jaw_turn(c, 0 if upper else 1.7),
                              "Teeth": jaw_turn(c, 0 if upper else .5), "Press": Vector((0, 0, 0))})
            for h in range(3):
                for q in range(3):
                    f = [base + h * 4 + q, base + h * 4 + q + 1, base + (h + 1) * 4 + q + 1, base + (h + 1) * 4 + q]
                    F.append(f)
teeth = head_part("Mouth_Teeth", V, F, M)


def face_towards(o, wanted):
    """Turns round any face that looks the wrong way; the game doesn't draw the backs of faces."""
    b2 = bmesh.new()
    b2.from_mesh(o.data)
    b2.normal_update()
    bmesh.ops.reverse_faces(b2, faces=[f for f in b2.faces if f.normal.dot(wanted(f.calc_center_median())) < 0])
    b2.to_mesh(o.data)
    b2.free()


face_towards(bpy.data.objects["Mouth_Inside"], lambda c: Vector((XM, y_front + .014, lip_z(XM))) - c)
face_towards(teeth, lambda c: c - Vector((XM, y_front + .034, c.z)))

# ----------------------------------------------------------------------------- pose helpers from bigg_moves.py
src = open(os.path.join(ROOT, "Tools/Blender/bigg_moves.py")).read()
bones = rig.data.bones
exec(src[src.index("FPS = 30"):src.index("argv = ")])
exec(src[src.index("REST = {"):src.index("# ----------------------------------------------------------------------------- gait model")])


def axes(d, n):
    """Basis with Y along d and X as close to n as it can be."""
    y = Vector(d).normalized()
    n = Vector(n)
    x = (n - y * n.dot(y)).normalized()
    return Matrix((x, y, x.cross(y))).transposed()


# At rest the right hand hangs down with its palm towards his leg (+X).
hand_dir = Vector(SIDES["Right"]["HandTip"]) - Vector(SIDES["Right"]["Hand"])
HAND_REST = axes(hand_dir, (1, 0, 0))
def right_hand(d, palm): return axes(d, palm) @ HAND_REST.inverted()
LHAND_REST = axes(Vector(SIDES["Left"]["HandTip"]) - Vector(SIDES["Left"]["Hand"]), (-1, 0, 0))
def left_hand(d, palm): return axes(d, palm) @ LHAND_REST.inverted()


# ----------------------------------------------------------------------------- phone, in the resting hand
PH_W, PH_L, PH_T = .0715, .149, .0082
wrist = Vector(SIDES["Right"]["Hand"])
B = HAND_REST                                                 # X out of the palm, Y towards the fingertips
hand_pts = np.array([v.co for v in body.data.vertices if v.co.x < -.205 and .77 < v.co.z < .93])
local = (hand_pts - np.array(wrist)) @ np.array(B)            # hand space
palm = np.percentile(local[(local[:, 1] > .05) & (local[:, 1] < .12)][:, 0], 88)
PHONE_LOCAL = Vector((palm + .001, .098, float(np.median(local[(local[:, 1] > .05) & (local[:, 1] < .12)][:, 2]))))
print("palm offset", round(float(palm), 3), "phone at", PHONE_LOCAL)


def rounded(w, l, r, n=6):
    pts = []
    for cx, cy, a0 in ((w / 2 - r, l / 2 - r, 0), (-w / 2 + r, l / 2 - r, 90), (-w / 2 + r, -l / 2 + r, 180), (w / 2 - r, -l / 2 + r, 270)):
        for i in range(n + 1):
            a = math.radians(a0 + 90 * i / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def phone_part(name, rings, uv=None):
    """rings: list of (outline, height). The first and last are capped."""
    verts, faces = [], []
    for outline, h in rings:
        for a, b in outline:                                  # a across the phone, b along it, h out of the screen
            verts.append(wrist + B @ (PHONE_LOCAL + Vector((h, b, -a))))
    n = len(rings[0][0])
    for k in range(len(rings) - 1):
        for i in range(n):
            j = (i + 1) % n
            faces.append((k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i))
    faces.append(tuple(range(n))[::-1])
    faces.append(tuple(range((len(rings) - 1) * n, len(rings) * n)))
    if uv:
        faces = faces[-1:]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    if uv:
        layer = me.uv_layers.new(name="UVMap")
        outline = rings[-1][0]
        for k, loop in enumerate(me.polygons[0].loop_indices):
            a, b = outline[me.loops[loop].vertex_index - (len(rings) - 1) * n]
            layer.data[loop].uv = (.5 + a / uv[0], .5 + b / uv[1])
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    o.parent = rig
    g = o.vertex_groups.new(name="RightHand")
    g.add(list(range(len(me.vertices))), 1, "REPLACE")
    o.modifiers.new("Armature", "ARMATURE").object = rig
    return o


big, small = rounded(PH_W, PH_L, .0095), rounded(PH_W - .003, PH_L - .003, .008)
phone_part("Phone_Case", [(small, -PH_T / 2), (big, -PH_T / 2 + .0015), (big, PH_T / 2 - .0015), (small, PH_T / 2)])
scr = rounded(PH_W - .0055, PH_L - .0055, .007)
phone_part("Phone_Screen", [(scr, PH_T / 2), (scr, PH_T / 2 + .0003)], uv=(PH_W - .0055, PH_L - .0055))

# ----------------------------------------------------------------------------- the performance
N = int(round(T["length"] * FPS)) + 1
LINES, ANSWER, HANG = T["lines"], T["answer"], T["hangUp"]
START = [l["start"] for l in LINES]
SEAT = Vector((0, -.02, .575))
rng = np.random.default_rng(5)


def track(keys):
    """Eased curve through (time, value...) keys: hold, then move over the given time."""
    def at(t):
        v = np.array(keys[0][2], float)
        for start, dur, target in keys[1:]:
            v = v + (np.array(target, float) - v) * smooth((t - start) / dur)
        return v
    return at


# yaw (+ towards the window), pitch (+ down), tilt of the head
S = lambda n: START[n - 1]
gaze = track([(0, 0, (38, 4, 0)), (2.95, .5, (-6, 24, -3)), (4.9, .5, (-10, 32, -4)), (6.35, .9, (4, 4, -5)),
              (S(1) + .3, .8, (14, 3, -5)), (S(2) + .3, .6, (-20, 2, -5)), (S(3), .7, (-4, 5, -4)), (S(4) + .5, .5, (2, 1, -5)), (S(4) + 1.9, .35, (-3, 7, -7)),
              (S(5), .5, (6, 3, -4)), (S(6) + .6, .6, (22, 5, -6)), (S(6) + 3.4, .8, (30, 7, -6)), (S(7) - .2, .6, (0, 2, -4)),
              (S(8) + .5, .4, (-5, 8, -6)), (S(9) + .2, .7, (4, 2, -5)), (S(9) + 3.0, .8, (12, 9, -6)), (S(9) + 5.3, .6, (3, 4, -5)),
              (S(10) + .1, .6, (0, 11, -4)), (S(11) + .5, .8, (34, 3, -6)), (S(12) - .3, .6, (4, 4, -5)), (S(13) + .7, .7, (-8, 6, -6)), (S(13) + 2.4, .8, (5, 3, -5)),
              (S(14) + .6, .7, (26, 2, -6)), (S(14) + 2.7, .5, (2, 5, -6)), (S(15) - .3, .5, (-2, 3, -4)),
              (HANG + .5, .8, (-9, 30, -2)), (HANG + 3.0, 1.0, (36, 3, 0))])
lift = track([(0, 0, (0,)), (6.3, 1.05, (1,)), (HANG + .45, 1.05, (0,))])         # 0 phone in the lap, 1 at the ear
lean = track([(0, 0, (0,)), (S(4) + .4, 1.4, (5,)), (S(6) + 4.6, 1.4, (2,)), (S(9) + .3, 1.6, (7,)), (S(12), 1.2, (4,)), (HANG + .8, 1.6, (1,)), (HANG + 3.0, 1.4, (-2,))])
hand2 = track([(0, 0, (0,)), (S(6) + .4, .9, (1,)), (S(11), 1.0, (0,)), (S(14) + .3, .9, (1,)), (HANG + 2.8, 1.0, (0,))])   # left hand: thigh, table
wander = [(rng.uniform(.13, .5), rng.uniform(0, 7), rng.uniform(-1, 1)) for _ in range(12)]
def drift(t, k): return sum(a * math.sin(6.283 * f * t + p) for f, p, a in wander[k * 3:k * 3 + 3])


EAR = Vector((-.092, .022, 1.695))                                      # on the head at rest
MOUTH = Vector((-.060, -.070, 1.635))


def pose_at(t, wrist_r=None):
    p = Pose()
    yaw, pitch, tilt = gaze(t)
    up = float(lift(t)[0])
    br = math.sin(6.283 * t / 3.9)
    sway = .9 * math.sin(6.283 * t / 2.7) + .5 * math.sin(6.283 * t / 1.13 + 1)
    speak = 0.0
    for l in LINES:
        if l["speaker"] == "GARETH" and l["start"] - .1 < t < l["end"]:
            u = t - l["start"]
            speak = math.sin(math.pi * smooth((t - l["start"] + .1) / (l["end"] - l["start"] + .1))) * math.sin(u * 7.5)
    f = float(lean(t)[0])
    p.hips = SEAT - HEAD["Hips"]
    p.extra["Hips"] = Rx(-14)
    p.extra["Spine"] = Rx(1 + f * .5) @ Ry(.4 * sway)
    p.extra["Chest"] = Rx(5 + f * .3 + .35 * br) @ Ry(.3 * sway) @ Rz(yaw * .06)
    p.extra["UpperChest"] = Rx(5 + f * .2 + .3 * br) @ Rz(yaw * .06)
    yaw += 1.2 * drift(t, 0)
    pitch += .9 * drift(t, 1) + 2.2 * speak
    tilt += .8 * drift(t, 2) + .5 * sway
    p.absolute["Neck"] = Rz(yaw * .4) @ Rx(pitch * .35 + 3) @ Ry(-tilt * .4)
    p.absolute["Head"] = Rz(yaw) @ Rx(pitch) @ Ry(-tilt)
    for side, leg in LEG.items():
        s_ = leg["s"]
        ankle = Vector((s_ * (.13 if s_ > 0 else .15), -.45 if s_ > 0 else -.40, .098))
        foot = Rz(-7 * s_ * -1)
        p.feet[side] = (ankle, foot, foot)
    # left hand: on his thigh, or resting on the edge of the table
    k = float(hand2(t)[0])
    a, b = Vector((.165, -.30, .715)), Vector((.13, -.50, .785))
    p.hands["Left"] = (a.lerp(b, k) + Vector((0, 0, .03 * math.sin(math.pi * k) + .002 * br)), Vector((.75, .35, -.6)))
    q = left_hand(Vector((-.30, -.80, -.52)), (0, .5, -.8)).to_quaternion().slerp(left_hand(Vector((-.42, -.86, -.22)), (0, .2, -1)).to_quaternion(), k)
    p.absolute["LeftHand"] = q.to_matrix()
    p.extra["RightShoulder"] = Ry(4 * up)
    # right hand: phone in the lap, or at the ear. The ear is wherever the head is.
    world, _ = solve(clone(p))
    M = world["Head"] @ REST["Head"].inverted()
    ear, mouth = M @ EAR, M @ MOUTH
    along = (ear - mouth).normalized()
    out = M.to_3x3() @ Vector((1, 0, 0))
    R_ear = right_hand(along + Vector((0, .1, .25)), out)
    at_ear = ear.lerp(mouth, .72) - out * .014
    R_lap = right_hand(Vector((.42, -.74, .36)), Vector((.10, .55, .85)))
    in_lap = Vector((-.075, -.345, .925 + .002 * br))
    q = R_lap.to_quaternion().slerp(R_ear.to_quaternion(), up)
    R = q.to_matrix()
    c = in_lap.lerp(at_ear, up) + Vector((-.05, -.05, 0)) * math.sin(math.pi * up)
    wr = c - R @ B @ PHONE_LOCAL
    p.hands["Right"] = (wr, Vector((-.55, -.05, -1.0)).lerp(Vector((-.42, -.10, -1.0)), up))
    p.absolute["RightHand"] = R
    return p


def clone(p):
    q = Pose()
    q.hips, q.extra, q.absolute, q.feet, q.hands = p.hips.copy(), dict(p.extra), dict(p.absolute), dict(p.feet), dict(p.hands)
    return q


frames, worst = [], 0
for i in range(N):
    w, short = solve(pose_at(i / FPS))
    worst = max(worst, short)
    frames.append(w)
print("frames", N, "leg shortfall", round(worst, 3))
bpy.context.scene.render.fps = FPS
bpy.context.scene.frame_start, bpy.context.scene.frame_end = 1, N
key(frames, "Call", False)

bpy.context.scene.frame_set(int(START[3] * FPS))              # nothing should be stretched while he is on the phone
posed = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
Q, F_ = np.array([v.co for v in posed.vertices]), np.array([f.vertices[:] for f in posed.polygons])
longest = float(np.linalg.norm(Q[F_] - Q[np.roll(F_, 1, 1)], axis=2).max())
print("longest edge when posed", round(longest, 3))
assert longest < .2, "the mesh is torn"
if BLEND:
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)
out = A + "Characters/Gareth/GarethTrain.fbx"
bpy.ops.export_scene.fbx(
    filepath=out, use_selection=False, object_types={"ARMATURE", "MESH"}, add_leaf_bones=False,
    bake_anim=True, bake_anim_use_all_actions=True, bake_anim_use_nla_strips=False,
    bake_anim_force_startend_keying=True, bake_anim_simplify_factor=0.2, bake_anim_step=1.0,
    primary_bone_axis="Y", secondary_bone_axis="X", mesh_smooth_type="FACE", use_tspace=False,
    apply_scale_options="FBX_SCALE_NONE", axis_forward="-Z", axis_up="Y", path_mode="STRIP",
    embed_textures=False, use_armature_deform_only=False)
print("wrote", out, os.path.getsize(out) // 1024, "KB")
