"""
Renders still shots of Lundown with Cycles: the city, the street set, the river, the cars and Big G,
lit for day, dusk and a wet night. These are offline renders of the game's own assets, for the README and
for checking the look; they are not captures from the Unity player.

    blender -b -P Tools/Blender/render_shots.py -- <project root> <lundown.blend> <out dir> [shot ...]

<lundown.blend> comes from lundown_city.py --blend. Shots: aerial, avenue, night, finance, overview.
"""
import json
import math
import os
import random
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
ROOT, BLEND, OUT = argv[0], argv[1], argv[2]
WANTED = argv[3:] or ["aerial", "avenue", "night", "finance", "overview"]
ASSETS = os.path.join(ROOT, "Assets/_BigG")
TEX = os.path.join(ASSETS, "Textures")

bpy.ops.wm.open_mainfile(filepath=BLEND)
scene = bpy.context.scene
rng = random.Random(7)


# ----------------------------------------------------------------------------- materials

def image(path, colour=True):
    img = bpy.data.images.load(path, check_existing=True)
    if not colour:
        img.colorspace_settings.name = "Non-Color"
    return img


def material(name, colour=(0.5, 0.5, 0.5), rough=0.5, metal=0.0, albedo=None, normal=None, glow=None, glow_colour=None,
             strength_key=None, coat=0.0):
    """A Principled material; glow is an emission image or colour whose strength the lighting sets later."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*colour, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.04
    if albedo:
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = image(albedo)
        nt.links.new(t.outputs[0], b.inputs["Base Color"])
    if normal:
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = image(normal, False)
        n = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(t.outputs[0], n.inputs[1])
        nt.links.new(n.outputs[0], b.inputs["Normal"])
    if glow:
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = image(glow)
        nt.links.new(t.outputs[0], b.inputs["Emission Color"])
    if glow_colour:
        b.inputs["Emission Color"].default_value = (*glow_colour, 1)
    if strength_key:
        m[strength_key] = 1
        b.inputs["Emission Strength"].default_value = 0.0
    return m


def lin(r, g, b):
    return (r ** 2.2, g ** 2.2, b ** 2.2)


def T(name):
    return os.path.join(TEX, name)


SET = {
    "St_BrickStock": lambda: material("set_BrickStock", rough=0.85, albedo=T("Brick_Stock.jpg"), normal=T("Brick_Normal.png")),
    "St_BrickRed": lambda: material("set_BrickRed", rough=0.85, albedo=T("Brick_Red.jpg"), normal=T("Brick_Normal.png")),
    "St_Road": lambda: bpy.data.materials["Road"],
    "St_Pavement": lambda: bpy.data.materials["Quay"],
    "St_Kerb": lambda: bpy.data.materials["Quay"],
    "Quay_Ground": lambda: bpy.data.materials["Quay"],
    "Quay_Coping": lambda: bpy.data.materials["Quay"],
    "St_Stucco": lambda: material("set_Stucco", (.42, .40, .36), 0.75),
    "St_Trim": lambda: material("set_Trim", (.62, .61, .57), 0.5),
    "St_WinDark": lambda: material("set_WinDark", (.008, .01, .013), 0.06),
    "St_WinLit": lambda: material("set_WinLit", (.01, .01, .01), 0.2, glow=T("Windows_Lit.png"), strength_key="night_emission"),
    "St_ShopIn": lambda: material("set_ShopIn", (.02, .02, .02), 0.3, glow=T("Shop_Interiors.png"), strength_key="shop"),
    "St_Sign": lambda: material("set_Sign", rough=0.5, albedo=T("Shop_Signs.png")),
    "St_GhostSigns": lambda: material("set_Ghost", rough=0.8, albedo=T("Ghost_Signs.jpg")),
    "St_Nameplates": lambda: material("set_Names", rough=0.5, albedo=T("Street_Name.png")),
    "St_Slate": lambda: material("set_Slate", (.035, .04, .05), 0.5),
    "St_DoorA": lambda: material("set_DoorA", (.02, .06, .16), 0.3),
    "St_DoorB": lambda: material("set_DoorB", (.24, .012, .012), 0.3),
    "St_DoorC": lambda: material("set_DoorC", (.012, .012, .014), 0.25),
    "St_ShopFrameG": lambda: material("set_FrameG", (.012, .07, .045), 0.3),
    "St_ShopFrameR": lambda: material("set_FrameR", (.24, .012, .012), 0.3),
    "St_ShopFrameB": lambda: material("set_FrameB", (.012, .012, .014), 0.25),
    "St_Pot": lambda: material("set_Pot", (.24, .09, .05), 0.85),
    "St_AwnR": lambda: material("set_AwnR", (.35, .02, .02), 0.7),
    "St_AwnG": lambda: material("set_AwnG", (.03, .16, .10), 0.7),
    "St_LinesWhite": lambda: bpy.data.materials["PaintWhite"],
    "St_LinesYellow": lambda: bpy.data.materials["PaintYellow"],
    "St_Lanterns": lambda: material("set_Lantern", (.3, .2, .1), 0.3, glow_colour=(1, .62, .3), strength_key="lamp"),
    "St_Beacons": lambda: material("set_Beacon", (.3, .15, .02), 0.3, glow_colour=(1, .45, .05), strength_key="lamp"),
    "St_PillarBox": lambda: material("set_PillarBox", (.5, .01, .008), 0.3),
    "St_Benches": lambda: material("set_Bench", (.10, .055, .03), 0.55),
    "St_Iron": lambda: material("set_Iron", (.012, .016, .018), 0.3, 0.3),
    "Quay_Ironwork": lambda: material("set_Iron2", (.012, .016, .018), 0.3, 0.3),
    "Lamp_Globes": lambda: material("set_Globes", (.4, .3, .2), 0.2, glow_colour=(1, .64, .32), strength_key="lamp"),
    "PhoneBox_Frame": lambda: material("set_Phone", (.5, .01, .008), 0.3),
    "PhoneBox_Glass": lambda: material("set_PhoneGlass", (.05, .05, .05), 0.2, glow=T("Phone_Interior.png"), strength_key="shop"),
    "PhoneBox_Sign": lambda: material("set_PhoneSign", rough=0.4, albedo=T("Phone_Sign.png")),
    "Water": lambda: bpy.data.materials["Water"],
    "City_Buildings": lambda: backdrop("bd_City", (.30, .31, .34), T("City_Windows.png")),
    "City_Towers": lambda: backdrop("bd_Towers", (.36, .42, .50), T("Glass_Tower.png")),
    "City_Dark": lambda: backdrop("bd_Dark", (.26, .27, .30), None),
    "Landmark_Stone": lambda: backdrop("bd_Stone", (.55, .50, .42), T("Landmark_Stone.png"), base_from_map=True),
    "Landmark_Roofs": lambda: backdrop("bd_Roofs", (.20, .22, .25), None),
    "London_Dome": lambda: backdrop("bd_Dome", (.30, .34, .38), None),
    "Clock_Faces": lambda: backdrop("bd_Clock", (.8, .78, .7), T("Clock_Face.png"), base_from_map=True),
    "Bridge_Steel": lambda: backdrop("bd_Bridge", (.12, .28, .42), None),
    "Wheel_Rim": lambda: backdrop("bd_Wheel", (.7, .75, .8), None, glow_colour=(.4, .55, 1)),
    "Wheel_Spokes": lambda: backdrop("bd_Spokes", (.5, .52, .56), None),
    "Dots_Amber": lambda: backdrop("bd_DotA", (.2, .1, .02), None, glow_colour=(1, .5, .15)),
    "Dots_White": lambda: backdrop("bd_DotW", (.3, .3, .3), None, glow_colour=(1, 1, 1)),
    "Dots_Wheel": lambda: backdrop("bd_DotWh", (.2, .3, .5), None, glow_colour=(.4, .55, 1)),
    "Dots_Red": lambda: backdrop("bd_DotR", (.3, .02, .02), None, glow_colour=(1, .05, .03)),
}


def backdrop(name, day, glow_map, base_from_map=False, glow_colour=None):
    """The skyline across the river: hazy facades by day, lit windows by night."""
    m = material(name, day, 0.7, glow=glow_map, glow_colour=glow_colour, strength_key="night_emission")
    if glow_map and base_from_map:
        nt = m.node_tree
        tex = [n for n in nt.nodes if n.type == "TEX_IMAGE"][0]
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs[0].default_value = 0.85
        mix.inputs[6].default_value = (*day, 1)
        nt.links.new(tex.outputs[0], mix.inputs[7])
        nt.links.new(mix.outputs[2], nt.nodes["Principled BSDF"].inputs["Base Color"])
    return m


def dress_set():
    made = {}
    for ob in bpy.data.objects:
        if ob.type != "MESH" or ob.name not in SET:
            continue
        if ob.name not in made:
            made[ob.name] = SET[ob.name]()
        ob.data.materials.clear()
        ob.data.materials.append(made[ob.name])


# ----------------------------------------------------------------------------- Big G and the cars

def import_bigg():
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=os.path.join(ASSETS, "Characters/BigG/BigG.fbx"))
    new = [o for o in bpy.data.objects if o not in before]
    arm = [o for o in new if o.type == "ARMATURE"][0]
    mesh = [o for o in new if o.type == "MESH"][0]
    C = os.path.join(ASSETS, "Characters/BigG/")
    m = material("BigG", rough=0.5, albedo=C + "BigG_BaseColor.png", normal=C + "BigG_Normal.png")
    nt = m.node_tree
    mask = nt.nodes.new("ShaderNodeTexImage")
    mask.image = image(C + "BigG_MetallicSmoothness.png", False)
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    nt.links.new(mask.outputs["Alpha"], inv.inputs[1])
    nt.links.new(inv.outputs[0], nt.nodes["Principled BSDF"].inputs["Roughness"])
    mesh.data.materials.clear()
    mesh.data.materials.append(m)
    arm.hide_render = True
    return arm, mesh


def pose_bigg(arm, clip, frame):
    """Poses one copy of him on a frame of a clip. Each copy keeps its own action, offset so they're out of step."""
    action = [a for a in bpy.data.actions if a.name.endswith("|" + clip)][0].copy()
    arm.animation_data_create()
    arm.animation_data.action = action
    if hasattr(arm.animation_data, "action_slot") and action.slots:
        arm.animation_data.action_slot = action.slots[0]
    shift = frame - 1
    curves = []
    for layer in getattr(action, "layers", []):
        for strip in layer.strips:
            for bag in strip.channelbags:
                curves.extend(bag.fcurves)
    if not curves:
        curves = list(action.fcurves)
    for curve in curves:
        if not curve.data_path.startswith("pose.bones"):
            # The clips also key the rig object itself; leave its placement to the shot.
            curve.mute = True
            continue
        for key in curve.keyframe_points:
            key.co.x -= shift
            key.handle_left.x -= shift
            key.handle_right.x -= shift
    scene.frame_set(1)


