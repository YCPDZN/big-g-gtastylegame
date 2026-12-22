"""
Re-authors Big G's locomotion on his existing 22-bone rig and writes BigG.fbx back out.

    blender -b -P Tools/Blender/bigg_moves.py -- <project root> [--preview <folder>]

Every clip is built from a small gait model rather than hand keys:
  * each foot follows a ground track (plant, roll from heel to toe, lift, swing) and the legs
    reach it with two-bone IK, so the planted foot moves back at exactly the speed the game
    moves Big G (Walk 1.5 m/s, Run 4.8 m/s, Sprint 7.0 m/s): no sliding, no crossing feet;
  * the pelvis bobs, rolls and twists with the steps, the chest counter-twists, the arms swing
    against the legs and the head stays level;
  * where a leg could not reach its foot the hips drop just enough, so knees never snap straight.
The original Idle is kept untouched. Walk and Run are replaced; Sprint, Jump, Fall, Land and
Drive are new. In every walking clip the left foot lands at frame 0 and the right half way,
which Footsteps.cs relies on.
"""
import math
import os
import sys

import bpy
from mathutils import Matrix, Quaternion, Vector

FPS = 30
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ROOT = argv[0] if argv else os.getcwd()
PREVIEW = argv[argv.index("--preview") + 1] if "--preview" in argv else None
FBX = os.environ.get("BIGG_RIG") or os.path.join(ROOT, "Assets/_BigG/Characters/BigG/BigG.fbx")  # citizens.py borrows all this for other bodies

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=FBX)
rig = next(o for o in bpy.data.objects if o.type == "ARMATURE")
body = next(o for o in bpy.data.objects if o.type == "MESH")
bones = rig.data.bones
REST = {b.name: b.matrix_local.copy() for b in bones}
HEAD = {n: m.to_translation() for n, m in REST.items()}
ROT = {n: m.to_3x3() for n, m in REST.items()}
PARENT = {b.name: (b.parent.name if b.parent else None) for b in bones}
ORDER = [b.name for b in bones]  # parents come first in Blender's list


def Rx(deg): return Matrix.Rotation(math.radians(deg), 3, "X")
def Ry(deg): return Matrix.Rotation(math.radians(deg), 3, "Y")
def Rz(deg): return Matrix.Rotation(math.radians(deg), 3, "Z")
I3 = Matrix.Identity(3)

# Armature space: +X is Big G's left, -Y is forward, +Z is up.
FWD = Vector((0, -1, 0))


def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def hermite(p0, p1, m0, m1, s):
    s2, s3 = s * s, s * s * s
    return (2 * s3 - 3 * s2 + 1) * p0 + (s3 - 2 * s2 + s) * m0 + (-2 * s3 + 3 * s2) * p1 + (s3 - s2) * m1


def frame(v, hinge):
    """Orthonormal basis with the bone along Y and the hinge as X."""
    y = v.normalized()
    x = (hinge - y * hinge.dot(y)).normalized()
    z = x.cross(y)
    return Matrix((x, y, z)).transposed()


LEG = {}
for side, s in (("Left", 1), ("Right", -1)):
    up, lo, ft, toe = (side + n for n in ("UpperLeg", "LowerLeg", "Foot", "Toes"))
    ankle = HEAD[ft]
    ball = Vector((HEAD[toe].x, HEAD[toe].y, 0.0))
    heel = Vector((ankle.x, ankle.y + 0.065, 0.0))
    LEG[side] = dict(up=up, lo=lo, ft=ft, toe=toe, s=s, ankle=ankle, ball=ball, heel=heel,
                     l1=(HEAD[lo] - HEAD[up]).length, l2=(HEAD[ft] - HEAD[lo]).length)
ARM = {}
for side, s in (("Left", 1), ("Right", -1)):
    up, lo, hand = (side + n for n in ("UpperArm", "LowerArm", "Hand"))
    ARM[side] = dict(up=up, lo=lo, hand=hand, sh=side + "Shoulder", s=s,
                     l1=(HEAD[lo] - HEAD[up]).length, l2=(HEAD[hand] - HEAD[lo]).length)
HIP_Y = HEAD["Hips"].y


def two_bone(h, target, l1, l2, pole):
    """Returns (knee, reach overflow). The joint bends towards pole."""
    d_vec = target - h
    d = d_vec.length
    over = max(0.0, d - (l1 + l2 - 0.004))
    d = min(max(d, abs(l1 - l2) + 1e-3), l1 + l2 - 0.004)
    a = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
    hgt = math.sqrt(max(0.0, l1 * l1 - a * a))
    dirn = d_vec.normalized()
    p = (pole - dirn * pole.dot(dirn)).normalized()
    return h + dirn * a + p * hgt, over, p


