"""
Still pictures of Westminster, offline, from the assets the game uses. Not captures from Unity.

    blender -b -P Tools/Blender/render_westminster.py -- <project root> <city.blend> <out folder> [shot ...] [--check] [--samples 48] [--size 1600x900]

--check paints the backs of faces magenta, to find anything modelled inside out (Unity doesn't draw backs).
"""
import json
import math
import os
import random
import sys

import bpy

A = sys.argv[sys.argv.index("--") + 1:]


def option(name, default):
    if name in A:
        i = A.index(name)
        v = A[i + 1]
        del A[i:i + 2]
        return v
    return default


SAMPLES = int(option("--samples", 48))
W, H = map(int, option("--size", "1600x900").split("x"))
CHECK = "--check" in A
if CHECK:
    A.remove("--check")
ROOT, FILE, OUT = os.path.abspath(A[0]), A[1], A[2]
TEX = os.path.join(ROOT, "Assets/_BigG/Textures")
os.makedirs(OUT, exist_ok=True)

#        eye (east, north, up)      looking at            lens  hour  wet
SHOTS = {
    "parliament_square": ((-150, 6, 2.0), (-20, -8, 26), 24, 10.0, 0),
    "westminster_bridge": ((262, 44, 5.0), (0, -60, 30), 30, 8.0, 0),
    "whitehall": ((-108, 250, 1.9), (-108, 90, 9), 28, 14.0, 0),
    "the_mall": ((-860, 268, 2.2), (-1200, 55, 16), 34, 16.0, 0),
    "trafalgar": ((-262, 842, 5.5), (-205, 730, 22), 24, 15.0, 0),
    "aerial": ((420, -330, 260), (-160, 40, 0), 26, 16.0, 0),
    "overview": ((900, -900, 700), (-330, 60, 0), 30, 14.0, 0),
    "embankment": ((66, 90, 3.2), (120, -200, 30), 24, 17.3, 0),
    "abbey": ((-120, -62, 1.9), (-215, -135, 24), 24, 12.0, 0),
    "abbey_west": ((-352, -100, 1.9), (-258, -141, 26), 26, 16.5, 0),
    "downing": ((-226, 281, 1.8), (-240, 291, 3.0), 24, 11.0, 0),
    "eye": ((215, 8, 6.5), (345, 285, 70), 24, 16.0, 0),
    "park": ((-735, 170, 2.9), (-420, 300, 20), 32, 9.0, 0),
    "bigben": ((60, 60, 2.0), (3, -3, 58), 28, 15.0, 0),
    "victoria_street": ((-466, -217, 1.9), (-640, -312, 12), 24, 9.0, 0),
    "smith_square": ((-146, -497, 1.9), (-168, -529, 15), 22, 14.0, 0),
    "dusk": ((262, 44, 5.0), (0, -60, 30), 30, 18.9, 1),
    "lambeth": ((60, -640, 8), (260, -700, 2), 28, 13.0, 0),
    "palace": ((-1128, 96, 2.2), (-1195, 55, 14), 24, 10.0, 0),
    "gallery": ((-222, 795, 2.0), (-254, 878, 12), 24, 12.0, 0),
    "arch": ((-300, 658, 1.9), (-242, 701, 9), 24, 16.5, 0),
    "cathedral": ((-1110, -395, 1.9), (-1040, -530, 34), 24, 10.0, 0),
    "cathedral_far": ((-1075, -440, 1.9), (-1035, -530, 30), 30, 10.0, 0),
    "horseguards": ((-300, 470, 1.9), (-169, 451, 12), 26, 16.0, 0),
    "carriageway": ((-120, 23, 2.0), (-60, 27, 4), 24, 13.0, 0),
}
want = A[3:] or ["parliament_square"]

bpy.ops.wm.open_mainfile(filepath=FILE)
scene = bpy.context.scene