def face(ob, x, y, z, heading):
    """Place something that faces -Y (the cars and Big G) so it faces along the heading, in degrees from +Y."""
    ob.location = (x, y, z)
    ob.rotation_euler = (0, 0, math.radians(heading) + math.pi)


CAR_COLOURS = [lin(.08, .08, .09), lin(.72, .72, .74), lin(.42, .43, .46), lin(.86, .86, .84), lin(.06, .10, .22), lin(.40, .04, .04),
               lin(.15, .22, .16), lin(.55, .45, .30), lin(.20, .30, .45), lin(.62, .18, .05)]
OWN = {"Cab": lin(.025, .025, .028), "Van": lin(.82, .82, .80)}


def import_cars():
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=os.path.join(ASSETS, "Vehicles/Vehicles.fbx"))
    new = [o for o in bpy.data.objects if o not in before]
    templates = {o.name: o for o in new if o.parent is None}
    mats = {
        "Glass": material("car_Glass", (.01, .012, .015), 0.03),
        "Trim": material("car_Trim", (.02, .02, .022), 0.5),
        "Chrome": material("car_Chrome", (.8, .8, .82), 0.08, 1.0),
        "Head": material("car_Head", (.8, .8, .78), 0.05, glow_colour=(1, .95, .85), strength_key="headlamp"),
        "Tail": material("car_Tail", (.35, .01, .01), 0.1, glow_colour=(1, .03, .02), strength_key="taillamp"),
        "Plate": material("car_Plate", (.85, .8, .2), 0.4),
        "Rubber": material("car_Rubber", (.025, .025, .025), 0.8),
        "Rim": material("car_Rim", (.55, .56, .58), 0.25, 1.0),
        "TaxiSign": material("car_Sign", (.9, .55, .1), 0.3, glow_colour=(1, .6, .15), strength_key="taillamp"),
    }
    for root in templates.values():
        root.location = (0, 0, -1000)
        root.rotation_euler = (0, 0, 0)
        for o in root.children_recursive:
            if o.type != "MESH":
                continue
            for i, slot in enumerate(o.data.materials):
                key = slot.name.split(".")[0]
                if key in mats:
                    o.data.materials[i] = mats[key]
    return templates