class Pose:
    """One frame, described in armature space. Unset values mean 'as at rest'."""

    def __init__(self):
        self.hips = Vector((0, 0, 0))  # offset of the hips from rest
        self.extra = {}                # bone -> rotation in rest axes, relative to its parent
        self.absolute = {}             # bone -> rotation in armature space, ignoring parents
        self.feet = {}                 # side -> (ankle position, foot rotation, toe rotation)
        self.hands = {}                # side -> (wrist position, pole)


def solve(pose):
    """Turns a Pose into armature-space matrices for every bone, plus how far a leg fell short."""
    D, P = {}, {}
    short = 0.0
    for n in ORDER:
        par = PARENT[n]
        if par is None:
            D[n] = pose.extra.get(n, I3)
            P[n] = HEAD[n] + pose.hips
        else:
            P[n] = P[par] + D[par] @ (HEAD[n] - HEAD[par])
            D[n] = pose.absolute[n] if n in pose.absolute else D[par] @ pose.extra.get(n, I3)
        for side, leg in LEG.items():
            if n == leg["up"] and side in pose.feet:
                ankle, foot_rot, toe_rot = pose.feet[side]
                pole = (D["Hips"] @ FWD) * 1.0 + Vector((0.12 * leg["s"], 0, 0))
                knee, over, p = two_bone(P[n], ankle, leg["l1"], leg["l2"], pole)
                short = max(short, over)
                hinge = p.cross(knee - P[n])
                v1r, v2r = HEAD[leg["lo"]] - HEAD[n], HEAD[leg["ft"]] - HEAD[leg["lo"]]
                hr = Vector((1, 0, 0))
                D[n] = frame(knee - P[n], hinge) @ frame(v1r, hr).inverted()
                pose.absolute[leg["lo"]] = frame(ankle - knee, hinge) @ frame(v2r, hr).inverted()
                pose.absolute[leg["ft"]] = foot_rot
                pose.absolute[leg["toe"]] = toe_rot
        for side, arm in ARM.items():
            if n == arm["up"] and side in pose.hands:
                wrist, pole = pose.hands[side]
                elbow, over, p = two_bone(P[n], wrist, arm["l1"], arm["l2"], pole)
                hinge = -p.cross(elbow - P[n])
                v1r, v2r = HEAD[arm["lo"]] - HEAD[n], HEAD[arm["hand"]] - HEAD[arm["lo"]]
                hr = Vector((1, 0, 0))
                D[n] = frame(elbow - P[n], hinge) @ frame(v1r, hr).inverted()
                pose.absolute[arm["lo"]] = frame(wrist - elbow, hinge) @ frame(v2r, hr).inverted()
    world = {n: Matrix.Translation(P[n]) @ (D[n] @ ROT[n]).to_4x4() for n in ORDER}
    return world, short


def key(action_frames, name, loop):
    """Writes armature-space matrices as an action of local (basis) transforms."""
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    rig.animation_data_create()
    rig.animation_data.action = act
    if hasattr(act, "slots") and len(act.slots) and rig.animation_data.action_slot is None:
        rig.animation_data.action_slot = act.slots[0]
    pbs = rig.pose.bones
    previous = {}
    for f, world in enumerate(action_frames):
        for n in ORDER:
            par = PARENT[n]
            if par is None:
                basis = REST[n].inverted() @ world[n]
            else:
                basis = (REST[par].inverted() @ REST[n]).inverted() @ world[par].inverted() @ world[n]
            loc, q, _ = basis.decompose()
            if n in previous and previous[n].dot(q) < 0:
                q.negate()
            previous[n] = q
            pb = pbs[n]
            pb.rotation_mode = "QUATERNION"
            pb.rotation_quaternion = q
            pb.location = loc if par is None else Vector((0, 0, 0))
            pb.keyframe_insert("rotation_quaternion", frame=f + 1)
            pb.keyframe_insert("location", frame=f + 1)
    for fc in act.fcurves if hasattr(act, "fcurves") else []:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
    act.frame_range = (1, len(action_frames))
    return act


# ----------------------------------------------------------------------------- gait model

class Gait:
    def __init__(self, speed, frames, duty, width, lift, lift_peak, heel_strike, toe_off, land_ahead,
                 bob, bob_phase, yaw, roll, sway, lean, arm, arm_bias, elbow, elbow_swing, abduct, twist, crouch):
        self.__dict__.update(locals())
        self.T = frames / FPS


