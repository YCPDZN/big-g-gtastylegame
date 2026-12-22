"""
Stills of the train intro, one for each shot (Cycles, so the light is not quite the game's).

    blender -b -P Tools/Blender/render_train.py -- <project root> <gareth.blend> <train.blend> <out folder> [times...]
"""
import json
import math
import os
import sys

import bpy
from mathutils import Vector

ROOT, GARETH, TRAIN, OUT, *TIMES = sys.argv[sys.argv.index("--") + 1:]
A = os.path.join(os.path.abspath(ROOT), "Assets/_BigG/")
T = json.load(open(A + "Intro/TrainIntro.json"))
SPEED, L = 15.0, 240.0
bpy.ops.wm.open_mainfile(filepath=os.path.abspath(GARETH))
s = bpy.context.scene
with bpy.data.libraries.load(os.path.abspath(TRAIN)) as (src, dst):
    dst.objects = src.objects
outside = bpy.data.objects.new("Outside", None)
s.collection.objects.link(outside)
for o in dst.objects:
    s.collection.objects.link(o)
    if o.name.startswith("Out_"):
        for side in (0, 1):
            for k in (-1, 0, 1):
                c = o if side == 0 and k == 0 else o.copy()
                if c is not o:
                    s.collection.objects.link(c)
                c.parent = outside
                c.location = (0, k * L, 0) if side == 0 else (-1.96, k * L, 0)
                c.rotation_euler = (0, 0, math.pi * side)


def lin(c): return tuple(v ** 2.2 for v in c)


def material(name, colour=(.5, .5, .5), rough=.5, metal=0, tex=None, normal=None, glow=0, alpha=1):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*colour, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Alpha"].default_value = alpha
    def image(p, data=False):
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(A + p, check_existing=True)
        if data:
            n.image.colorspace_settings.name = "Non-Color"
        return n
    if tex:
        n = image(tex)
        nt.links.new(n.outputs[0], b.inputs["Base Color"])
        if glow:
            nt.links.new(n.outputs[0], b.inputs["Emission Color"])
    elif glow:
        b.inputs["Emission Color"].default_value = (*colour, 1)
    b.inputs["Emission Strength"].default_value = glow
    if normal:
        n, k = image(normal, True), nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(n.outputs[0], k.inputs[1])
        nt.links.new(k.outputs[0], b.inputs["Normal"])
    # like the game: surfaces are invisible from behind
    geo, tr, mix = nt.nodes.new("ShaderNodeNewGeometry"), nt.nodes.new("ShaderNodeBsdfTransparent"), nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(geo.outputs["Backfacing"], mix.inputs[0])
    nt.links.new(b.outputs[0], mix.inputs[1])
    nt.links.new(tr.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], nt.nodes["Material Output"].inputs[0])
    return m


t = "Textures/"
M = {
    "In_Floor": material("f", tex=t + "Train/Train_Floor.jpg", rough=.55), "In_Ceiling": material("c", (.62, .63, .62), .5), "In_Wall": material("w", (.52, .54, .54), .45),
    "In_Paint": material("p", (.012, .05, .16), .25), "In_Stripe": material("st", (.6, .3, .02), .3), "In_Rubber": material("r", (.012, .012, .014), .6),
    "In_Glass": material("g", (.5, .6, .6), .03, alpha=.06), "In_Trim": material("t", (.10, .11, .13), .45), "In_Steel": material("s", (.6, .61, .62), .3, .9),
    "In_Light": material("l", (1, .97, .9), glow=5), "In_Dark": material("d", (.012, .012, .014), .3), "In_Rail": material("ra", (.62, .36, .02), .35),
    "In_Board": material("b", tex=t + "Train/Train_Board.png", glow=2.5), "In_Seat": material("se", tex=t + "Train/Seat_Fabric.jpg", rough=.92), "In_Head": material("h", (.03, .05, .11), .7),
    "In_Table": material("ta", (.36, .37, .37), .35), "In_Cup": material("cu", (.72, .70, .65), .6), "In_Folder": material("fo", (.48, .33, .16), .7), "In_Paper": material("pa", (.8, .8, .78), .8),
    "Out_Gravel": material("og", tex=t + "City/Gravel_BaseColor.jpg", rough=.9), "Out_Rail": material("or", (.05, .045, .04), .5, .4), "Out_Concrete": material("oc", (.32, .31, .29), .8),
    "Out_Brick": material("ob", tex=t + "Brick_Stock.jpg", rough=.8), "Out_Ground": material("ogr", (.09, .09, .095), .9), "Out_Pot": material("op", (.24, .09, .05), .8),
    "Out_RoofFlat": material("orf", tex=t + "City/RoofFlat_BaseColor.jpg", rough=.9), "Out_RoofSlate": material("ors", tex=t + "City/RoofSlate_BaseColor.jpg", rough=.7), "Out_Metal": material("om", (.3, .31, .32), .5),
    "Gareth": material("ga", tex="Characters/Gareth/Suit_BaseColor.png", normal="Characters/Gareth/Suit_Normal.png", rough=.62),
    "Mouth_Inside": material("mi", (.07, .015, .015), .5), "Mouth_Teeth": material("mt", (.50, .46, .39), .3),
    "Phone_Case": material("pc", (.015, .016, .02), .25), "Phone_Screen": material("ps", tex=t + "Train/Phone_Calling.png", glow=1.3),
}
ended = material("pe", tex=t + "Train/Phone_Ended.png", glow=1.3)
black = material("pb", (.004, .004, .005), .1)
for o in bpy.data.objects:
    if o.type == "MESH":
        n = o.name.split(".")[0]
        if n not in M:
            f = n[4:]
            M[n] = material(f, tex=t + f"City/{f}_BaseColor.jpg", rough=.75)
        o.data.materials.clear()
        o.data.materials.append(M[n])