placed_cars = []


def place_car(templates, kind, x, y, heading, colour=None):
    template = templates[kind]
    root = template.copy()
    scene.collection.objects.link(root)
    placed_cars.append(root)
    paint = material(f"car_Paint_{len(bpy.data.materials)}", OWN.get(kind, colour or rng.choice(CAR_COLOURS)), 0.18, 0.4, coat=1.0)

    def clone(src, parent):
        ob = src.copy()
        ob.parent = parent
        scene.collection.objects.link(ob)
        if ob.name.split(".")[0].endswith("_Paint"):
            ob.data = ob.data.copy()
            ob.data.materials.clear()
            ob.data.materials.append(paint)
        for c in src.children:
            clone(c, ob)

    for child in template.children:
        clone(child, root)
    face(root, x, y, 0.0, heading)
    return root


def lanes_near(cx, cy, radius):
    """Lanes from the game's own data, turned back into modelling coordinates."""
    data = json.load(open(os.path.join(ASSETS, "Environment/City/Lundown.json")))
    out = []
    for lane in data["lanes"]:
        if lane["turn"]:
            continue
        p = lane["p"]
        pts = [(-p[i], -p[i + 2]) for i in range(0, len(p), 3)]
        if any(math.hypot(x - cx, y - cy) < radius for x, y in pts):
            out.append(pts)
    return out


