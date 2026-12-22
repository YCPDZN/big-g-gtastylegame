"""
Josiah Richards and Peter Chambers, rigged and acting the office scene.

    blender -b -P Tools/Blender/office_cast.py -- <project root> <Josiah|Peter> [--blend out.blend]

Uses the rigging in train_gareth.py (same skeleton, lips, mouth and five mouth shapes) with this model's own measurements,
then keys "Talk", one long clip timed to Assets/_BigG/Intro/OfficeScene.json. Writes Characters/<name>/<name>.fbx.
Both stand on the spot. The scene puts them in the room and turns them to face each other.
"""
import math
import os
import sys

argv = sys.argv[sys.argv.index("--") + 1:]
WHO = argv[1]
ACTORS = {
    "Josiah": dict(
        name="Josiah", model="josiah_unrigged.fbx", colour="Characters/Josiah/Josiah_BaseColor.png",
        mouth=(-.0010, .0300), face=-.028, body_seed=.165,
        lips=[(-.034, 1.6163), (-.030, 1.6157), (-.025, 1.6155), (-.020, 1.6155), (-.015, 1.6155), (-.010, 1.6155), (-.005, 1.6154), (0, 1.6154),
              (.005, 1.6154), (.010, 1.6156), (.015, 1.6160), (.020, 1.6168), (.025, 1.6180), (.030, 1.6196)],
        joints={"Hips": (0, .02, .965), "Spine": (0, .025, 1.06), "Chest": (0, .03, 1.19), "UpperChest": (0, .04, 1.33), "Neck": (0, .035, 1.51), "Head": (0, .005, 1.605)},
        limbs={"Left": dict(Shoulder=(.035, .045, 1.46), UpperArm=(.192, .055, 1.46), LowerArm=(.258, .030, 1.195), Hand=(.238, -.068, .935), HandTip=(.205, -.118, .81),
                            UpperLeg=(.095, .02, .925), LowerLeg=(.112, .030, .50), Foot=(.097, .066, .095), Toes=(.107, -.09, .03), ToeTip=(.112, -.165, .03)),
               "Right": dict(Shoulder=(-.035, .045, 1.46), UpperArm=(-.192, .055, 1.46), LowerArm=(-.258, .030, 1.195), Hand=(-.248, -.068, .935), HandTip=(-.225, -.118, .81),
                             UpperLeg=(-.100, .02, .925), LowerLeg=(-.135, .030, .50), Foot=(-.145, .066, .095), Toes=(-.165, -.09, .03), ToeTip=(-.178, -.165, .03))}),
    "Peter": dict(
        name="Peter", model="peter_unrigged.fbx", colour="Characters/Peter/Peter_BaseColor.png",
        mouth=(.0090, .0270), face=-.056, body_seed=.145,
        lips=[(-.022, 1.6004), (-.018, 1.6002), (-.013, 1.6000), (-.008, 1.6000), (-.003, 1.6000), (.002, 1.6000), (.007, 1.6000), (.012, 1.6001),
              (.017, 1.6003), (.022, 1.6007), (.027, 1.6013), (.032, 1.6021), (.037, 1.6033)],
        joints={"Hips": (0, .02, .965), "Spine": (0, .02, 1.06), "Chest": (0, .025, 1.19), "UpperChest": (0, .04, 1.33), "Neck": (0, .03, 1.505), "Head": (.004, -.015, 1.60)},
        limbs={"Left": dict(Shoulder=(.035, .045, 1.45), UpperArm=(.185, .055, 1.45), LowerArm=(.248, .055, 1.19), Hand=(.226, -.058, .915), HandTip=(.200, -.105, .78),
                            UpperLeg=(.095, .02, .925), LowerLeg=(.130, .035, .50), Foot=(.132, .080, .095), Toes=(.150, -.085, .03), ToeTip=(.162, -.155, .03)),
               "Right": dict(Shoulder=(-.035, .045, 1.45), UpperArm=(-.185, .055, 1.45), LowerArm=(-.248, .055, 1.19), Hand=(-.226, -.058, .915), HandTip=(-.200, -.105, .78),
                             UpperLeg=(-.095, .02, .925), LowerLeg=(-.130, .035, .50), Foot=(-.132, .080, .095), Toes=(-.158, -.085, .03), ToeTip=(-.176, -.155, .03))}),
}
ACTOR = ACTORS[WHO]
_rig = open(os.path.join(argv[0], "Tools/Blender/train_gareth.py")).read()
exec(compile(_rig[:_rig.index("# ----------------------------------------------------------------------------- phone")], "train_gareth.py", "exec"))
T = json.load(open(A + "Intro/OfficeScene.json"))
FIRST = 16
LINES = T["lines"]
def S(n): return LINES[n - FIRST]["start"]
def Z(n): return LINES[n - FIRST]["end"]