FLAT = {      # colour, roughness, metal
    "TrimWhite": ((.62, .61, .57), .5, 0), "MetalGrey": ((.32, .33, .34), .45, .6), "Iron": ((.02, .024, .028), .4, .3), "BenchWood": ((.10, .055, .03), .55, 0), "PaintWhite": ((.62, .62, .60), .5, 0),
    "PaintYellow": ((.55, .36, .02), .5, 0), "Gold": ((.83, .56, .16), .25, 1), "Bronze": ((.055, .06, .045), .45, .7), "CastIron": ((.055, .06, .065), .5, .4), "LeadRoof": ((.17, .185, .20), .55, .2),
    "DomeGreen": ((.20, .36, .30), .6, .1), "WhiteSteel": ((.80, .81, .82), .35, .1), "EyeGlass": ((.10, .16, .20), .08, .2), "BridgeGreen": ((.10, .24, .15), .45, .1), "BridgeRed": ((.38, .05, .05), .45, .1),
    "WindowDark": ((.008, .010, .013), .07, 0), "DoorBlack": ((.012, .012, .014), .25, 0), "DoorBlue": ((.02, .06, .16), .3, 0), "Brass": ((.75, .50, .18), .25, 1), "HandBlue": ((.012, .02, .06), .4, 0),
    "PaleBlue": ((.46, .60, .66), .5, 0), "Marble": ((.74, .72, .68), .35, 0), "PhoneRed": ((.50, .010, .008), .3, 0), "PhoneInside": ((.25, .22, .16), .5, 0), "BusPaint": ((.55, .012, .012), .2, .1),
    "BarrierRed": ((.65, .03, .02), .5, 0), "ShelterGlass": ((.35, .42, .44), .1, 0), "ChimneyPot": ((.24, .09, .05), .85, 0), "LampGlow": ((1, .82, .6), .5, 0), "LanternGlow": ((1, .7, .38), .5, 0), "Bank": ((1, 0, 1), 1, 0),
    "SignalRed": ((.4, .02, .02), .3, 0), "SignalAmber": ((.4, .2, .0), .3, 0), "SignalGreen": ((.0, .4, .2), .3, 0), "BrickBlack": ((.028, .027, .028), .7, 0)}
TINTED = {"Limestone": ("Ashlar", (.86, .72, .50)), "Portland": ("Ashlar", (.97, .94, .88)), "AbbeyStone": ("Ashlar", (.88, .83, .71)), "Ashlar": ("Ashlar", (.72, .70, .67)), "Foliage": ("Grass", (.55, .85, .45))}
PICTURE = {"ClockDial": "Clock_Dial.png", "RoseWindow": "Rose_Window.png", "FlagUnion": "Flag_Union.png", "Signs": "Signs.png"}
NIGHT = 0.0


