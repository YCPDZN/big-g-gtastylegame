"""
Builds the Citizens' bodies from the Gareth, Josiah and Peter models.

    pip install bpy numpy
    python Tools/Blender/citizens.py <project root> [Gareth|Josiah|Peter ...] [--preview <folder>]

The story models are 70,000 triangles each and only know how to make a phone call. A street full of
Citizens needs less of the first and much more of the second, so each body becomes
Characters/Citizens/<Body>Citizen.fbx: the same face and clothes at two levels of detail, mouth shut,
phone and notebook left out, with the clips below baked for its own skeleton. bigg_moves.py supplies
the gait model, so their feet plant like Big G's. The story models are only read.

Another body (the women, when they come) is another line in BODIES, provided it has the same 22 bones.
"""
import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

BODIES = {"Gareth": "Gareth/GarethTrain.fbx", "Josiah": "Josiah/Josiah.fbx", "Peter": "Peter/Peter.fbx"}
DETAIL = (("_LOD0", 18000), ("_LOD1", 4500))

args = sys.argv[1:]
ROOT = os.path.abspath(args[0] if args else os.getcwd())
PREVIEW = args[args.index("--preview") + 1] if "--preview" in args else None
NAMES = [a for a in args[1:] if a in BODIES] or list(BODIES)
if len(NAMES) > 1:  # bigg_moves.py reads one skeleton as it loads, so each body gets its own run
    import subprocess
    runs = [subprocess.Popen([sys.executable, __file__, ROOT, n] + (["--preview", PREVIEW] if PREVIEW else [])) for n in NAMES]
    sys.exit(max(r.wait() for r in runs))
NAME = NAMES[0]
os.environ["BIGG_RIG"] = os.path.join(ROOT, "Assets/_BigG/Characters", BODIES[NAME])
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import bigg_moves as m  # noqa: E402
from bigg_moves import ARM, HEAD, HIP_Y, LEG, Pose, Rx, Ry, Rz, mix, smooth, solve, stand  # noqa: E402

TAU = 2 * math.pi


# ----------------------------------------------------------------------------- poses

def at(side, x, ahead, z):
    """A wrist position: x out from the middle of the body, ahead of the hips, z above the ground."""
    return Vector((ARM[side]["s"] * x, HIP_Y - ahead, z))


def elbow_down(side, out=.5, back=.35):
    return Vector((ARM[side]["s"] * out, back, -1))


def idle(t, shift=1.0):
    """Weight drifting from foot to foot, breathing, a look around."""
    p = stand(crouch=.012, width=.115)
    sway, breath = math.sin(TAU * t) * shift, math.sin(TAU * t * 2)
    p.hips += Vector((.022 * sway, 0, -.003 * abs(sway)))
    p.extra["Hips"] = Ry(1.8 * sway)
    p.extra["Spine"] = Ry(-1.6 * sway) @ Rx(.5 * breath)
    p.extra["Chest"] = Rx(-1.1 * breath)
    p.absolute["Head"] = Rx(-1) @ Rz(9 * math.sin(TAU * t + .8) * shift)
    for side, arm in ARM.items():
        s = arm["s"]
        p.extra[arm["up"]] = Rx(-3 - .8 * breath) @ Ry(-s * (7 + .8 * breath))
        p.extra[arm["lo"]] = Rx(-13)
    return p


def talk(t):
    """One hand making the point, the other joining in."""
    p = idle(t, .6)
    a, b = math.sin(TAU * t * 2), math.sin(TAU * t * 3 + 1)
    p.hands["Right"] = (at("Right", .20 + .05 * a, .34 + .05 * b, 1.13 + .06 * a), elbow_down("Right"))
    p.hands["Left"] = (at("Left", .17 - .03 * b, .27 + .03 * a, 1.02 + .03 * b), elbow_down("Left"))
    p.extra["RightHand"], p.extra["LeftHand"] = Rx(-10 + 14 * b) @ Rz(12 * a), Rx(-6 + 8 * a)
    p.absolute["Head"] = Rx(3 * a) @ Rz(6 * b)
    return p


