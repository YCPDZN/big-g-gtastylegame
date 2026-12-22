"""Wood, parquet, rug and painting for the office scene.   python office_textures.py <project root>"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy.ndimage import gaussian_filter

ROOT = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
OUT = os.path.join(ROOT, "Assets/_BigG/Textures/Office/")
os.makedirs(OUT, exist_ok=True)
rng = np.random.default_rng(70)
save = lambda a, name: Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).save(OUT + name, quality=91)
noise = lambda shape, s: (lambda x: x / x.std())(gaussian_filter(rng.normal(size=shape), s, mode="wrap"))


def wood(h, w, dark, light):
    """Grain running across the picture. It repeats."""
    warp = noise((h, w), (20, 130)) * 1.1
    y = np.arange(h)[:, None] / h * 2 * np.pi
    rings = np.sin(y * 9 + warp * 1.6) * .5 + np.sin(y * 31 + warp * 3) * .25
    g = np.clip(.5 + .22 * rings + .16 * noise((h, w), (1.1, 40)) + .06 * noise((h, w), (.6, 8)), 0, 1)[..., None]
    return np.array(dark) * (1 - g) + np.array(light) * g


save(wood(1024, 1024, (44, 21, 12), (104, 56, 32)), "Office_Wood.jpg")

N, B = 1024, 128                                              # herringbone would be nicer; blocks of five read the same at this distance
planks = wood(N, N, (92, 58, 32), (158, 112, 70))
floor = np.zeros((N, N, 3))
for i in range(N // B):
    for j in range(N // B):
        a, b = rng.integers(0, N - B, 2)
        t = planks[a:a + B, b:b + B].copy()
        for k in range(4):
            t[k * 32:(k + 1) * 32] *= rng.uniform(.82, 1.12)
            t[k * 32:k * 32 + 2] *= .45
        t[:, :2] *= .45
        floor[i * B:(i + 1) * B, j * B:(j + 1) * B] = t if (i + j) % 2 else t.transpose(1, 0, 2)
save(floor, "Office_Floor.jpg")

W, H = 1024, 768                                              # one whole rug
im = Image.new("RGB", (W, H), (58, 16, 20))
d = ImageDraw.Draw(im)
for inset, c in ((22, (172, 138, 84)), (30, (24, 30, 48)), (86, (172, 138, 84)), (92, (58, 16, 20))):
    d.rectangle((inset, inset, W - inset, H - inset), fill=c)
def lozenge(x, y, r, c): d.polygon([(x, y - r), (x + r, y), (x, y + r), (x - r, y)], fill=c)
for x in range(58, W - 40, 52):
    for y in (58, H - 58):
        lozenge(x, y, 17, (150, 60, 44)); lozenge(x, y, 8, (190, 160, 104))
for y in range(110, H - 80, 52):
    for x in (58, W - 58):
        lozenge(x, y, 17, (150, 60, 44)); lozenge(x, y, 8, (190, 160, 104))
for r, x in enumerate(range(140, W - 110, 62)):
    for y in range(140 + (r % 2) * 31, H - 120, 62):
        lozenge(x, y, 13, (112, 40, 36)); lozenge(x, y, 5, (190, 160, 104))
rug = np.asarray(im, float) * (1 + .09 * rng.normal(size=(H, W, 1))) * (1 + .05 * noise((H, W), 60)[..., None])
save(rug, "Office_Rug.jpg")

W, H = 900, 600                                               # an oil of the river, by nobody
y, x = np.mgrid[:H, :W] / np.array([H, W])[:, None, None]
sky = np.array([92, 104, 118]) * (1 - y[..., None] * 1.7) + np.array([226, 186, 128]) * y[..., None] * 1.7
cloud = np.clip(noise((H, W), (16, 70)) * .5 + noise((H, W), (6, 22)) * .25, -1, 1)[..., None]
pic = sky + cloud * np.array([34, 26, 16])
water = y > .60
pic[water] = (np.array([176, 146, 104]) * .55 + noise((H, W), (1.4, 26))[..., None] * np.array([26, 22, 16]) + (1 - np.abs(x - .62)[..., None] * 1.6) * np.array([70, 48, 22]))[water]
im = Image.fromarray(np.clip(pic, 0, 255).astype(np.uint8))
d = ImageDraw.Draw(im)
px = 0
while px < W:                                                 # rooftops and spires on the far bank
    w, h = rng.integers(16, 60), rng.integers(18, 62)
    d.rectangle((px, 362 - h, px + w, 364), fill=tuple(int(v) for v in rng.integers(48, 78, 1).repeat(3) + np.array([8, 4, 0])))
    if rng.random() < .22:
        d.polygon([(px + 6, 362 - h), (px + 12, 362 - h - 58), (px + 18, 362 - h)], fill=(58, 52, 50))
    px += w
for bx, s in ((170, 1.0), (560, .62), (735, .8)):             # barges
    by = 430 + 70 * s
    d.polygon([(bx, by), (bx + 130 * s, by), (bx + 116 * s, by + 20 * s), (bx + 12 * s, by + 20 * s)], fill=(38, 28, 24))
    d.polygon([(bx + 62 * s, by - 4), (bx + 62 * s, by - 112 * s), (bx + 112 * s, by - 10)], fill=(120, 58, 36))
im = im.filter(ImageFilter.ModeFilter(9)).filter(ImageFilter.GaussianBlur(.8))
canvas = np.asarray(im, float) * .72 * (1 + .05 * noise((H, W), 1.0)[..., None])
save(canvas, "Office_Painting.jpg")