def setup(m):
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(b.outputs[0], out.inputs[0])
    n = m.name.split(".")[0]

    def img(path, colour=True):
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(path, check_existing=True)
        if not colour:
            t.image.colorspace_settings.name = "Non-Color"
        return t
    ALIAS = {"BrickRed": "Brick_Red.jpg", "BrickStock": "Brick_Stock.jpg"}
    base = lambda name, ext="_BaseColor.jpg": next((p for p in (os.path.join(TEX, "City", name + ext), os.path.join(TEX, name + ext)) if os.path.exists(p)), None)
    src, tint = TINTED.get(n, (n, None))
    if n in PICTURE:
        t = img(os.path.join(TEX, PICTURE[n]))
        nt.links.new(t.outputs[0], b.inputs["Base Color"])
        if n == "ClockDial":
            nt.links.new(t.outputs[0], b.inputs["Emission Color"])
            b.inputs["Emission Strength"].default_value = 0
    elif n in ("Water", "PondWater"):
        b.inputs["Base Color"].default_value = (.025, .035, .032, 1)
        b.inputs["Roughness"].default_value = .08
        c, mp, t, nm = (nt.nodes.new(k) for k in ("ShaderNodeTexCoord", "ShaderNodeMapping", "ShaderNodeTexImage", "ShaderNodeNormalMap"))
        t.image = bpy.data.images.load(os.path.join(TEX, "Water_Normal.png"), check_existing=True)
        t.image.colorspace_settings.name = "Non-Color"
        mp.inputs["Scale"].default_value = (.12, .12, .12)
        nt.links.new(c.outputs["Object"], mp.inputs[0])
        nt.links.new(mp.outputs[0], t.inputs[0])
        nt.links.new(t.outputs[0], nm.inputs[1])
        nm.inputs[0].default_value = .35
        nt.links.new(nm.outputs[0], b.inputs["Normal"])
    elif n in ("Leaves", "PlaneLeaves"):
        t = img(os.path.join(TEX, f"City/{n}_BaseColor.png"))
        nt.links.new(t.outputs[0], b.inputs["Base Color"])
        nt.links.new(t.outputs[1], b.inputs["Alpha"])
        b.inputs["Roughness"].default_value = .6
        g = nt.nodes.new("ShaderNodeNewGeometry")            # like the game: lit by the crown's normals, whichever side shows
        flip, sgn, pas = nt.nodes.new("ShaderNodeVectorMath"), nt.nodes.new("ShaderNodeMapRange"), nt.nodes.new("ShaderNodeVectorMath")
        sgn.inputs["To Min"].default_value, sgn.inputs["To Max"].default_value = 1, -1
        flip.operation = "SCALE"
        nt.links.new(g.outputs["Backfacing"], sgn.inputs[0])
        nt.links.new(g.outputs["Normal"], flip.inputs[0])
        nt.links.new(sgn.outputs[0], flip.inputs["Scale"])
        nt.links.new(flip.outputs[0], b.inputs["Normal"])
        b.inputs["Transmission Weight"].default_value = 0
        nt.nodes.remove(pas)
    elif n in ALIAS:
        nt.links.new(img(os.path.join(TEX, ALIAS[n])).outputs[0], b.inputs["Base Color"])
        b.inputs["Roughness"].default_value = .8
    elif base(src):
        t = img(base(src))
        if tint:
            mix = nt.nodes.new("ShaderNodeVectorMath")
            mix.operation = "MULTIPLY"
            mix.inputs[1].default_value = tint
            nt.links.new(t.outputs[0], mix.inputs[0])
            nt.links.new(mix.outputs[0], b.inputs["Base Color"])
        else:
            nt.links.new(t.outputs[0], b.inputs["Base Color"])
        nrm = base("Road" if src == "RoadRed" else src, "_Normal.png")
        if nrm:
            q, nm = img(nrm, False), nt.nodes.new("ShaderNodeNormalMap")
            nt.links.new(q.outputs[0], nm.inputs[1])
            nt.links.new(nm.outputs[0], b.inputs["Normal"])
        mask = base(src, "_Mask.png")
        if mask:
            q, inv = img(mask, False), nt.nodes.new("ShaderNodeMath")
            inv.operation = "SUBTRACT"
            inv.inputs[0].default_value = 1
            nt.links.new(q.outputs[1], inv.inputs[1])
            nt.links.new(inv.outputs[0], b.inputs["Roughness"])
        else:
            b.inputs["Roughness"].default_value = .75
        em = base(src, "_Emission.png")
        if em:
            q = img(em)
            nt.links.new(q.outputs[0], b.inputs["Emission Color"])
            b.inputs["Emission Strength"].default_value = 0
    elif n in FLAT:
        c, r, k = FLAT[n]
        b.inputs["Base Color"].default_value = (*c, 1)
        b.inputs["Roughness"].default_value = r
        b.inputs["Metallic"].default_value = k
        if n in ("LampGlow", "LanternGlow"):
            b.inputs["Emission Color"].default_value = (*c, 1)
            b.inputs["Emission Strength"].default_value = 0
        if n == "EyeGlass":
            b.inputs["Alpha"].default_value = .55
        if n == "ShelterGlass":
            b.inputs["Alpha"].default_value = .3
    else:
        print("no look for", n)
        b.inputs["Base Color"].default_value = (1, 0, 1, 1)
    if CHECK and n not in ("Leaves", "PlaneLeaves", "EyeGlass", "ShelterGlass", "FlagUnion", "Water", "PondWater"):
        g, e, mx = nt.nodes.new("ShaderNodeNewGeometry"), nt.nodes.new("ShaderNodeEmission"), nt.nodes.new("ShaderNodeMixShader")
        e.inputs[0].default_value = (1, 0, 1, 1)
        lp, both = nt.nodes.new("ShaderNodeLightPath"), nt.nodes.new("ShaderNodeMath")
        both.operation = "MULTIPLY"
        nt.links.new(g.outputs["Backfacing"], both.inputs[0])
        nt.links.new(lp.outputs["Is Camera Ray"], both.inputs[1])
        nt.links.new(both.outputs[0], mx.inputs[0])
        nt.links.new(b.outputs[0], mx.inputs[1])
        nt.links.new(e.outputs[0], mx.inputs[2])
        nt.links.new(mx.outputs[0], out.inputs[0])