def phone(t):
    p = idle(t)
    p.hands["Right"] = (at("Right", .135, .055, 1.475), Vector((-.75, -.9, -1)))
    p.extra["RightHand"] = Rx(12) @ Rz(-10)
    p.absolute["Head"] = Ry(-7) @ Rx(3 + 2 * math.sin(TAU * t * 2)) @ Rz(6 * math.sin(TAU * t))
    return p


def wave(t):
    p = idle(0)
    a = math.sin(TAU * t * 3)
    p.hands["Right"] = (at("Right", .40 + .09 * a, .10, 1.70), Vector((-1, .1, -.7)))
    p.extra["RightHand"] = Ry(-14 * a)
    p.extra["Chest"] = Ry(2.5)
    return p


def shake(t):
    """Shaking hands: someone else's right hand is expected in the middle."""
    p = idle(0)
    a = math.sin(TAU * t * 3)
    p.hands["Right"] = (at("Right", .03, .47, 1.08 + .035 * a), elbow_down("Right", .4, .5))
    p.extra["RightHand"] = Ry(35)
    p.extra["Spine"], p.extra["Chest"] = Rx(4), Rz(7)
    return p


def cheer(t):
    hop = abs(math.sin(TAU * t * 2))
    p = stand(crouch=.05 - .05 * hop, width=.15)
    for side in ARM:
        p.hands[side] = (at(side, .27, .06, 1.80 + .10 * hop), Vector((ARM[side]["s"], .1, -.5)))
    p.absolute["Head"] = Rx(-12)
    p.extra["Chest"] = Rx(-6)
    return p


def dance(t):
    """Step, step, and the shoulders in it. Not good. Committed."""
    a, bounce = math.sin(TAU * t), abs(math.sin(TAU * t * 2))
    p = stand(crouch=.05 + .045 * bounce, width=.16)
    p.hips += Vector((.075 * a, 0, 0))
    p.extra["Hips"] = Ry(5 * a) @ Rz(12 * a)
    p.extra["Spine"], p.extra["Chest"] = Ry(-6 * a) @ Rx(5), Rz(-20 * a)
    p.absolute["Head"] = Rx(6 * bounce) @ Ry(5 * a)
    for side, arm in ARM.items():
        s = arm["s"]
        p.hands[side] = (at(side, .24 + .04 * s * a, .27 + .10 * s * a, 1.18 + .13 * s * math.sin(TAU * t * 2)), Vector((s, .3, -.6)))
    return p


def guard(t=0.0, twist=0.0, lean=0.0, drop=0.0, left=None, right=None, head=0.0):
    """Hands up, left foot forward. The punches move out from this and back to it."""
    b = math.sin(TAU * t)
    p = stand(crouch=.075 + .012 * b + drop, width=.13, feet_ahead=(.20, -.20))
    p.extra["Hips"] = Rz(-16 + twist * .4) @ Rx(3 + lean * .3)
    p.extra["Spine"], p.extra["Chest"] = Rx(5 + lean * .4) @ Rz(twist * .3), Rx(4 + lean * .3) @ Rz(twist * .3)
    p.absolute["Head"] = Rx(6 + head)
    up = .012 * b - drop
    p.hands["Left"] = (left or at("Left", .10, .38, 1.42 + up), elbow_down("Left", .35, .1))
    p.hands["Right"] = (right or at("Right", .11, .25, 1.40 + up), elbow_down("Right", .35, .1))
    p.extra["LeftHand"] = p.extra["RightHand"] = Rx(-14)
    return p


def cower(t):
    """Arms over the head and very sorry."""
    a = math.sin(TAU * t * 5)
    p = stand(crouch=.20, width=.13, feet_ahead=(.10, -.10), lean=30)
    p.hips.y += .06
    p.absolute["Head"] = Rx(32) @ Rz(2 * a)
    for side in ARM:
        p.hands[side] = (at(side, .12, .42 + .008 * a, 1.42 + .01 * a), Vector((ARM[side]["s"] * .7, -.7, -.7)))
    return p