def foot_track(g, leg, phi):
    """Ankle position, foot pitch (deg, toes up +) and whether the foot is on the ground."""
    stride = g.speed * g.T
    f_land = g.land_ahead
    d = g.duty
    if phi < d:
        f = f_land - stride * phi
        lift = 0.0
        hs = g.heel_strike * (1 - smooth(phi / 0.1)) if g.heel_strike > 0 else 0.0
        to_start = d - 0.42 * d
        to = -g.toe_off * smooth((phi - to_start) / (d - to_start)) if phi > to_start else 0.0
        pitch = hs + to
        grounded = True
    else:
        s = (phi - d) / (1 - d)
        f_lift = f_land - stride * d
        m = -stride * (1 - d) * 0.8
        f = hermite(f_lift, f_land, m, m * 0.6, s)
        gamma = math.log(0.5) / math.log(g.lift_peak)
        lift = g.lift * math.sin(math.pi * (s ** gamma))
        # toes: from toe-off, flex down a little while the foot is behind, then up for the landing
        a = -g.toe_off
        b = g.heel_strike
        mid = -g.toe_off * 0.6 if g.lift > 0.2 else 4.0
        pitch = hermite(a, mid, 0, 0, s / 0.5) if s < 0.5 else hermite(mid, b, 0, 0, (s - 0.5) / 0.5)
        grounded = False
    # flat-foot anchor: ankle at (side*width, forward f)
    shift = Vector((leg["s"] * g.width - leg["ankle"].x, (HIP_Y - f) - leg["ankle"].y, 0))
    pivot = (leg["heel"] if pitch > 0 else leg["ball"]) + shift
    rot = Rx(-pitch)
    ankle = pivot + rot @ (leg["ankle"] + shift - pivot) + Vector((0, 0, lift))
    return ankle, pitch, grounded


def gait_pose(g, phi, hip_drop=0.0):
    pose = Pose()
    tau = 2 * math.pi
    c = math.cos(tau * phi)
    # pelvis
    bob = g.bob * math.cos(2 * tau * (phi - g.bob_phase))
    sway = g.sway * math.sin(tau * (phi - 0.05))
    pose.hips = Vector((sway, 0, bob - g.crouch - hip_drop))
    yaw = -g.yaw * c
    roll = -g.roll * math.sin(tau * (phi - 0.05))
    pose.extra["Hips"] = Rz(yaw) @ Ry(roll) @ Rx(g.lean * 0.35)
    # spine: lean forward, untwist the pelvis and twist the shoulders the other way
    pose.extra["Spine"] = Rx(g.lean * 0.3) @ Rz(-yaw * 0.6) @ Ry(-roll * 0.5)
    pose.extra["Chest"] = Rx(g.lean * 0.2) @ Rz(-yaw * 0.6 + g.twist * c * 0.5)
    pose.extra["UpperChest"] = Rx(g.lean * 0.15) @ Rz(g.twist * c * 0.5) @ Ry(-roll * 0.4)
    # head: keep the gaze level and forward whatever the body does
    pose.absolute["Neck"] = Rx(-g.lean * 0.25)
    pose.absolute["Head"] = Rx(-g.lean * 0.1 + 2.0 * math.cos(2 * tau * (phi - g.bob_phase)) * (g.bob / 0.03) * 0.3)
    # legs
    for side, leg in LEG.items():
        ph = (phi + (0.0 if side == "Left" else 0.5)) % 1.0
        ankle, pitch, grounded = foot_track(g, leg, ph)
        toe_in = Rz(-5 * leg["s"])
        foot = toe_in @ Rx(-pitch)
        toes = toe_in @ (Rx(-max(pitch, 0)) if grounded else Rx(-pitch - (12 if g.lift > 0.2 else 0)))
        pose.feet[side] = (ankle, foot, toes)
    # arms: opposite to the legs, lagging a touch
    for side, arm in ARM.items():
        s = arm["s"]
        swing = (-s) * (-g.arm * math.cos(tau * (phi - 0.04))) + g.arm_bias
        bend = g.elbow + g.elbow_swing * max(0.0, swing / max(g.arm, 1e-3))
        pose.extra[arm["sh"]] = Ry(-s * (1.5 + g.lean * 0.1))
        pose.extra[arm["up"]] = Rz(s * g.twist * 0.15) @ Rx(-swing) @ Ry(-s * g.abduct)
        pose.extra[arm["lo"]] = Rx(-bend)
        pose.extra[arm["hand"]] = Rx(-6) @ Ry(s * 4)
    return pose


