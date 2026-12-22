"""
Finds the clothes in the Gareth, Josiah and Peter textures so that Citizens can wear any colour.

    pip install bpy numpy pillow scipy
    python Tools/Blender/citizen_attire.py <project root> [Gareth|Josiah|Peter ...]

The clothes are painted into one texture per body, so nothing in the models says "this is the jacket".
Each texel is placed on the body (the mesh is rasterised into its own UVs), then sorted by where it
sits, which bone moves it and what colour it was. Two files per body go in Characters/Citizens:

    <Body>_Citizen_BaseColor.png  skin, hair and shoes as they were; the clothes turned to grey shading
                                  that averages 0.5, so shader colour x texture x 2 is the colour asked for
    <Body>_Citizen_Attire.png     R jacket, G trousers, B shirt, A tie

The story characters' own textures are only read. The clothes' own average colours are printed, and
CitizenBuilder.cs repeats them as each body's defaults.
"""
import os
import sys

import bpy
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

ROOT = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
CHARACTERS = os.path.join(ROOT, "Assets/_BigG/Characters")
BODIES = {"Gareth": ("Gareth/GarethTrain.fbx", "Gareth/Suit"),
          "Josiah": ("Josiah/Josiah.fbx", "Josiah/Josiah"),
          "Peter": ("Peter/Peter.fbx", "Peter/Peter")}
SIZE = 1024
JACKET, TROUSERS, SHIRT, TIE = range(4)


def linear(c): return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
def srgb(c): return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.clip(c, 0, None) ** (1 / 2.4) - 0.055)


def body(name):
    """Vertices in metres, triangles, UVs per corner, normals, and how much each part of the skeleton owns."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=os.path.join(CHARACTERS, BODIES[name][0]), use_anim=False)
    obj = bpy.data.objects[name]
    mesh = obj.data
    mesh.calc_loop_triangles()
    turn = np.array(obj.matrix_world)[:3, :3]
    verts = np.array([v.co[:] for v in mesh.vertices]) @ turn.T
    normals = np.array([v.normal[:] for v in mesh.vertices]) @ turn.T
    normals /= np.linalg.norm(normals, axis=1, keepdims=True) + 1e-9
    tris = np.array([t.vertices[:] for t in mesh.loop_triangles])
    uvs = np.array([u.uv[:] for u in mesh.uv_layers[0].data])[np.array([t.loops[:] for t in mesh.loop_triangles])]
    part = {}
    for g in obj.vertex_groups:
        n = g.name
        part[g.index] = 0 if n in ("Neck", "Head") else 1 if "Hand" in n else 2 if "Arm" in n else 3 if "Leg" in n else 4 if "Foot" in n or "Toes" in n else 5
    owns = np.zeros((len(verts), 6), np.float32)
    for v in mesh.vertices:
        for g in v.groups:
            owns[v.index, part[g.group]] += g.weight
    return tris, uvs, np.hstack([verts, normals, owns])


def raster(tris, uvs, data):
    """Every texel's place on the body: x y z, normal, and how much the head, hands, arms, legs, feet and torso move it."""
    out = np.full((SIZE, SIZE, data.shape[1]), np.nan, np.float32)
    for t, p in zip(tris, uvs * [SIZE, -SIZE] + [0, SIZE]):
        x0, y0 = np.maximum(np.floor(p.min(0) - .5).astype(int), 0)
        x1, y1 = np.minimum(np.ceil(p.max(0) + .5).astype(int), SIZE)
        (ax, ay), (bx, by), (cx, cy) = p
        area = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if x1 <= x0 or y1 <= y0 or abs(area) < 1e-9:
            continue
        X, Y = np.meshgrid(np.arange(x0, x1) + .5, np.arange(y0, y1) + .5)
        u = ((by - cy) * (X - cx) + (cx - bx) * (Y - cy)) / area
        v = ((cy - ay) * (X - cx) + (ax - cx) * (Y - cy)) / area
        w = 1 - u - v
        inside = (u >= -.02) & (v >= -.02) & (w >= -.02)
        if inside.any():
            out[y0:y1, x0:x1][inside] = np.stack([u[inside], v[inside], w[inside]], 1) @ data[t]
    return out


def between(v, points):
    xs, ys = zip(*points)
    return np.interp(v, xs, ys)