def bent(hip_z, back, tilt, thigh, knee, spine=0.0, arms=(-20, 25, -25), head=0.0, feet=None):
    """Off their feet: the hips anywhere, tilted back, and the legs simply hanging from them."""
    p = Pose()
    p.hips = Vector((0, back, hip_z - HEAD["Hips"].z))
    p.extra["Hips"] = Rx(-tilt)
    p.extra["Spine"] = p.extra["Chest"] = Rx(spine * .5)
    p.extra["Head"] = Rx(head)
    for (side, leg), more in zip(LEG.items(), (0, 9)):
        s = leg["s"]
        p.extra[leg["up"]] = Rx(-thigh - more) @ Ry(-s * 5)
        p.extra[leg["lo"]] = Rx(knee + more * 1.6)
        p.extra[leg["ft"]] = Rx(22)
        if feet:  # planted, this far ahead of where they would stand
            ahead = feet[0 if s > 0 else 1]
            out = Rz(-5 * s)
            p.feet[side] = (Vector((s * .13, HIP_Y - ahead, leg["ankle"].z)), out, out)
    swing, out, elbow = arms
    for side, arm in ARM.items():
        s = arm["s"]
        p.extra[arm["up"]] = Rx(swing) @ Ry(-s * out)
        p.extra[arm["lo"]] = Rx(elbow)
    return p


FLAT = dict(hip_z=.118, back=.50, tilt=90, thigh=3, knee=5, spine=1, arms=(4, 34, -14), head=3)


# ----------------------------------------------------------------------------- clips

def through(keys, frames):
    """Eases through (time 0-1, pose) keys."""
    solved = [(t, solve(p)[0]) for t, p in keys]
    out = []
    for i in range(frames):
        t = i / (frames - 1)
        k = next((j for j in range(len(solved) - 1) if t <= solved[j + 1][0]), len(solved) - 2)
        (ta, a), (tb, b) = solved[k], solved[k + 1]
        out.append(mix(a, b, smooth((t - ta) / (tb - ta))))
    return out


def loop(pose, frames):
    return [solve(pose((i % frames) / frames))[0] for i in range(frames + 1)]


def eased(pose, frames, blend):
    """A gesture that starts and ends standing."""
    rest = solve(idle(0))[0]
    out = []
    for i in range(frames):
        t = i / (frames - 1)
        out.append(mix(rest, solve(pose(t))[0], min(smooth(t / blend), smooth((1 - t) / blend))))
    return out


def build():
    clips = {"Idle": loop(idle, 120), "Walk": m.bake_gait(m.WALK), "Run": m.bake_gait(m.RUN), "Sprint": m.bake_gait(m.SPRINT)}
    clips["Talk"], clips["Phone"], clips["Dance"] = loop(talk, 120), loop(phone, 120), loop(dance, 32)
    clips["Guard"], clips["Cower"] = loop(guard, 30), loop(cower, 40)
    clips["Wave"], clips["Shake"], clips["Cheer"] = eased(wave, 54, .2), eased(shake, 54, .22), eased(cheer, 54, .15)

    jab = guard(twist=-14, lean=6, left=at("Left", .01, .66, 1.47))
    clips["Jab"] = through([(0, guard()), (.25, guard(twist=8, left=at("Left", .12, .30, 1.40))), (.5, jab), (.6, jab), (1, guard())], 15)
    cross = guard(twist=48, lean=9, right=at("Right", -.03, .70, 1.47))
    clips["Cross"] = through([(0, guard()), (.28, guard(twist=-14, right=at("Right", .16, .14, 1.36))), (.52, cross), (.62, cross), (1, guard())], 19)
    hook = guard(twist=-52, lean=4, left=at("Left", -.06, .46, 1.50))
    clips["Hook"] = through([(0, guard()), (.3, guard(twist=26, left=at("Left", .36, .28, 1.40))), (.55, hook), (.65, hook), (1, guard())], 21)
    clips["Hit"] = through([(0, guard()), (.25, guard(twist=22, lean=-26, drop=.03, head=-22)), (1, guard())], 15)

    flat = bent(**FLAT)
    clips["Knockdown"] = through([
        (0, guard(lean=-10, head=-14)), (.22, bent(.86, .14, 22, 28, 34, spine=8, arms=(-52, 42, -24), head=-12)),
        (.5, bent(.36, .44, 58, 52, 62, spine=20, arms=(-40, 52, -30), head=18)), (.64, bent(.13, .50, 84, 22, 26, spine=6, arms=(-8, 46, -20), head=-6)),
        (.78, bent(.14, .50, 87, 12, 16, spine=6, arms=(0, 38, -16), head=8)), (1, flat)], 34)
    clips["GetUp"] = through([
        (0, flat), (.16, bent(.12, .50, 82, 30, 45, spine=10, arms=(10, 34, -14), head=12, feet=(.18, .06))),
        (.34, bent(.13, .48, 40, 62, 84, spine=34, arms=(34, 26, -18), head=10, feet=(.10, -.04))),
        (.56, bent(.36, .24, 0, 98, 118, spine=40, arms=(-34, 14, -20), head=-8, feet=(.09, -.10))),
        (.76, stand(crouch=.32, width=.14, feet_ahead=(.09, -.10), lean=30)), (1, idle(0))], 48)
    return clips