def bake_gait(g):
    n = g.frames
    phis = [i / n for i in range(n)]
    drop = [0.0] * n
    for _ in range(6):  # lower the hips wherever a leg cannot reach, then smooth around the loop
        need = []
        for i, phi in enumerate(phis):
            _, short = solve(gait_pose(g, phi, drop[i]))
            need.append(min(0.15, drop[i] + short * 1.15))
        drop = [max(need[(i + k) % n] * (1 - abs(k) / 4.0) for k in range(-3, 4)) for i in range(n)]
    out = []
    for i, phi in enumerate(phis):
        world, short = solve(gait_pose(g, phi, drop[i]))
        out.append(world)
    print(f"  hips dropped up to {max(drop) * 100:.1f} cm")
    return out + [out[0]]  # closing frame equals the first so the loop is seamless


WALK = Gait(speed=1.5, frames=30, duty=0.58, width=0.105, lift=0.09, lift_peak=0.35, heel_strike=16, toe_off=26,
            land_ahead=0.36, bob=0.014, bob_phase=0.3, yaw=6, roll=4, sway=0.022, lean=3, arm=17, arm_bias=2,
            elbow=14, elbow_swing=12, abduct=7, twist=5, crouch=0.035)
RUN = Gait(speed=4.8, frames=21, duty=0.26, width=0.085, lift=0.32, lift_peak=0.38, heel_strike=6, toe_off=32,
           land_ahead=0.30, bob=0.03, bob_phase=0.68, yaw=9, roll=4, sway=0.012, lean=11, arm=30, arm_bias=4,
           elbow=76, elbow_swing=8, abduct=11, twist=9, crouch=0.07)
SPRINT = Gait(speed=7.0, frames=19, duty=0.2, width=0.08, lift=0.46, lift_peak=0.4, heel_strike=0, toe_off=38,
              land_ahead=0.30, bob=0.035, bob_phase=0.65, yaw=11, roll=4, sway=0.008, lean=18, arm=48, arm_bias=10,
              elbow=84, elbow_swing=10, abduct=12, twist=11, crouch=0.085)


# ----------------------------------------------------------------------------- one-off poses

def stand(crouch=0.0, width=0.12, feet_ahead=(0.02, -0.02), lean=0.0):
    pose = Pose()
    pose.hips = Vector((0, 0, -crouch))
    pose.extra["Hips"] = Rx(lean * 0.3)
    pose.extra["Spine"] = Rx(lean * 0.4)
    pose.extra["Chest"] = Rx(lean * 0.3)
    pose.absolute["Head"] = Rx(-2)
    for (side, leg), ahead in zip(LEG.items(), feet_ahead):
        shift = Vector((leg["s"] * width - leg["ankle"].x, (HIP_Y - ahead) - leg["ankle"].y, 0))
        toe_in = Rz(-6 * leg["s"])
        pose.feet[side] = (leg["ankle"] + shift, toe_in, toe_in)
    for side, arm in ARM.items():
        s = arm["s"]
        pose.extra[arm["up"]] = Rx(-4 - lean * 0.6) @ Ry(-s * 8)
        pose.extra[arm["lo"]] = Rx(-14 - lean * 1.5)
    return pose


def mix(a, b, t):
    """Blends two solved frames (armature-space matrices)."""
    out = {}
    for n in ORDER:
        la, ra, _ = a[n].decompose()
        lb, rb, _ = b[n].decompose()
        out[n] = Matrix.Translation(la.lerp(lb, t)) @ ra.slerp(rb, t).to_matrix().to_4x4()
    return out


def airborne(t):
    """Mid-air: left knee up, right leg trailing, arms out for balance. t wobbles 0..1."""
    pose = Pose()
    w = math.sin(2 * math.pi * t)
    pose.hips = Vector((0, 0, 0.0))
    pose.extra["Hips"] = Rx(6)
    pose.extra["Spine"] = Rx(4) @ Rz(3 * w)
    pose.extra["Chest"] = Rx(3)
    pose.absolute["Head"] = Rx(-6)
    for side, leg in LEG.items():
        s = leg["s"]
        if side == "Left":
            ankle = Vector((s * 0.11, HIP_Y - 0.22, 0.42 + 0.03 * w))
            foot = Rz(-5 * s) @ Rx(18)
        else:
            ankle = Vector((s * 0.11, HIP_Y + 0.28, 0.30 - 0.03 * w))
            foot = Rz(-5 * s) @ Rx(30)
        pose.feet[side] = (ankle, foot, foot)
    for side, arm in ARM.items():
        s = arm["s"]
        pose.extra[arm["up"]] = Rx(-(25 if side == "Right" else -10) - 6 * w * s) @ Ry(-s * 24)
        pose.extra[arm["lo"]] = Rx(-35)
    return pose