def traffic(templates, cx, cy, radius, count, avoid=()):
    kinds = ["Hatch"] * 3 + ["Saloon"] * 3 + ["Cab"] * 2 + ["Van"] + ["Sports"]
    placed = []
    for pts in lanes_near(cx, cy, radius):
        (ax, ay), (bx, by) = pts[0], pts[-1]
        L = math.hypot(bx - ax, by - ay)
        d = rng.uniform(4, 14)
        while d < L - 4 and len(placed) < count:
            x, y = ax + (bx - ax) * d / L, ay + (by - ay) * d / L
            if math.hypot(x - cx, y - cy) < radius and all(math.hypot(x - px, y - py) > 9 for px, py in placed + list(avoid)):
                heading = math.degrees(math.atan2(-(bx - ax), by - ay))
                place_car(templates, rng.choice(kinds), x, y, heading)
                placed.append((x, y))
            d += rng.uniform(14, 40)
    return placed


def rain(camera, count=2600, near=1.5, far=26.0):
    """Streaks of rain in front of the camera, caught by the lamps."""
    m = material("rain", (.8, .85, .95), 0.1)
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Alpha"].default_value = 0.22
    b.inputs["Emission Color"].default_value = (.75, .8, .9, 1)
    b.inputs["Emission Strength"].default_value = 0.35
    verts, faces = [], []
    forward = camera.matrix_world.to_3x3() @ Vector((0, 0, -1))
    right = camera.matrix_world.to_3x3() @ Vector((1, 0, 0))
    for i in range(count):
        d = near + (far - near) * rng.random() ** 1.6
        spread = d * 0.75
        c = camera.location + forward * d + right * rng.uniform(-spread, spread) + Vector((0, 0, rng.uniform(-1.5, 5.5)))
        c.z = max(c.z, 0.2)
        tilt = Vector((0.08, 0.03, -1)).normalized() * rng.uniform(0.35, 0.6)
        w = right * 0.0035
        k = len(verts)
        verts += [c - w, c + w, c + w + tilt, c - w + tilt]
        faces.append((k, k + 1, k + 2, k + 3))
    me = bpy.data.meshes.new("rain")
    me.from_pydata([tuple(v) for v in verts], [], faces)
    ob = bpy.data.objects.new("rain", me)
    ob.data.materials.append(m)
    ob.visible_shadow = False
    scene.collection.objects.link(ob)
    return ob


# ----------------------------------------------------------------------------- light and camera