# the old props come from the first city's model
old = set(bpy.data.objects)
bpy.ops.import_scene.fbx(filepath=os.path.join(ROOT, "Assets/_BigG/Environment/City/Lundown_Props.fbx"))
protos = {}
for o in bpy.data.objects:
    if o.type == "EMPTY" and o.children:
        protos.setdefault(o.name.split(".")[0], []).extend(c for c in o.children if c.type == "MESH")
for o in set(bpy.data.objects) - old:
    if o.type == "MESH":
        n = o.name.split("_", 1)[-1].split(".")[0]
        o.data.materials.clear()
        o.data.materials.append(bpy.data.materials.get(n) or bpy.data.materials.new(n))
for m in list(bpy.data.materials):
    setup(m)
for o in bpy.data.objects:
    if o.name.startswith("C0x0_"):
        o.hide_render = True
placed = bpy.data.collections.new("Placed")
scene.collection.children.link(placed)
for name in ("Props",):
    bpy.data.collections[name].hide_render = True
for o in set(bpy.data.objects) - old:
    o.hide_render = True
with open(os.path.join(ROOT, "Assets/_BigG/Environment/Westminster/Westminster.json"), encoding="utf8") as f:
    data = json.load(f)
r = random.Random(4)
from mathutils import Euler, Matrix, Vector  # noqa: E402
fix = {k: [(c, c.matrix_world.copy()) for c in v] for k, v in protos.items()}
for p in data["props"]:
    k = 0.85 + 0.3 * r.random() if p["t"].startswith("Plane") else 1.0
    # Unity's yaw is clockwise from above; Blender's anticlockwise
    M = Matrix.Translation((-p["p"][0], -p["p"][2], p["p"][1])) @ Euler((0, 0, -math.radians(p["r"]))).to_matrix().to_4x4() @ Matrix.Scale(k, 4)
    for c, w in fix.get(p["t"], []):
        o = bpy.data.objects.new(p["t"], c.data)
        o.matrix_world = M @ w
        placed.objects.link(o)
# moving parts at rest
EYE, A_ = (342.4, 291.3, 69.6), math.radians(262.356)
for o in bpy.data.collections["Landmarks"].objects:
    if o.name.startswith("EyeWheel"):
        o.matrix_world = Matrix.Translation((-EYE[0], -EYE[1], EYE[2])) @ Euler((0, 0, A_)).to_matrix().to_4x4()
    else:
        o.hide_render = True
hands = [o for o in bpy.data.collections["Landmarks"].objects if o.name.startswith("Clock")]