def track(keys):
    """Eased curve through (time, duration, target) keys: hold, then move over the given time."""
    def at(t):
        v = np.array(keys[0][2], float)
        for start, dur, target in keys[1:]:
            v = v + (np.array(target, float) - v) * smooth((t - start) / dur)
        return v
    return at


# ----------------------------------------------------------------------------- a notebook, in Peter's left hand
def notebook():
    wrist = Vector(SIDES["Left"]["Hand"])
    B = LHAND_REST                                            # X out of the palm, Y towards the fingertips
    pts = np.array([v.co for v in body.data.vertices if v.co.x > .14 and .77 < v.co.z < .90 and v.co.y < -.03])
    local = (pts - np.array(wrist)) @ np.array(B)
    palm = float(np.percentile(local[(local[:, 1] > .04) & (local[:, 1] < .10)][:, 0], 80))
    o = Vector((palm + .009, .085, float(np.median(local[:, 2]))))
    for name, w, l, t0, t1 in (("Note_Cover", .148, .212, -.0075, .0075), ("Note_Pages", .1485, .206, -.0055, .0055)):
        w0 = .001 if name == "Note_Pages" else 0
        v = [wrist + B @ (o + Vector((h, b * l / 2 + .03, a * w / 2 + w0))) for h in (t0, t1) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        me = bpy.data.meshes.new(name)
        me.from_pydata(v, [], [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
        b2 = bmesh.new()
        b2.from_mesh(me)
        bmesh.ops.recalc_face_normals(b2, faces=b2.faces)
        if name == "Note_Cover":
            bmesh.ops.bevel(b2, geom=b2.edges[:], offset=.0025, segments=2, affect="EDGES")
        b2.to_mesh(me)
        b2.free()
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        ob.parent = rig
        ob.vertex_groups.new(name="LeftHand").add(list(range(len(me.vertices))), 1, "REPLACE")
        ob.modifiers.new("Armature", "ARMATURE").object = rig


# ----------------------------------------------------------------------------- the performance
# gaze: yaw (+ to his left), pitch (+ down), tilt of the head, all from where his body will end up facing.
# right, left: how far each hand is from hanging (0) to its gesture (1). weight: which leg he stands on (+ left).
N = int(round(T["length"] * FPS)) + 1
if WHO == "Josiah":                                           # at the window first; he turns round as he asks about the door
    TURN = 104
    gaze = track([(0, 0, (4, 5, 0)), (S(16) + .9, .7, (-24, 2, 2)), (S(17) + 1.2, .5, (-6, 1, 0)), (S(18) - .1, .5, (6, 1, 0)), (S(19) + 2.6, .5, (20, 6, -1)),
                  (S(19) + 3.6, .5, (7, 1, 1)), (S(20) + .7, .4, (5, 9, 0)), (S(21) + 1.2, .6, (26, 3, -2)), (S(21) + 3.4, .7, (7, 0, 1)), (S(21) + 6.7, .6, (30, 6, -2)),
                  (S(22) - .2, .6, (7, 1, 0)), (S(23) + 1.0, .6, (14, 7, 0)), (S(23) + 1.9, .5, (6, -1, 1)), (S(24) + .8, .6, (9, 3, 0)), (S(25) + 1.0, .6, (7, 0, 0)),
                  (S(25) + 2.3, .5, (-20, 2, 3)), (S(25) + 3.4, .45, (7, 4, 1)), (S(27) - .1, .4, (7, 1, 0)), (S(27) + 1.9, .5, (7, 6, 1)), (S(28) + .7, .6, (24, 3, -2)),
                  (S(29) + .1, .6, (7, 1, 2)), (Z(29) + .9, .9, (60, 3, 0))])
    right = track([(0, 0, (0,)), (S(19) + .1, .7, (.8,)), (S(19) + 3.3, .5, (1,)), (S(20), .8, (0,)), (S(21) + 2.6, .6, (.9,)), (S(21) + 7.0, .5, (1.05,)), (S(22) - .3, .9, (0,)),
                   (S(25) + 2.1, .6, (.75,)), (Z(25) + .1, .8, (0,)), (S(27) + 1.3, .45, (.9,)), (Z(27) - .2, .8, (0,))])
    left = track([(0, 0, (0,)), (S(21) + 4.6, .7, (.7,)), (S(22) - .2, .9, (0,)), (S(23) + .1, .6, (.6,)), (S(23) + 1.7, .8, (0,))])
    weight = track([(0, 0, (.8,)), (S(17) + .7, .8, (0,)), (S(19) - .3, 1.2, (-.8,)), (S(21) - .2, 1.2, (.5,)), (S(23), 1.4, (-.7,)), (S(25) + 2.0, 1.2, (.7,)), (S(27), 1.3, (-.5,)), (Z(29) + .8, 1.4, (.6,))])
    lean = track([(0, 0, (0,)), (S(19), 1.0, (2.5,)), (S(20), 1.0, (.5,)), (S(21) + 3, 1.2, (3,)), (S(22), 1.0, (0,)), (S(25) + 2.4, .9, (5,)), (S(26), 1.2, (1,)), (S(27), .8, (3,)), (S(28), 1, (0,))])
    STEPS = [("Right", S(17) + .55, 62), ("Left", S(17) + .95, 38), ("Right", S(17) + 1.45, 0), ("Left", S(17) + 1.95, 0)]
    turn = track([(0, 0, (TURN,)), (S(17) + .50, 1.75, (0,))])
    SPEAKER = "JOSIAH"
else:
    TURN = 0
    gaze = track([(0, 0, (-10, 2, 0)), (S(17) + 1.3, .35, (-38, 4, -2)), (S(18) - .2, .4, (-10, 1, 0)), (S(19) + 1.5, .6, (-10, 5, 0)), (S(19) + 3.2, .5, (-9, 0, 1)),
                  (S(20), .4, (-10, 2, 3)), (S(21) + 1.5, .8, (-9, 1, 0)), (S(21) + 6.2, .8, (4, 12, 0)), (S(22) + .2, .5, (-6, 14, 0)), (S(22) + 1.4, .5, (-10, -1, 3)),
                  (S(23) + 1.3, .6, (-10, 2, 0)), (S(24) + .1, .5, (8, 3, 0)), (S(24) + 1.9, .5, (-10, 1, -2)), (S(25) + 2.0, .6, (-10, 0, 0)), (Z(25) - .3, .5, (-34, 3, -2)),
                  (S(26) - .3, .5, (-10, 1, 1)), (S(27) + 1.3, .6, (-8, 12, 0)), (S(27) + 3.2, .5, (-10, 1, 0)), (S(28), .5, (-10, 1, 4)), (S(29) + .9, .7, (-10, 5, 1)), (Z(29) + .5, .5, (-10, 0, 0))])
    right = track([(0, 0, (0,)), (S(18) + .7, .6, (.55,)), (S(19) - .1, .8, (0,)), (S(22) + 1.4, .6, (.8,)), (Z(22) + .1, .8, (0,)), (S(24) + 1.5, .6, (.6,)), (Z(24), .8, (0,)), (S(28) + .1, .6, (.6,)), (Z(28) + .1, .9, (0,))])
    left = track([(0, 0, (1,)), (S(22) + .1, .5, (1.18,)), (S(22) + 1.6, .8, (1,)), (S(27) + 1.2, .6, (1.15,)), (S(28), .8, (1,))])
    weight = track([(0, 0, (-.6,)), (S(18), 1.2, (.6,)), (S(20) - .2, 1.2, (-.5,)), (S(22) - .3, 1.3, (.7,)), (S(24), 1.4, (-.6,)), (S(26) - .4, 1.3, (.4,)), (S(28), 1.2, (-.6,))])
    lean = track([(0, 0, (1,)), (S(18) + .5, .8, (4,)), (S(19), 1.0, (1,)), (S(24), .9, (3,)), (S(25), 1.2, (1,)), (S(26), .8, (4,)), (S(27), 1.2, (2,))])
    STEPS = []
    turn = track([(0, 0, (0,))])
    SPEAKER = "PETER"
    notebook()

rng = np.random.default_rng(16 if WHO == "Josiah" else 7)
wander = [(rng.uniform(.10, .42), rng.uniform(0, 7), rng.uniform(-1, 1)) for _ in range(15)]
def drift(t, k): return sum(a * math.sin(6.283 * f * t + p) for f, p, a in wander[k * 3:k * 3 + 3])


def slerp(a, b, k): return a.to_quaternion().slerp(b.to_quaternion(), k).to_matrix()


def foot(side, t):
    """Planted where it last stood; while it moves, lifted a little and turning."""
    leg, yaw, up = LEG[side], TURN, 0.0
    for who, at, to in STEPS:
        if who == side and t > at:
            k = smooth((t - at) / .48)
            up = max(up if t < at + .48 else 0, .045 * math.sin(math.pi * min(1, (t - at) / .48)))
            yaw = yaw + (to - yaw) * k
    R = Rz(yaw)
    toe = Rx(0)
    return R @ leg["ankle"] + Vector((0, 0, up)), R @ Rx(-.0 + up * 250), R @ toe


def pose_at(t):
    p = Pose()
    yaw, pitch, tilt = gaze(t)
    y0, w_, f = float(turn(t)[0]), float(weight(t)[0]), float(lean(t)[0])
    br = math.sin(6.283 * t / (4.1 if WHO == "Josiah" else 3.6))
    speak = 0.0
    for l in LINES:
        if l["speaker"] == SPEAKER and l["start"] - .1 < t < l["end"]:
            u = t - l["start"]
            speak = min(1, u + .1, (l["end"] - t) * 3) * (math.sin(u * 6.1) + .6 * math.sin(u * 9.7 + 1))
    R0 = Rz(y0)
    p.hips = R0 @ Vector((.030 * w_ + .004 * drift(t, 3), .004 * drift(t, 4), -.014 - .003 * abs(w_)))
    p.extra["Hips"] = R0 @ Ry(-2.2 * w_) @ Rz(3 * w_)
    p.extra["Spine"] = Rx(f * .45) @ Ry(1.3 * w_) @ Rz(-1.2 * w_)
    p.extra["Chest"] = Rx(f * .3 + .45 * br) @ Ry(1.0 * w_) @ Rz(yaw * .08 - 1.0 * w_)
    p.extra["UpperChest"] = Rx(f * .2 + .4 * br) @ Rz(yaw * .08)
    yaw += 1.3 * drift(t, 0)
    pitch += .9 * drift(t, 1) + 1.7 * speak
    tilt += .9 * drift(t, 2)
    p.absolute["Neck"] = R0 @ Rz(yaw * .45) @ Rx(pitch * .4) @ Ry(-tilt * .4)
    p.absolute["Head"] = R0 @ Rz(yaw) @ Rx(pitch) @ Ry(-tilt)
    for side in LEG:
        p.feet[side] = foot(side, t)
    # arms: hanging from the chest, or raised in front of it. The gesture moves with the words.
    world, _ = solve(clone(p))
    chest = world["UpperChest"] @ REST["UpperChest"].inverted()
    C = chest.to_3x3()
    for side, k, s_ in (("Right", float(right(t)[0]), -1), ("Left", float(left(t)[0]), 1)):
        hand, elbow = HEAD[side + "Hand"], HEAD[side + "LowerArm"]
        rest = chest @ (hand + Vector((s_ * .004, .012 * drift(t, 3), .004)))
        beat = Vector((s_ * .010, -.012, .020)) * speak * min(1, k)
        if WHO == "Peter" and side == "Left":                 # the notebook, held against his front
            to = chest @ Vector((.150, -.225, 1.075 + .05 * (k - 1)))
            Q = C @ left_hand(Vector((-.86, -.22, .42)), (-.12, 1, .10))
            pole = C @ Vector((1.0, .55, -.6))
        else:
            to = chest @ Vector((s_ * .215, -.285, 1.085 + .03 * max(0, k - .9) * 10)) + C @ beat
            make = right_hand if s_ < 0 else left_hand
            Q = C @ make(Vector((-s_ * .28, -.92, .20)), (-s_ * .80, -.05, .62))
            pole = C @ Vector((s_ * .55, .9, -.55))
        q = max(0.0, min(1.2, k))
        arc = Vector((s_ * .035, -.05, 0)) * math.sin(math.pi * min(1, q))
        at_rest_pole = C @ ((elbow - (HEAD[side + "UpperArm"] + hand) * .5).normalized())
        p.hands[side] = (rest.lerp(to, q) + C @ arc, at_rest_pole.lerp(pole.normalized(), min(1, q)))
        p.absolute[side + "Hand"] = slerp(C, Q, min(1, q))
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
key(frames, "Talk", False)

F_ = np.array([f.vertices[:] for f in body.data.polygons])
for at in (2.0, S(17) + 1.2, S(21) + 7.5, S(22) + 2, S(27) + 2):     # nothing should be stretched
    bpy.context.scene.frame_set(int(at * FPS) + 1)
    posed = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    Q = np.array([v.co for v in posed.vertices])
    longest = np.linalg.norm(Q[F_] - Q[np.roll(F_, 1, 1)], axis=2).max(1)
    print("at", round(at, 1), "longest edge", round(float(longest.max()), 3), "near", Q[F_[longest.argmax()]].mean(0).round(2))
    assert longest.max() < .2, "the mesh is torn"
if BLEND:
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)
out = A + f"Characters/{WHO}/{WHO}.fbx"
bpy.ops.export_scene.fbx(
    filepath=out, use_selection=False, object_types={"ARMATURE", "MESH"}, add_leaf_bones=False,
    bake_anim=True, bake_anim_use_all_actions=True, bake_anim_use_nla_strips=False,
    bake_anim_force_startend_keying=True, bake_anim_simplify_factor=0.2, bake_anim_step=1.0,
    primary_bone_axis="Y", secondary_bone_axis="X", mesh_smooth_type="FACE", use_tspace=False,
    apply_scale_options="FBX_SCALE_NONE", axis_forward="-Z", axis_up="Y", path_mode="STRIP",
    embed_textures=False, use_armature_deform_only=False)
print("wrote", out, os.path.getsize(out) // 1024, "KB")