def world(kind, strength=1.0, elevation=20.0, azimuth=200.0):
    w = bpy.data.worlds.new(kind)
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes["Background"]
    if kind == "night":
        tex = nt.nodes.new("ShaderNodeTexEnvironment")
        tex.image = image(T("Sky.png"))
        nt.links.new(tex.outputs[0], bg.inputs[0])
    else:
        sky = nt.nodes.new("ShaderNodeTexSky")
        sky.sky_type = "NISHITA"
        sky.sun_disc = False
        sky.sun_elevation = math.radians(elevation)
        sky.sun_rotation = math.radians(azimuth)
        sky.air_density = 1.4
        sky.dust_density = 2.5
        nt.links.new(sky.outputs[0], bg.inputs[0])
    bg.inputs[1].default_value = strength
    w.mist_settings.start = 40
    w.mist_settings.depth = 2600
    w.mist_settings.falloff = "QUADRATIC"
    scene.world = w


def sun(elevation, azimuth, strength, colour, angle=1.0):
    light = bpy.data.lights.get("render_sun") or bpy.data.lights.new("render_sun", "SUN")
    ob = bpy.data.objects.get("render_sun") or bpy.data.objects.new("render_sun", light)
    if ob.name not in scene.collection.objects:
        scene.collection.objects.link(ob)
    light.energy = strength
    light.color = colour
    light.angle = math.radians(angle)
    toward = Vector((math.sin(math.radians(azimuth)) * math.cos(math.radians(elevation)),
                     math.cos(math.radians(azimuth)) * math.cos(math.radians(elevation)),
                     math.sin(math.radians(elevation))))
    ob.rotation_euler = toward.to_track_quat("Z", "Y").to_euler()
    ob.hide_render = strength <= 0


def glow(night, shops, lamps, heads=0.0, tails=0.0):
    for name in ("SignalAmber", "SignalGreen"):
        if name in bpy.data.materials:
            bpy.data.materials[name]["lamp"] = 0
            del bpy.data.materials[name]["lamp"]
    for m in bpy.data.materials:
        if not m.use_nodes or "Principled BSDF" not in m.node_tree.nodes:
            continue
        b = m.node_tree.nodes["Principled BSDF"]
        for key, value in (("night_emission", night), ("shop", shops), ("lamp", lamps), ("headlamp", heads), ("taillamp", tails)):
            if key in m:
                b.inputs["Emission Strength"].default_value = value


def street_lights(radius_centre, radius, colour=(1, .78, .5), power=900):
    """Real lights at the lamps near the shot (the game does the same with its pool of street lights)."""
    for ob in [o for o in bpy.data.objects if o.name.startswith("render_lamp")]:
        bpy.data.objects.remove(ob)
    cx, cy = radius_centre
    for ob in bpy.data.objects:
        kind = ob.name.split(".")[0]
        if kind not in ("StreetLamp", "RiverLamp") or ob.users_collection[0].name != "Placed":
            continue
        if not ob.name.split(".")[0] == kind or math.hypot(ob.location.x - cx, ob.location.y - cy) > radius:
            continue
        if kind == "StreetLamp" and not any(s.name.startswith("LampGlow") for s in ob.data.materials):
            continue
        if kind == "RiverLamp" and not any(s.name.startswith("LanternGlow") for s in ob.data.materials):
            continue
        yaw = ob.rotation_euler.z
        reach = 1.7 if kind == "StreetLamp" else 0.0
        h = 7.55 if kind == "StreetLamp" else 3.9
        at = ob.location + Vector((math.cos(yaw) * reach, math.sin(yaw) * reach, h))
        light = bpy.data.lights.new("render_lamp", "SPOT" if kind == "StreetLamp" else "POINT")
        light.energy = power if kind == "StreetLamp" else power * 0.25
        light.color = colour
        light.shadow_soft_size = 0.25
        if kind == "StreetLamp":
            light.spot_size = math.radians(135)
            light.spot_blend = 0.6
        lo = bpy.data.objects.new("render_lamp", light)
        lo.location = at
        lo.rotation_euler = (0, 0, 0)
        scene.collection.objects.link(lo)


def point(at, power, colour, size=0.3):
    light = bpy.data.lights.new("render_lamp", "POINT")
    light.energy = power
    light.color = colour
    light.shadow_soft_size = size
    ob = bpy.data.objects.new("render_lamp", light)
    ob.location = at
    scene.collection.objects.link(ob)
    return ob


