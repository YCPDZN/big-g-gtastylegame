"""
Stills of the office scene, one for each shot (Cycles, so the light is not quite the game's).

    blender -b -P Tools/Blender/render_office.py -- <project root> <josiah.blend> <peter.blend> <office.blend> <out folder> [times...]

SHAPES=<file> in the environment gives the mouths: a JSON of line number -> rows of the five weights, 24 a second.
"""
import json
import math
import os
import sys

import bpy
from mathutils import Vector

ROOT, JOSIAH, PETER, OFFICE, OUT, *TIMES = sys.argv[sys.argv.index("--") + 1:]
A = os.path.join(os.path.abspath(ROOT), "Assets/_BigG/")
T = json.load(open(A + "Intro/OfficeScene.json"))
PLACES = {"Josiah": ((-.60, .90), 68, 1.80 / 1.83), "Peter": ((.75, .60), -93, 1.77 / 1.83)}     # as in OfficeSceneBuilder.cs
bpy.ops.wm.open_mainfile(filepath=os.path.abspath(JOSIAH))
s = bpy.context.scene
for o in bpy.data.objects:
    if o.name.startswith("Mouth_"):
        o.name = "Josiah_" + o.name
for path in (PETER, OFFICE):
    with bpy.data.libraries.load(os.path.abspath(path)) as (src, dst):
        dst.objects = src.objects
    for o in dst.objects:
        s.collection.objects.link(o)
        if o.name.startswith("Mouth_"):
            o.name = "Peter_" + o.name
for who, (at, turn, size) in PLACES.items():
    rig = bpy.data.objects[who + "_Rig"]
    rig.location, rig.rotation_euler, rig.scale = (*at, 0), (0, 0, math.radians(turn)), (size,) * 3


def material(name, colour=(.5, .5, .5), rough=.5, metal=0, tex=None, normal=None, glow=0, alpha=1, both=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*colour, 1)
    b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value, b.inputs["Alpha"].default_value = rough, metal, alpha
    def image(p, data=False):
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(A + p, check_existing=True)
        if data:
            n.image.colorspace_settings.name = "Non-Color"
        return n
    if tex:
        nt.links.new(image(tex).outputs[0], b.inputs["Base Color"])
    if glow:
        b.inputs["Emission Color"].default_value = (*colour, 1)
        b.inputs["Emission Strength"].default_value = glow
    if normal:
        n, k = image(normal, True), nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(n.outputs[0], k.inputs[1])
        nt.links.new(k.outputs[0], b.inputs["Normal"])
    if both:
        return m
    geo, tr, mix = nt.nodes.new("ShaderNodeNewGeometry"), nt.nodes.new("ShaderNodeBsdfTransparent"), nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(geo.outputs["Backfacing"], mix.inputs[0])            # like the game: surfaces are invisible from behind
    nt.links.new(b.outputs[0], mix.inputs[1])
    nt.links.new(tr.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], nt.nodes["Material Output"].inputs[0])
    return m


t = "Textures/Office/Office_"
M = {
    "In_Floor": material("f", tex=t + "Floor.jpg", rough=.35), "In_Rug": material("r", tex=t + "Rug.jpg", rough=.95), "In_RugEdge": material("re", (.03, .035, .06), .95),
    "In_Wood": material("w", tex=t + "Wood.jpg", rough=.3), "In_Wall": material("wa", (.33, .38, .32), .6), "In_Trim": material("tr", (.62, .60, .53), .45), "In_Ceiling": material("ce", (.66, .65, .60), .7),
    "In_Curtain": material("cu", (.035, .075, .055), .8, both=True), "In_Glass": material("g", (.6, .7, .7), .03, alpha=.05), "In_Brass": material("b", (.55, .38, .14), .3, .9), "In_Gilt": material("gi", (.42, .28, .09), .45, .7),
    "In_Shade": material("sh", (1, .72, .38), .8, glow=2.2, both=True), "In_Leather": material("le", (.035, .055, .035), .4), "In_RedBox": material("rb", (.36, .012, .016), .4), "In_Paper": material("p", (.8, .8, .77), .8),
    "In_Dark": material("d", (.014, .014, .016), .4), "In_Cup": material("cup", (.75, .75, .72), .25), "In_Painting": material("pa", tex=t + "Painting.jpg", rough=.4),
    "In_BookRed": material("b1", (.16, .02, .02), .5), "In_BookBlue": material("b2", (.02, .035, .09), .5), "In_BookGreen": material("b3", (.02, .06, .03), .5), "In_BookTan": material("b4", (.22, .12, .05), .55),
    "In_BookBlack": material("b5", (.018, .018, .02), .5), "In_CardRed": material("c1", (.5, .03, .03), .6, both=True), "In_CardGreen": material("c2", (.03, .22, .07), .6, both=True), "In_CardBlue": material("c3", (.10, .22, .42), .6, both=True),
    "Out_Concrete": material("oc", (.32, .31, .29), .8), "Out_Ground": material("og", (.09, .09, .095), .9), "Note_Cover": material("nc", (.16, .012, .016), .5), "Note_Pages": material("np", (.8, .78, .7), .8),
    "Mouth_Inside": material("mi", (.07, .015, .015), .5, both=True), "Mouth_Teeth": material("mt", (.50, .46, .39), .3),
}
for who in PLACES:
    M[who] = material(who, tex=f"Characters/{who}/{who}_BaseColor.png", normal=f"Characters/{who}/{who}_Normal.png", rough=.6)