# ----------------------------------------------------------------------------- the body

def bodies():
    """The two levels of detail, from the closed-mouth shape."""
    source = bpy.data.objects[NAME]
    for o in list(bpy.data.objects):
        if o.type == "MESH" and o is not source:
            bpy.data.objects.remove(o)
    if source.data.shape_keys:
        source.shape_key_clear()  # what is left is the Basis: mouth closed
    made = []
    for suffix, triangles in DETAIL:
        obj = source.copy()
        obj.data = source.data.copy()
        obj.name = obj.data.name = NAME + "Citizen" + suffix
        bpy.context.collection.objects.link(obj)
        fewer = obj.modifiers.new("Fewer", "DECIMATE")
        obj.data.calc_loop_triangles()
        fewer.ratio = triangles / len(obj.data.loop_triangles)
        fewer.use_collapse_triangulate = True
        obj.modifiers.move(len(obj.modifiers) - 1, 0)  # before the skeleton
        with bpy.context.temp_override(object=obj, active_object=obj, selected_objects=[obj]):
            bpy.ops.object.modifier_apply(modifier="Fewer")
            bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
            bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)
        for p in obj.data.polygons:
            p.use_smooth = True
        made.append(obj)
        print(f"{obj.name}: {len(obj.data.polygons)} triangles")
    bpy.data.objects.remove(source)
    return made


meshes = bodies()
for act in list(bpy.data.actions):
    bpy.data.actions.remove(act)
clips = build()
made = {name: m.key(frames, name, False) for name, frames in clips.items()}
print(NAME, {n: len(f) for n, f in clips.items()})

if PREVIEW:
    os.makedirs(PREVIEW, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(PREVIEW, NAME + ".blend"))
m.rig.animation_data.action = made["Idle"]
m.rig.name = "Citizen_Rig"
bpy.ops.export_scene.fbx(
    filepath=os.path.join(ROOT, "Assets/_BigG/Characters/Citizens", NAME + "Citizen.fbx"), use_selection=False, object_types={"ARMATURE", "MESH"},
    add_leaf_bones=False, bake_anim=True, bake_anim_use_all_actions=True, bake_anim_use_nla_strips=False,
    bake_anim_force_startend_keying=True, bake_anim_simplify_factor=0.0, bake_anim_step=1.0,
    primary_bone_axis="Y", secondary_bone_axis="X", mesh_smooth_type="FACE", use_tspace=False,
    apply_scale_options="FBX_SCALE_NONE", axis_forward="-Z", axis_up="Y", path_mode="STRIP", embed_textures=False, use_armature_deform_only=False)