def drive_pose(t):
    """Sat low in a car seat, both hands on the wheel. The hips sit 0.47 m above the character's origin."""
    pose = Pose()
    sway = math.sin(2 * math.pi * t)
    pose.hips = Vector((0, 0.1, 0.47 - HEAD["Hips"].z))
    pose.extra["Hips"] = Rx(-21)
    pose.extra["Spine"] = Rx(3)
    pose.extra["Chest"] = Rx(2) @ Ry(0.8 * sway)
    pose.extra["UpperChest"] = Rx(1)
    pose.absolute["Head"] = Rx(-4) @ Rz(2 * sway)
    for side, leg in LEG.items():
        s = leg["s"]
        ankle = Vector((s * 0.15, HIP_Y - 0.58, 0.11))
        foot = Rz(-8 * s) @ Rx(-25)
        pose.feet[side] = (ankle, foot, foot)
    for side, arm in ARM.items():
        s = arm["s"]
        wrist = Vector((s * 0.2, HIP_Y - 0.40, 0.86 + 0.012 * sway * s))
        pose.hands[side] = (wrist, Vector((s * 0.6, 0.3, -1.0)))
        pose.extra[arm["hand"]] = Rx(-10) @ Rz(-s * 25)
    return pose


def bake(poses):
    return [solve(p)[0] for p in poses]


def build_all():
    clips = {}
    print("Walk"); clips["Walk"] = (bake_gait(WALK), True)
    print("Run"); clips["Run"] = (bake_gait(RUN), True)
    print("Sprint"); clips["Sprint"] = (bake_gait(SPRINT), True)

    standing = solve(stand(crouch=0.015))[0]
    crouched = solve(stand(crouch=0.17, feet_ahead=(0.05, -0.03), lean=16))[0]
    up = solve(stand(crouch=-0.04, feet_ahead=(0.0, 0.06), lean=-2))[0]
    air = [solve(airborne(i / 30))[0] for i in range(30)]

    jump = []
    for i in range(13):  # 0.43 s: dip, drive up, tuck
        t = i / 12
        if t < 0.35:
            jump.append(mix(standing, crouched, smooth(t / 0.35)))
        elif t < 0.65:
            jump.append(mix(crouched, up, smooth((t - 0.35) / 0.3)))
        else:
            jump.append(mix(up, air[0], smooth((t - 0.65) / 0.35)))
    clips["Jump"] = (jump, False)
    clips["Fall"] = (air + [air[0]], True)

    land = []
    deep = solve(stand(crouch=0.24, feet_ahead=(0.08, -0.06), lean=20))[0]
    for i in range(16):  # 0.5 s: absorb the landing, then stand
        t = i / 15
        land.append(mix(air[0], deep, smooth(t / 0.2)) if t < 0.2 else mix(deep, standing, smooth((t - 0.2) / 0.8)))
    clips["Land"] = (land, False)

    drive = [solve(drive_pose(i / 90))[0] for i in range(90)]
    clips["Drive"] = (drive + [drive[0]], True)
    return clips


if __name__ == "__main__":
    clips = build_all()

    # Keep the original Idle; drop the rest of the old actions.
    for act in list(bpy.data.actions):
        base = act.name.split("|")[-1]
        if base == "Idle":
            act.name = "Idle"
            act.use_fake_user = True
        else:
            bpy.data.actions.remove(act)
    made = {}
    for name, (frames, loop) in clips.items():
        made[name] = key(frames, name, loop)

    if PREVIEW:
        import json
        os.makedirs(PREVIEW, exist_ok=True)
        with open(os.path.join(PREVIEW, "clips.json"), "w") as f:
            json.dump({n: len(fr) for n, (fr, _) in clips.items()}, f)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(PREVIEW, "bigg_moves.blend"))
    else:
        # one NLA-free export with every action as its own take
        rig.animation_data.action = bpy.data.actions["Idle"]
        bpy.ops.export_scene.fbx(
            filepath=FBX, use_selection=False, object_types={"ARMATURE", "MESH"}, add_leaf_bones=False,
            bake_anim=True, bake_anim_use_all_actions=True, bake_anim_use_nla_strips=False,
            bake_anim_force_startend_keying=True, bake_anim_simplify_factor=0.0, bake_anim_step=1.0,
            primary_bone_axis="Y", secondary_bone_axis="X", mesh_smooth_type="FACE", use_tspace=False,
            apply_scale_options="FBX_SCALE_NONE", axis_forward="-Z", axis_up="Y", path_mode="STRIP",
            embed_textures=False, use_armature_deform_only=False)
        print("wrote", FBX)