w = bpy.data.worlds.new("w")
s.world = w
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (.62, .74, .92, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 1.0
sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
sun.data.energy, sun.data.color, sun.data.angle = 3.2, (1, .86, .68), .02
sun.rotation_euler = Vector((-1, .55, -.52)).to_track_quat("-Z", "Y").to_euler()
s.collection.objects.link(sun)
for y in (-6, -3, 0, 3):
    p = bpy.data.objects.new("Lamp", bpy.data.lights.new("Lamp", "POINT"))
    p.data.energy, p.data.shadow_soft_size = 14, .4
    p.location = (-.98, y, 2.05)
    s.collection.objects.link(p)
cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
s.collection.objects.link(cam)
s.camera = cam
cam.data.clip_start = .03
s.render.engine = "CYCLES"
SAMPLES = int(os.environ.get("SAMPLES", 20))
s.cycles.samples, s.cycles.use_denoising, s.cycles.max_bounces, s.cycles.transparent_max_bounces = SAMPLES, True, 5, 12
s.render.resolution_x, s.render.resolution_y = 768, 432
s.view_settings.view_transform = "AgX"
s.view_settings.exposure = .35
U = lambda v: Vector((-v["x"], -v["z"], v["y"]))
os.makedirs(OUT, exist_ok=True)
shots = T["shots"]
ends = [q["start"] for q in shots[1:]] + [T["fadeOut"]]
times = [float(x) for x in TIMES] or [q["start"] + (e - q["start"]) * .55 for q, e in zip(shots, ends)]
for i, at in enumerate(times):
    k = max(j for j, q in enumerate(shots) if q["start"] <= at)
    q = shots[k]
    u = (at - q["start"]) / (ends[k] - q["start"])
    pos = U(q["from"]).lerp(U(q["to"]), u)
    s.frame_set(int(at * 30) + 1)
    outside.location.y = (SPEED * at) % L
    cam.location, cam.data.lens = pos, q["lens"]
    cam.rotation_euler = (U(q["look"]) - pos).to_track_quat("-Z", "Y").to_euler()
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = (U(q["focus"]) - pos).length
    cam.data.dof.aperture_fstop = 2.8
    bpy.data.objects["Phone_Screen"].data.materials[0] = black if T["answer"] - .1 < at < T["hangUp"] - .02 else M["Phone_Screen"] if at < T["answer"] else ended
    speaking = any(l["speaker"] == "GARETH" and l["start"] < at < l["end"] for l in T["lines"])
    for o in ("Gareth", "Mouth_Inside", "Mouth_Teeth"):
        for shape, v in (("Open", .55), ("Wide", .3)):
            bpy.data.objects[o].data.shape_keys.key_blocks[shape].value = v if speaking else 0
    s.render.filepath = os.path.join(OUT, f"shot_{i + 1:02d}.png")
    bpy.ops.render.render(write_still=True)