def sort(name, at, colour):
    x, y, z, _, ny, _ = (at[..., i] for i in range(6))
    hand, arm = at[..., 7], at[..., 8]
    r, g, b = (colour[..., i] for i in range(3))
    on = ~np.isnan(x)
    lum = .3 * r + .59 * g + .11 * b
    front = ny < 0
    skin = (r > b * 1.22 + 6) & (r > 58)
    sleeve = on & (arm + hand > .5)
    trunk = on & ~sleeve & (z > .3)

    if name == "Peter":
        cuff = .85
        jacket = (trunk & (z > 1.043) & (z < 1.615) | sleeve & (z > cuff)) & ~skin & (lum < 85)
        trousers = on & ~sleeve & (z < .985) & (z > np.where(y < .03, .108, .09)) & ~skin & (lum < 75)
        return [jacket, trousers, np.zeros_like(on), np.zeros_like(on)]

    if name == "Gareth":
        # the hem, then the two curved front edges climbing to the button
        hem = np.where(front, between(np.abs(x + .004), [(0, 1.045), (.012, 1.03), (.04, .955), (.07, .885), (.1, .86), (.3, .86)]), .864)
        cuff, tie_x, tie_w, knot, tie_low = .905, -.002, .031, 1.535, 1.2
    else:
        hem = np.where(front, between(np.abs(x), [(0, 1.112), (.012, 1.09), (.03, 1.02), (.055, .93), (.08, .865), (.1, .843), (.3, .85)]), .861)
        cuff, tie_x, tie_w, knot, tie_low = .925, 0, .036, 1.535, 1.0
    blue = (b > r * 1.08) | (g > r * 1.15)
    bright = lum > (74 if name == "Gareth" else 80)
    tie = trunk & front & (np.abs(x - tie_x) < tie_w) & (z > tie_low) & (z < knot) & ~bright & ~skin & (z > (1.045 if name == "Gareth" else 1.0))
    if name == "Josiah":
        tie &= (g > r * 1.35) & (g - r > 8)
    else:
        tie &= blue & (np.abs(x - .003) < (z - 1.212) * .3)  # narrowing to where the jacket closes
    shirt = on & bright & ~skin & ((trunk & (z > 1.0) & (z < 1.6) & front) | (trunk & (z > 1.46) & (z < 1.64)) | (sleeve & (z < .96) & (z > .86)))
    # Josiah's shoes are a neutral black and his trousers are not, which finds his hems exactly
    hems = (z > .135) | ((z > np.where(y < .03, .113, .096)) if name == "Gareth" else (z > .078) & (b > g * 1.25))
    belt = trunk & (z > .985) & (z < 1.04) & front & (np.abs(x) < .1) & (z < hem)
    jacket = ((trunk & (z > hem) & (z < 1.613)) | (sleeve & (z > cuff))) & ~skin & ~bright & ~tie
    trousers = on & ~sleeve & (z <= hem) & hems & (z < .99) & ~skin & (lum < 75) & ~belt
    return [jacket, trousers, shirt, tie]


def tidy(mask, on, least):
    """Fills pinholes, drops specks, and never leaves the body's own islands."""
    m = ndi.binary_closing(mask, iterations=2) & on
    lab, n = ndi.label(m)
    if n:  # a small lump is a speck, unless it is most of a small island
        islands, _ = ndi.label(on)
        whole = np.bincount(islands.ravel())[islands]
        size = np.bincount(lab.ravel())
        big = size >= np.minimum(least, .5 * ndi.minimum(whole, lab, np.arange(n + 1)))
        big[0] = False
        m = big[lab]
    holes, n = ndi.label(~m & on)
    if n:
        small = np.bincount(holes.ravel()) < least
        small[0] = False
        m = m | (small[holes] & ndi.binary_dilation(mask, iterations=3))
    return m


def make(name):
    source = Image.open(os.path.join(CHARACTERS, BODIES[name][1] + "_BaseColor.png")).convert("RGB")
    small = np.asarray(source.resize((SIZE, SIZE), Image.LANCZOS)).astype(np.float32)
    at = raster(*body(name))
    on = ~np.isnan(at[..., 0])
    seen = np.stack([ndi.gaussian_filter(small[..., i], .8) for i in range(3)], -1)
    with np.errstate(invalid="ignore"):
        masks = sort(name, at, seen)
    masks = [tidy(m, on, least) for m, least in zip(masks, (60, 60, 24, 24))]
    taken = np.zeros_like(on)
    for i in (TIE, SHIRT, JACKET, TROUSERS):  # the smaller piece wins where two claim a texel
        masks[i] &= ~taken
        taken |= masks[i]

    # shadow lines and slivers between two pieces belong to whichever is nearest on the body
    z, lum = at[..., 2], seen @ [.3, .59, .11]
    with np.errstate(invalid="ignore"):
        spare = on & ~taken & (z > .13) & (z < 1.6) & ~((z > .98) & (z < 1.045) & (at[..., 6 + 2] < .5)) & (lum < 60) & (at[..., 6 + 1] < .8)
    pieces = np.argmax(np.stack(masks, -1), -1)
    away, near = cKDTree(at[taken][:, :3]).query(at[spare][:, :3], distance_upper_bound=.02)
    found = np.isfinite(away)
    rows = np.argwhere(spare)[found]
    which = pieces[taken][near[found]]
    for i in range(4):
        masks[i][tuple(rows[which == i].T)] = True

    lin = linear(small / 255)
    grey = lin @ [.2126, .7152, .0722]
    base = lin.copy()
    weights = []
    for i, m in enumerate(masks):
        label = ("jacket", "trousers", "shirt", "tie")[i]
        if m.any():
            mean = np.median(lin[m], 0)
            shade = np.clip(grey / max(np.median(grey[m]), 1e-4), .02, 6) ** (.75 if i != SHIRT else 1)
            base[m] = np.clip(.5 * shade[m], .1, .95)[:, None]
            print(f"{name} {label}: {m.sum()} texels, colour {', '.join(f'{c:.4f}' for c in mean)}")
        weights.append(m.astype(np.float32))
    weights = np.stack(weights, -1)
    # bleed past the islands' edges, so mip maps do not pull the background in
    nearest = ndi.distance_transform_edt(~on, return_distances=False, return_indices=True)
    base, weights = base[tuple(nearest)], weights[tuple(nearest)]
    out = os.path.join(CHARACTERS, "Citizens", name + "_Citizen_")
    Image.fromarray((np.clip(srgb(base), 0, 1) * 255 + .5).astype(np.uint8)).save(out + "BaseColor.png", optimize=True)
    Image.fromarray((weights * 255).astype(np.uint8), "RGBA").save(out + "Attire.png", optimize=True)


for each in sys.argv[2:] or BODIES:
    make(each)