def camera(at, look, lens=28):
    cam = bpy.data.objects.get("render_cam")
    if not cam:
        cam = bpy.data.objects.new("render_cam", bpy.data.cameras.new("render_cam"))
        scene.collection.objects.link(cam)
    cam.location = at
    cam.rotation_euler = (Vector(look) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    cam.data.clip_start = 0.1
    cam.data.clip_end = 8000
    scene.camera = cam
    return cam


def finish(haze, bloom, exposure=0.0, look="AgX - Medium High Contrast"):
    """Aerial haze from the mist pass, and a soft bloom on the lights."""
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = look
    except TypeError:
        pass
    scene.view_settings.exposure = exposure
    scene.view_layers[0].use_pass_mist = True
    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    comp = nt.nodes.new("CompositorNodeComposite")
    mix = nt.nodes.new("CompositorNodeMixRGB")
    mix.blend_type = "MIX"
    mix.inputs[2].default_value = (*haze[:3], 1)
    amount = nt.nodes.new("CompositorNodeMath")
    amount.operation = "MULTIPLY"
    amount.inputs[1].default_value = haze[3]
    nt.links.new(rl.outputs["Mist"], amount.inputs[0])
    nt.links.new(amount.outputs[0], mix.inputs[0])
    nt.links.new(rl.outputs["Image"], mix.inputs[1])
    last = mix.outputs[0]
    if bloom > 0:
        g = nt.nodes.new("CompositorNodeGlare")
        g.glare_type = "FOG_GLOW"
        g.quality = "HIGH"
        g.threshold = 1.0
        g.size = 8
        g.mix = -1 + bloom
        nt.links.new(last, g.inputs[0])
        last = g.outputs[0]
    nt.links.new(last, comp.inputs[0])


def render(name, samples, width=1920, height=1080):
    if os.environ.get("PREVIEW"):
        width, height, samples = width // 3, height // 3, max(8, samples // 8)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 5
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 3
    scene.cycles.transmission_bounces = 4
    scene.cycles.transparent_max_bounces = 12
    scene.cycles.sample_clamp_indirect = 4.0
    scene.cycles.caustics_reflective = False
    scene.cycles.caustics_refractive = False
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.filepath = os.path.join(OUT, name + ".png")
    bpy.ops.render.render(write_still=True)
    print("rendered", scene.render.filepath)


def clear_extras():
    """Each shot starts from the bare city: no lamps, rain, cars or extra people from the one before."""
    for ob in [o for o in bpy.data.objects if o.name.startswith(("render_lamp", "rain"))]:
        bpy.data.objects.remove(ob)
    for root in placed_cars:
        for ob in list(root.children_recursive) + [root]:
            bpy.data.objects.remove(ob)
    placed_cars.clear()
    if "crowd" in globals():
        extra_people([])


# ----------------------------------------------------------------------------- the shots

dress_set()
os.makedirs(OUT, exist_ok=True)
cars = import_cars()
bigg, bigg_mesh = import_bigg()
others = []


crowd = [import_bigg() for _ in range(3)]


def extra_people(spots, clip="Walk"):
    """Lundoners: in game they share Big G's model (tinted). Here, more copies of him, out of step."""
    for k, (arm, mesh) in enumerate(crowd):
        if k < len(spots):
            x, y, heading = spots[k]
            face(arm, x, y, 0.15, heading)
            pose_bigg(arm, clip, 1 + 7 * k)
        else:
            arm.location = (0, 0, -1000)


if "aerial" in WANTED:
    # Dusk over the river, looking across to the finance district's towers.
    clear_extras()
    world("day", 0.55, elevation=2.5, azimuth=300)
    sun(3.5, 300, 2.2, (1.0, .55, .3), angle=1.5)
    glow(night=1.2, shops=2.0, lamps=8.0, heads=6, tails=4)
    street_lights((360, -120), 380, power=700)
    traffic(cars, 330, -60, 260, 40)
    face(bigg, -1.0, -103, 0.05, 180)
    camera((150, 150, 70), (470, -210, 70), lens=30)
    finish((0.42, 0.30, 0.30, 0.55), bloom=0.35, exposure=0.6)
    render("lundown_dusk_aerial", 64, 1600, 900)

if "avenue" in WANTED:
    # Mid-morning on the main road through Monument Mile, Big G on the pavement, traffic coming through.
    clear_extras()
    world("day", 0.5, elevation=38, azimuth=145)
    sun(38, 145, 4.2, (1.0, .95, .88), angle=1.0)
    glow(night=0.0, shops=0.6, lamps=0.0)
    face(bigg, 270.6, -136.0, 0.15, 12)
    pose_bigg(bigg, "Walk", 8)
    traffic(cars, 262, -170, 120, 16, avoid=[(266, -130)])
    extra_people([(250.8, -175, 0), (271.0, -190, 180), (249.6, -205, 10)])
    camera((268.2, -127.5, 1.75), (262.0, -190.0, 6.0), lens=26)
    finish((0.62, 0.68, 0.76, 0.6), bloom=0.0, exposure=0.15)
    render("lundown_day_avenue", 48, 1600, 900)

if "night" in WANTED:
    # Threadneedless Street at night in the rain: the game's opening scene, now with the city beyond.
    clear_extras()
    world("night", 0.25)
    sun(30, 30, 0.0, (1, 1, 1))
    glow(night=2.0, shops=2.4, lamps=12.0, heads=14, tails=8)
    for (x, y) in ((4.15, -24), (-4.15, -39.5), (4.15, -55), (-4.15, -70.5), (4.15, -86), (-4.15, -101.5), (-12.5, -11.2), (12.5, -11.2)):
        point((x - math.copysign(0.35, x), y, 4.4), 260, (1, .68, .37), 0.2)
    for (x, y) in ((-5.3, -98), (-5.3, -91.6), (-5.3, -74.5), (-5.3, -68.3), (-5.3, -62.1), (-5.3, -38.9), (-5.3, -32.3),
                   (5.3, -34), (5.3, -40.4), (5.3, -68.75), (5.3, -75.05), (5.3, -81.35), (5.3, -98.95)):
        point((x, y, 2.0), 90, (1, .86, .68), 0.6)
    street_lights((0, -60), 160, power=600)
    face(bigg, -1.1, -101.0, 0.05, 195)
    pose_bigg(bigg, "Walk", 3)
    place_car(cars, "Cab", 1.9, -86.0, 180)
    place_car(cars, "Saloon", -1.9, -62.0, 0, lin(.40, .04, .04))
    cam = camera((0.4, -108.5, 1.55), (-1.6, -60.0, 3.2), lens=32)
    rain(cam)
    finish((0.05, 0.06, 0.08, 0.35), bloom=0.55, exposure=0.9)
    render("lundown_night_rain", 128, 1600, 900)

if "finance" in WANTED:
    # Golden hour at the foot of the Splinter.
    clear_extras()
    world("day", 0.7, elevation=3, azimuth=215)
    sun(5, 215, 3.4, (1.0, .62, .34), angle=1.2)
    glow(night=0.5, shops=1.2, lamps=0.0)
    face(bigg, 397.4, -301.0, 0.15, 200)
    pose_bigg(bigg, "Run", 4)
    traffic(cars, 390, -300, 90, 10, avoid=[(397, -301)])
    camera((392.0, -314.5, 1.5), (446.0, -236.0, 58.0), lens=16)
    finish((0.80, 0.56, 0.40, 0.45), bloom=0.15, exposure=0.2, look="AgX - Punchy")
    render("lundown_finance_golden", 48, 1600, 900)

if "overview" in WANTED:
    # The whole city from the southern hills, early afternoon.
    clear_extras()
    world("day", 0.5, elevation=34, azimuth=170)
    sun(34, 170, 4.0, (1.0, .95, .88))
    glow(night=0.0, shops=0.4, lamps=0.0)
    for ob in bpy.data.objects:
        if ob.name.startswith(("City_", "Landmark_", "London_", "Clock_", "Bridge_", "Wheel_", "Dots_")):
            ob.hide_render = True   # the painted-flat skyline across the river is only meant to be seen from the street
    camera((-420, -1180, 330), (90, -260, 0), lens=30)
    finish((0.64, 0.70, 0.78, 0.7), bloom=0.0, exposure=0.1)
    render("lundown_overview", 32, 1600, 900)