for o in bpy.data.objects:
    if o.type == "MESH":
        n = o.name.split(".")[0]
        n = n[n.index("Mouth_"):] if "Mouth_" in n else n
        if n not in M:
            M[n] = material(n, tex=f"Textures/City/{n[4:]}_BaseColor.jpg", rough=.75)
        o.data.materials.clear()
        o.data.materials.append(M[n])

w = bpy.data.worlds.new("w")
s.world = w
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (.70, .80, .95, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 1.3


def lamp(kind, name, at, energy, colour, size=.1, aim=None, **more):
    d = bpy.data.lights.new(name, kind)
    d.energy, d.color = energy, colour
    if kind != "SUN":
        d.shadow_soft_size = size
    if kind == "AREA":
        d.size, d.shape = size, "SQUARE"
    o = bpy.data.objects.new(name, d)
    o.location = at
    if aim:
        o.rotation_euler = (Vector(aim) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
    s.collection.objects.link(o)
    return d


lamp("SUN", "Sun", (0, 0, 0), 2.2, (1, .93, .84), aim=(.42, -1, -.62)).angle = .06
for x in (-1.15, 1.15):
    lamp("AREA", "Sky", (x, 1.88, 1.75), 26, (.80, .89, 1), 1.2, (x * .3, -.8, 1.2))
for at in ((-2.14, .90, 1.16), (2.75, -1.50, 1.24)):
    lamp("POINT", "Lamp", at, 9, (1, .66, .34), .08)
lamp("AREA", "Fill", (.3, -2.3, 2.6), 22, (1, .90, .78), 1.6, (.1, .7, 1.4))
cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
s.collection.objects.link(cam)
s.camera = cam
cam.data.clip_start = .03
s.render.engine = "CYCLES"
s.cycles.samples, s.cycles.use_denoising, s.cycles.max_bounces, s.cycles.transparent_max_bounces = int(os.environ.get("SAMPLES", 24)), True, 5, 12
s.render.resolution_x, s.render.resolution_y = (int(v) for v in os.environ.get("SIZE", "768x432").split("x"))
s.render.use_persistent_data = True
s.view_settings.view_transform = "AgX"
s.view_settings.exposure = .55
U = lambda v: Vector((-v["x"], -v["z"], v["y"]))
os.makedirs(OUT, exist_ok=True)
MOUTHS = json.load(open(os.environ["SHAPES"])) if "SHAPES" in os.environ else {}
shots = T["shots"]
ends = [q["start"] for q in shots[1:]] + [T["fadeOut"]]
times = [float(x) for x in TIMES] or [q["start"] + (e - q["start"]) * .55 for q, e in zip(shots, ends)]
for i, at in enumerate(times):
    k = max(j for j, q in enumerate(shots) if q["start"] <= at)
    q = shots[k]
    pos = U(q["from"]).lerp(U(q["to"]), min(1, (at - q["start"]) / (ends[k] - q["start"])))
    f = at * 30 + 1
    s.frame_set(int(f), subframe=f % 1)
    cam.location, cam.data.lens = pos, q["lens"]
    cam.rotation_euler = (U(q["look"]) - pos).to_track_quat("-Z", "Y").to_euler()
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = (U(q["focus"]) - pos).length
    cam.data.dof.aperture_fstop = 3.2
    for who in PLACES:
        v = [0] * 5
        for n, l in enumerate(T["lines"], 16):
            if l["speaker"] == who.upper() and l["start"] <= at < l["end"]:
                rows = MOUTHS.get(str(n))
                v = rows[min(len(rows) - 1, int((at - l["start"]) * 24))] if rows else [.5, .3, 0, 0, 0]
        for o in (who, who + "_Mouth_Inside", who + "_Mouth_Teeth"):
            for shape, x in zip(("Open", "Wide", "Round", "Teeth", "Press"), v):
                bpy.data.objects[o].data.shape_keys.key_blocks[shape].value = x
    s.render.filepath = os.path.join(OUT, f"shot_{i + 1:02d}.png")
    bpy.ops.render.render(write_still=True)