def set_clock(hour):
    for o in [o for o in placed.objects if o.name.startswith("Hand")]:
        bpy.data.objects.remove(o)
    for k in range(4):
        a = math.radians(-6.6) + k * math.pi / 2
        for h in hands:
            o = bpy.data.objects.new("Hand", h.data)
            turn = 2 * math.pi * ((hour % 12) / 12 if "Hour" in h.name else hour % 1)
            d = 6.95
            e, n = 3.55 + d * math.sin(a), -3.2 - d * math.cos(a)
            # in v() space the face looks towards +y; turning clockwise as you look at it
            o.matrix_world = Matrix.Translation((-e, -n, 54.9)) @ Euler((0, 0, a)).to_matrix().to_4x4() @ Euler((0, -turn, 0)).to_matrix().to_4x4()
            placed.objects.link(o)


scene.render.engine = "CYCLES"
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 4
scene.cycles.diffuse_bounces = 2
scene.cycles.glossy_bounces = 2
scene.cycles.transparent_max_bounces = 12
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.04
scene.render.use_persistent_data = True
scene.render.resolution_x, scene.render.resolution_y = W, H
scene.view_settings.view_transform = "AgX"
world = bpy.data.worlds.new("Sky")
scene.world = world
world.use_nodes = True
sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
sun.data.angle = math.radians(0.6)
scene.collection.objects.link(sun)
cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
cam.data.clip_end = 6000
cam.data.clip_start = 0.1
scene.collection.objects.link(cam)
scene.camera = cam
bg = world.node_tree.nodes["Background"]
grad = world.node_tree
tc, sep, ramp = grad.nodes.new("ShaderNodeTexCoord"), grad.nodes.new("ShaderNodeSeparateXYZ"), grad.nodes.new("ShaderNodeValToRGB")
grad.links.new(tc.outputs["Generated"], sep.inputs[0])
grad.links.new(sep.outputs[2], ramp.inputs[0])
grad.links.new(ramp.outputs[0], bg.inputs[0])
for name in want:
    eye, at, lens, hour, wet = SHOTS[name]
    dark = hour > 18.5 or hour < 6
    el = math.sin((hour - 6) / 12 * math.pi) * 52
    az = math.radians(90 + (hour - 6) * 15)                    # east at six, south at noon, west at six
    d = Vector((math.sin(az) * math.cos(math.radians(el)), math.cos(az) * math.cos(math.radians(el)), math.sin(math.radians(max(el, 1)))))
    sun.rotation_euler = Vector((-d[0], -d[1], d[2])).to_track_quat("Z", "Y").to_euler()
    low = max(0.0, 1 - el / 30)
    sun.data.energy = 0.0 if dark else 4.2
    sun.data.color = (1, 0.93 - .25 * low, 0.82 - .45 * low)
    e0, e1 = ramp.color_ramp.elements[0], ramp.color_ramp.elements[1]
    e0.position, e1.position = 0.0, 0.55
    e0.color = (.30, .16, .13, 1) if dark else (.66, .70 - .06 * low, .74 - .18 * low, 1)
    e1.color = (.02, .035, .09, 1) if dark else (.16, .30, .56, 1)
    bg.inputs[1].default_value = 0.55 if dark else 1.0
    for m in bpy.data.materials:
        b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if m.node_tree else None
        if b and ((b.inputs["Emission Color"].is_linked) or m.name.split(".")[0] in ("LampGlow", "LanternGlow")):
            b.inputs["Emission Strength"].default_value = (9.0 if "Glow" in m.name else 2.2) if dark else 0.0
    set_clock(hour)
    e, t = Vector((-eye[0], -eye[1], eye[2])), Vector((-at[0], -at[1], at[2]))
    cam.location = e
    cam.rotation_euler = (t - e).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    scene.view_settings.exposure = 1.2 if dark else 0.55
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = os.path.join(OUT, name + ".png")
    bpy.ops.render.render(write_still=True)
    print("rendered", name, flush=True)
