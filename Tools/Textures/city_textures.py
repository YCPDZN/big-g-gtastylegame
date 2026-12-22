"""
Paints the texture sets the open city is built from: facades, shop fronts, paving, grass and roofs.

    python Tools/Textures/city_textures.py <project root>

Each set is written to Assets/_BigG/Textures/City as
  <Name>_BaseColor.jpg   colour
  <Name>_Normal.png      tangent-space normal (OpenGL, green up)
  <Name>_Mask.png        Unity's metallic/smoothness map: metallic in red, smoothness in alpha
  <Name>_Emission.png    lit windows and signs (facades and shops only)

Facades are a grid of 8 x 8 bays, so a building's UVs are simply (distance along the wall / bay width / 8,
height / floor height / 8). The bay sizes here must match FACADES in Tools/Blender/lundown_city.py.
Everything is seeded, so the same textures come out every run.
"""
import os
import sys

import numpy as np
from PIL import Image, ImageFilter
from scipy.ndimage import gaussian_filter

ROOT = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
SRC = os.path.join(ROOT, "Assets/_BigG/Textures")
OUT = os.path.join(SRC, "City")
os.makedirs(OUT, exist_ok=True)

N = 2048          # facade texture size
CELL = N // 8     # pixels per bay


# ----------------------------------------------------------------------------- helpers

def blur(a, sigma):
    return gaussian_filter(np.asarray(a, np.float32), sigma, mode="wrap")


def rng(seed):
    return np.random.default_rng(seed)


def noise(size, scale, seed, octaves=4):
    """Tileable fractal value noise in 0..1."""
    r = rng(seed)
    out = np.zeros((size, size), np.float32)
    amp, total = 1.0, 0.0
    for o in range(octaves):
        cells = max(2, int(size / scale * 2 ** o))
        grid = r.random((cells, cells)).astype(np.float32)
        tiled = np.tile(grid, (3, 3))
        img = Image.fromarray(tiled).resize((size * 3, size * 3), Image.BICUBIC)
        a = np.asarray(img)[size:2 * size, size:2 * size]
        out += a * amp
        total += amp
        amp *= 0.5
    out /= total
    return np.clip((out - out.mean()) / (out.std() * 4 + 1e-6) + 0.5, 0, 1)


def load(name, size=None):
    im = Image.open(os.path.join(SRC, name)).convert("RGB")
    if size:
        im = im.resize(size, Image.LANCZOS)
    return np.asarray(im).astype(np.float32) / 255.0


def tile_to(img, h, w):
    reps = (h // img.shape[0] + 1, w // img.shape[1] + 1) + (1,) * (img.ndim - 2)
    return np.tile(img, reps)[:h, :w]


def srgb(c):
    return np.asarray(c, np.float32)


def normal_from_height(h, strength):
    gy, gx = np.gradient(h)
    nx, ny = -gx * strength, gy * strength
    nz = np.ones_like(h)
    l = np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.stack([nx / l, ny / l, nz / l], -1)


def blend_normals(base, detail):
    """Whiteout blend of two tangent-space normals (-1..1)."""
    n = np.stack([base[..., 0] + detail[..., 0], base[..., 1] + detail[..., 1], base[..., 2] * detail[..., 2]], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True)


def save_set(name, albedo, normal, smooth, metal=None, emission=None, half_maps=True):
    a = np.clip(albedo, 0, 1)
    Image.fromarray((a * 255 + 0.5).astype(np.uint8)).save(os.path.join(OUT, f"{name}_BaseColor.jpg"), quality=90)
    n = (normal * 0.5 + 0.5)
    nimg = Image.fromarray((np.clip(n, 0, 1) * 255 + 0.5).astype(np.uint8))
    if half_maps and nimg.width > 1024:
        nimg = nimg.resize((nimg.width // 2, nimg.height // 2), Image.LANCZOS)
    nimg.save(os.path.join(OUT, f"{name}_Normal.png"), optimize=True)
    m = np.zeros(smooth.shape + (4,), np.float32)
    m[..., 0] = 0 if metal is None else metal
    m[..., 3] = smooth
    mimg = Image.fromarray((np.clip(m, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA")
    if half_maps and mimg.width > 1024:
        mimg = mimg.resize((mimg.width // 2, mimg.height // 2), Image.LANCZOS)
    mimg.save(os.path.join(OUT, f"{name}_Mask.png"), optimize=True)
    if emission is not None:
        e = Image.fromarray((np.clip(emission, 0, 1) * 255 + 0.5).astype(np.uint8))
        if e.width > 1024:
            e = e.resize((e.width // 2, e.height // 2), Image.LANCZOS)
        e.save(os.path.join(OUT, f"{name}_Emission.png"), optimize=True)
    print("wrote", name)


class Canvas:
    """Albedo, height, smoothness, metal and emission painted together."""

    def __init__(self, h, w):
        self.albedo = np.zeros((h, w, 3), np.float32)
        self.height = np.zeros((h, w), np.float32)
        self.smooth = np.zeros((h, w), np.float32)
        self.metal = np.zeros((h, w), np.float32)
        self.emit = np.zeros((h, w, 3), np.float32)
        self.flat = np.zeros((h, w), np.float32)   # 1 where the base normal map is hidden
        self.h, self.w = h, w

    def rect(self, y0, x0, y1, x1, colour=None, height=None, smooth=None, metal=None, emit=None, flat=True):
        """Rows are counted from the bottom, like UV v, so y0 < y1 go upwards."""
        r0, r1 = self.h - int(round(y1)), self.h - int(round(y0))
        c0, c1 = int(round(x0)), int(round(x1))
        r0, c0 = max(r0, 0), max(c0, 0)
        if r1 <= r0 or c1 <= c0:
            return
        sl = (slice(r0, r1), slice(c0, c1))

        def fit(a):
            if np.ndim(a) <= 1:
                return a
            a = a[: r1 - r0, : c1 - c0]
            ph, pw = (r1 - r0) - a.shape[0], (c1 - c0) - a.shape[1]
            return np.pad(a, ((0, ph), (0, pw), (0, 0)), mode="edge") if ph or pw else a

        colour, emit = fit(colour), fit(emit)
        if colour is not None:
            self.albedo[sl] = colour
        if height is not None:
            self.height[sl] = height
        if smooth is not None:
            self.smooth[sl] = smooth
        if metal is not None:
            self.metal[sl] = metal
        if emit is not None:
            self.emit[sl] = emit
        if flat:
            self.flat[sl] = 1


def sky_glass(h, w, r, tint=(0.07, 0.09, 0.11), bright=1.0):
    """Glass seen from the street: sky reflected at the top, darker lower down, a little streaky."""
    v = np.linspace(1.0, 0.0, h)[:, None]
    base = np.asarray(tint, np.float32)[None, None, :] * (0.55 + 0.9 * v[..., None]) * bright
    knots = r.random(max(2, w // 24 + 2)).astype(np.float32)
    streak = (0.9 + 0.2 * np.interp(np.linspace(0, len(knots) - 1, w), np.arange(len(knots)), knots))[None, :, None]
    return base * streak * np.ones((h, w, 3), np.float32)


# ----------------------------------------------------------------------------- facades

def brick_wall(name, bay_m, floor_m, seed):
    """Brick tiled at its real size (the photo covers 1.8 m)."""
    px_w = CELL / bay_m * 1.8
    px_h = CELL / floor_m * 1.8
    b = load(name, (int(px_w), int(px_h)))
    n = load("Brick_Normal.png", (int(px_w), int(px_h))) * 2 - 1
    tiled = tile_to(b, N, N)
    tn = tile_to(n, N, N)
    grime = noise(N, 300, seed, 5)[..., None]
    tiled = tiled * (0.82 + 0.3 * grime)
    return tiled, tn


def sash_window(cv, cx, sill, ww, wh, r, frame=(0.86, 0.85, 0.8), lit_p=0.33, panes=(2, 2), lintel=(0.80, 0.74, 0.62),
                arched=False, dark_frame=False):
    """A sash window centred on cx, its bottom at sill (pixels)."""
    x0, x1 = cx - ww / 2, cx + ww / 2
    y0, y1 = sill, sill + wh
    rev = 9
    # stone sill and lintel / arch
    cv.rect(y0 - 14, x0 - 12, y0, x1 + 12, colour=lintel, height=0.9, smooth=0.25)
    if not arched:
        cv.rect(y1, x0 - 10, y1 + 24, x1 + 10, colour=lintel, height=0.8, smooth=0.2)
    # reveal (shadowed depth)
    cv.rect(y0, x0, y1, x1, colour=(0.05, 0.045, 0.04), height=-0.6, smooth=0.2)
    gx0, gx1, gy0, gy1 = x0 + rev, x1 - rev, y0 + 3, y1 - rev
    gh, gw = int(gy1 - gy0), int(gx1 - gx0)
    lit = r.random() < lit_p
    glass = sky_glass(gh, gw, r, tint=(0.08, 0.1, 0.12), bright=0.6 + 0.8 * r.random())
    emit = np.zeros_like(glass)
    if lit:
        warm = np.array([1.0, 0.72, 0.42]) if r.random() < 0.8 else np.array([0.75, 0.85, 1.0])
        inner = np.ones((gh, gw, 1), np.float32) * (0.55 + 0.45 * r.random())
        lamp = np.exp(-((np.linspace(-1, 1, gw)[None, :] - (r.random() - 0.5)) ** 2) * 2.0)
        emit = inner * lamp[..., None] * warm[None, None, :]
        glass = glass * 0.5 + emit * 0.35
    # curtains or blinds
    kind = r.random()
    if kind < 0.45:
        cw = int(gw * (0.18 + 0.15 * r.random()))
        col = np.array([[0.5, 0.15, 0.12], [0.75, 0.68, 0.55], [0.2, 0.25, 0.35], [0.55, 0.5, 0.4]][r.integers(4)])
        folds = (0.75 + 0.25 * np.sin(np.arange(cw) * 0.9))[None, :, None]
        for side in (0, gw - cw):
            glass[:, side:side + cw] = col * folds * (0.6 if not lit else 0.9)
            if lit:
                emit[:, side:side + cw] *= 0.55
    elif kind < 0.65:
        bh = int(gh * (0.3 + 0.5 * r.random()))
        slats = (0.8 + 0.2 * (np.arange(bh) % 6 < 3))[:, None, None]
        glass[:bh] = np.array([0.72, 0.7, 0.64]) * slats * (0.55 if not lit else 0.95)
        if lit:
            emit[:bh] *= 0.35
    cv.rect(gy0, gx0, gy1, gx1, colour=glass, height=-0.4, smooth=0.95, emit=emit)
    if arched:
        # round head: paint the reveal colour outside a semicircle above the glass
        rr = (gx1 - gx0) / 2
        top = cv.h - int(gy1)
        gcol, ecol = glass[: max(1, gh // 6)].mean((0, 1)) * 1.1, emit[: max(1, gh // 6)].mean((0, 1))
        for dy in range(1, int(rr)):
            half = int(np.sqrt(max(0.0, rr * rr - dy * dy)))
            row = top - dy
            if 0 <= row < cv.h and half > 0:
                cv.albedo[row, int(gx0 + rr - half):int(gx0 + rr + half)] = gcol
                cv.emit[row, int(gx0 + rr - half):int(gx0 + rr + half)] = ecol
                cv.smooth[row, int(gx0 + rr - half):int(gx0 + rr + half)] = 0.95
                cv.albedo[row, int(gx0 + rr - half) - 8:int(gx0 + rr - half)] = lintel
                cv.albedo[row, int(gx0 + rr + half):int(gx0 + rr + half) + 8] = lintel
        y1 = y1 + rr * 0.0
        cv.rect(y1, x0 - 6, y1 + 10, x1 + 6, colour=lintel, height=0.8)
    # frame and glazing bars
    fc = (0.06, 0.06, 0.065) if dark_frame else frame
    t = 7
    cv.rect(gy0, gx0, gy0 + t, gx1, colour=fc, height=0.1, smooth=0.5)
    cv.rect(gy1 - t, gx0, gy1, gx1, colour=fc, height=0.1, smooth=0.5)
    cv.rect(gy0, gx0, gy1, gx0 + t, colour=fc, height=0.1, smooth=0.5)
    cv.rect(gy0, gx1 - t, gy1, gx1, colour=fc, height=0.1, smooth=0.5)
    cols, rows = panes
    for i in range(1, cols):
        x = gx0 + (gx1 - gx0) * i / cols
        cv.rect(gy0, x - 2.5, gy1, x + 2.5, colour=fc, height=0.1, smooth=0.5)
    for j in range(1, rows):
        y = gy0 + (gy1 - gy0) * j / rows
        cv.rect(y - (5 if j == rows // 2 else 2.5), gx0, y + (5 if j == rows // 2 else 2.5), gx1, colour=fc, height=0.15, smooth=0.5)


def facade_brick(name, brick, bay_m, floor_m, seed, stucco_ground=False):
    r = rng(seed)
    wall, wall_n = brick_wall(brick, bay_m, floor_m, seed)
    cv = Canvas(N, N)
    cv.albedo[:] = wall
    cv.smooth[:] = 0.22
    px_m = CELL / bay_m
    py_m = CELL / floor_m
    for fy in range(8):
        # a stone string course every floor
        y = fy * CELL
        cv.rect(y, 0, y + 0.12 * py_m, N, colour=(0.74, 0.69, 0.58), height=0.6, smooth=0.25)
        for bx in range(8):
            cx = bx * CELL + CELL / 2
            ww = 1.05 * px_m
            wh = (1.85 if fy % 8 in (0, 1) else 1.6) * py_m
            sash_window(cv, cx, y + 0.78 * py_m, ww, wh, r, panes=(2, 4) if fy % 2 == 0 else (1, 2))
    grime = noise(N, 180, seed + 7, 5)
    cv.albedo *= (0.88 + 0.2 * grime)[..., None]
    return cv, wall_n


def facade_stucco(name, bay_m, floor_m, seed):
    r = rng(seed)
    cv = Canvas(N, N)
    base = np.array([0.80, 0.77, 0.69])
    g = noise(N, 260, seed, 5)
    streaks = np.clip(noise(N, 40, seed + 3, 2) * np.linspace(0.6, 1.0, N)[:, None], 0, 1)
    cv.albedo[:] = base[None, None, :] * (0.86 + 0.16 * g[..., None]) * (0.92 + 0.08 * streaks[..., None])
    cv.smooth[:] = 0.3
    px_m, py_m = CELL / bay_m, CELL / floor_m
    # rustication grooves
    for k in range(0, N, int(0.45 * py_m)):
        cv.rect(k, 0, k + 3, N, colour=base * 0.62, height=-0.4, flat=False)
    for fy in range(8):
        y = fy * CELL
        cv.rect(y + CELL - 0.22 * py_m, 0, y + CELL - 0.06 * py_m, N, colour=base * 1.05, height=1.0, smooth=0.3)
        for bx in range(8):
            cx = bx * CELL + CELL / 2
            ww, wh = 1.1 * px_m, (2.0 if fy % 4 == 1 else 1.7) * py_m
            # moulded architrave
            cv.rect(y + 0.7 * py_m, cx - ww / 2 - 16, y + 0.7 * py_m + wh + 16, cx + ww / 2 + 16, colour=base * 1.08, height=0.7)
            sash_window(cv, cx, y + 0.75 * py_m, ww, wh, r, lintel=tuple(base * 1.02), panes=(2, 3))
            if fy % 4 == 1:  # little iron balcony
                cv.rect(y + 0.72 * py_m, cx - ww / 2 - 20, y + 0.72 * py_m + 6, cx + ww / 2 + 20, colour=(0.03, 0.03, 0.03), height=1.0, smooth=0.6)
                for k in range(int(cx - ww / 2 - 20), int(cx + ww / 2 + 20), 9):
                    cv.rect(y + 0.72 * py_m, k, y + 0.72 * py_m + 0.9 * py_m, k + 3, colour=(0.03, 0.03, 0.03), height=1.0, smooth=0.6)
                cv.rect(y + 0.72 * py_m + 0.9 * py_m, cx - ww / 2 - 20, y + 0.72 * py_m + 0.95 * py_m, cx + ww / 2 + 20, colour=(0.03, 0.03, 0.03), height=1.0)
    return cv, None


def facade_office_glass(seed, tint=(0.10, 0.16, 0.19)):
    r = rng(seed)
    cv = Canvas(N, N)
    bay_m, floor_m = 3.0, 3.8
    px_m, py_m = CELL / bay_m, CELL / floor_m
    clouds = noise(N, 500, seed + 11, 5)
    for fy in range(8):
        y = fy * CELL
        floor_lit = r.random() < 0.55
        for bx in range(8):
            x = bx * CELL
            gh = int(CELL - 0.95 * py_m)
            glass = sky_glass(gh, CELL, r, tint=tint, bright=1.0 + 0.6 * r.random())
            rows = slice(N - int(y + CELL), N - int(y + CELL) + gh)
            glass *= (0.75 + 0.6 * clouds[rows, x:x + CELL])[..., None]
            emit = np.zeros_like(glass)
            if floor_lit and r.random() < 0.8:
                vv = np.linspace(0, 1, gh)[:, None]
                ceiling = np.exp(-((vv - 0.04) ** 2) * 900)       # strip lights just under the slab
                room = 0.28 * (1 - vv) ** 0.5
                desks = ((vv > 0.62) & (vv < 0.7)) * 0.3
                cool = np.array([0.85, 0.92, 1.0])
                emit = (ceiling + room - desks)[..., None] * cool * np.ones((1, CELL, 1)) * (0.55 + 0.45 * r.random())
                emit = np.clip(emit, 0, 1)
                glass = glass * 0.6 + emit * 0.25
            cv.rect(y + 0.95 * py_m, x, y + CELL, x + CELL, colour=glass, height=0.0, smooth=0.96, metal=0.3, emit=emit)
            # spandrel at the slab
            cv.rect(y, x, y + 0.95 * py_m, x + CELL, colour=np.array(tint) * 0.55, height=0.05, smooth=0.85, metal=0.5)
        # transoms and mullions
        cv.rect(y + 0.95 * py_m - 4, 0, y + 0.95 * py_m + 4, N, colour=(0.16, 0.17, 0.18), height=0.5, smooth=0.7, metal=0.9)
    for k in range(0, N, CELL // 2):
        cv.rect(0, k - 4, N, k + 4, colour=(0.2, 0.21, 0.22), height=0.6, smooth=0.7, metal=0.9)
    return cv


def facade_stone_office(seed):
    r = rng(seed)
    cv = Canvas(N, N)
    bay_m, floor_m = 3.0, 3.6
    px_m, py_m = CELL / bay_m, CELL / floor_m
    stone = np.array([0.74, 0.71, 0.64])
    g = noise(N, 150, seed, 5)
    cv.albedo[:] = stone * (0.85 + 0.2 * g[..., None])
    cv.smooth[:] = 0.28
    for k in range(0, N, int(0.6 * py_m)):
        cv.rect(k, 0, k + 2, N, colour=stone * 0.8, height=-0.3, flat=False)
    for fy in range(8):
        y = fy * CELL
        for bx in range(8):
            cx = bx * CELL + CELL / 2
            sash_window(cv, cx, y + 0.9 * py_m, 1.7 * px_m, 2.1 * py_m, r, lintel=tuple(stone * 1.05), panes=(3, 2),
                        dark_frame=True, lit_p=0.45)
    return cv


def facade_concrete(seed):
    r = rng(seed)
    cv = Canvas(N, N)
    bay_m, floor_m = 3.0, 2.9
    px_m, py_m = CELL / bay_m, CELL / floor_m
    conc = np.array([0.55, 0.54, 0.51])
    g = noise(N, 200, seed, 5)
    streak = np.repeat(noise(N, 60, seed + 1, 3)[:1], N, 0)
    cv.albedo[:] = conc * (0.8 + 0.25 * g[..., None]) * (0.85 + 0.2 * streak[..., None])
    cv.smooth[:] = 0.2
    for fy in range(8):
        y = fy * CELL
        cv.rect(y, 0, y + 0.3 * py_m, N, colour=conc * 1.1, height=0.8)  # floor band
        for bx in range(8):
            cx = bx * CELL + CELL / 2
            sash_window(cv, cx, y + 0.95 * py_m, 2.2 * px_m, 1.35 * py_m, r, frame=(0.75, 0.75, 0.74), panes=(3, 1),
                        lintel=tuple(conc), lit_p=0.4)
        for k in range(0, N, CELL):
            cv.rect(y, k - 3, y + CELL, k + 3, colour=conc * 0.7, height=-0.3, flat=False)
    return cv


def facade_warehouse(seed):
    r = rng(seed)
    bay_m, floor_m = 4.0, 4.2
    wall, wall_n = brick_wall("Brick_Red.jpg", bay_m, floor_m, seed)
    cv = Canvas(N, N)
    cv.albedo[:] = wall * np.array([0.8, 0.72, 0.68])
    cv.smooth[:] = 0.2
    px_m, py_m = CELL / bay_m, CELL / floor_m
    for fy in range(8):
        y = fy * CELL
        for bx in range(8):
            cx = bx * CELL + CELL / 2
            sash_window(cv, cx, y + 0.8 * py_m, 2.0 * px_m, 2.4 * py_m, r, panes=(4, 5), dark_frame=True,
                        lintel=(0.32, 0.12, 0.08), arched=True, lit_p=0.22)
        for k in range(0, N, CELL):  # brick piers
            cv.rect(y, k - 12, y + CELL, k + 12, colour=wall[0, 0] * 0.7, height=0.7, flat=False)
    return cv, wall_n


def finish_facade(name, cv, base_normal=None, strength=6.0):
    h = blur(cv.height, 1.6)
    n = normal_from_height(h, strength)
    if base_normal is not None:
        bn = base_normal.copy()
        bn[cv.flat > 0] = (0, 0, 1)
        n = blend_normals(bn, n)
    # soft contact shadow around raised and sunken details
    ao = blur(cv.height, 10)
    occl = np.clip(1.0 - np.maximum(0, ao - cv.height) * 0.35, 0.6, 1.0)
    save_set(name, cv.albedo * occl[..., None], n, cv.smooth, cv.metal, cv.emit)


# ----------------------------------------------------------------------------- shop fronts

def shopfronts():
    """4 x 2 shop units, each 4 m wide and 4 m tall (the ground floor of a high-street building)."""
    W, H = 2048, 1024
    U = 512
    r = rng(77)
    cv = Canvas(H, W)
    signs = load("Shop_Signs.png")
    inter = load("Shop_Interiors.png")
    paints = [(0.06, 0.20, 0.13), (0.45, 0.05, 0.04), (0.05, 0.09, 0.25), (0.88, 0.86, 0.8),
              (0.07, 0.07, 0.08), (0.30, 0.12, 0.06), (0.20, 0.08, 0.28), (0.36, 0.55, 0.52)]
    px = U / 4.0
    for k in range(8):
        col, row = k % 4, k // 4
        x0, y0 = col * U, (1 - row) * U
        paint = np.array(paints[k])
        cv.rect(y0, x0, y0 + U, x0 + U, colour=paint, height=0.6, smooth=0.6)
        # stall riser, window, door, fascia, cornice
        cv.rect(y0 + 0.08 * px, x0 + 0.3 * px, y0 + 0.55 * px, x0 + 2.9 * px, colour=paint * 0.8, height=0.3, smooth=0.6)
        gy0, gy1, gx0, gx1 = y0 + 0.62 * px, y0 + 2.95 * px, x0 + 0.32 * px, x0 + 2.85 * px
        gh, gw = int(gy1 - gy0), int(gx1 - gx0)
        src = inter[:, (k % 4) * 512:(k % 4 + 1) * 512]
        room = np.asarray(Image.fromarray((src * 255).astype(np.uint8)).resize((gw, gh), Image.LANCZOS)).astype(np.float32) / 255
        refl = sky_glass(gh, gw, r, bright=1.4)
        cv.rect(gy0, gx0, gy1, gx1, colour=room * 0.35 + refl, height=-0.5, smooth=0.97, emit=room * 0.95)
        for mx in (gx0 + gw / 3, gx0 + 2 * gw / 3):
            cv.rect(gy0, mx - 4, gy1, mx + 4, colour=paint * 0.9, height=0.2, smooth=0.6)
        cv.rect(gy1 - 0.45 * px, gx0, gy1 - 0.42 * px, gx1, colour=paint * 0.9, height=0.2)
        # door: glazed upper half
        dx0, dx1 = x0 + 3.0 * px, x0 + 3.75 * px
        cv.rect(y0, dx0 - 6, y0 + 2.75 * px, dx1 + 6, colour=paint * 0.7, height=-0.2, smooth=0.6)
        cv.rect(y0 + 1.2 * px, dx0 + 8, y0 + 2.6 * px, dx1 - 8, colour=room[: int(1.4 * px), : int(dx1 - dx0 - 16)] * 0.4 + 0.05,
                height=-0.4, smooth=0.95, emit=room[: int(1.4 * px), : int(dx1 - dx0 - 16)] * 0.7)
        # fascia with the sign
        fy0, fy1 = y0 + 3.05 * px, y0 + 3.7 * px
        fh, fw = int(fy1 - fy0), int(3.8 * px)
        sign = signs[k * 256 + 18:(k + 1) * 256 - 18, 20:-20]
        sign = np.asarray(Image.fromarray((sign * 255).astype(np.uint8)).resize((fw, fh), Image.LANCZOS)).astype(np.float32) / 255
        cv.rect(fy0, x0 + 0.1 * px, fy1, x0 + 0.1 * px + fw, colour=sign, height=0.9, smooth=0.55, emit=sign * 0.55)
        cv.rect(fy1, x0, y0 + U, x0 + U, colour=paint * 1.1, height=1.2, smooth=0.5)
        # pilasters
        for px0 in (x0, x0 + U - 0.12 * px):
            cv.rect(y0, px0, y0 + 3.05 * px, px0 + 0.12 * px, colour=paint * 1.15, height=1.0)
    h = blur(cv.height, 1.5)
    save_set("Shopfront", cv.albedo, normal_from_height(h, 5.0), cv.smooth, cv.metal, cv.emit)


# ----------------------------------------------------------------------------- ground and roofs

def paving():
    """London paving flags: 0.9 m slabs in a 1024 px tile that covers 3.6 m."""
    S, r = 1024, rng(5)
    slab = S // 4
    base = np.array([0.50, 0.49, 0.46])
    g = noise(S, 90, 5, 6)
    albedo = base * (0.8 + 0.35 * g[..., None])
    height = np.zeros((S, S), np.float32)
    for i in range(4):
        for j in range(4):
            tone = 0.9 + 0.2 * r.random()
            albedo[i * slab:(i + 1) * slab, j * slab:(j + 1) * slab] *= tone
            height[i * slab:(i + 1) * slab, j * slab:(j + 1) * slab] = r.random() * 0.15
    for k in range(0, S, slab):
        albedo[k:k + 4] *= 0.45
        albedo[:, k:k + 4] *= 0.45
        height[k:k + 4] -= 1
        height[:, k:k + 4] -= 1
    gum = r.random((S, S)) < 0.0006
    gum = np.asarray(Image.fromarray((gum * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))) > 0
    albedo[gum] = albedo[gum] * 0.6 + 0.1
    smooth = 0.32 + 0.25 * (1 - noise(S, 200, 9, 4))   # puddle-ish patches are glossier
    h = blur(height, 1.2) + g * 0.3
    save_set("Paving", albedo, normal_from_height(h, 5.0), smooth)


def grass():
    S = 1024
    g1, g2, g3 = noise(S, 400, 21, 5), noise(S, 60, 22, 4), noise(S, 6, 23, 2)
    base = np.array([0.13, 0.22, 0.07])
    dry = np.array([0.30, 0.30, 0.12])
    albedo = base * (0.7 + 0.5 * g2[..., None]) * (0.8 + 0.4 * g3[..., None])
    albedo = albedo * (1 - g1[..., None] * 0.5) + dry * g1[..., None] * 0.5
    save_set("Grass", albedo, normal_from_height(g3 * 0.6 + g2 * 0.4, 3.0), 0.18 + 0.1 * g3)


def gravel():
    S = 1024
    g1, g2 = noise(S, 3, 31, 2), noise(S, 80, 32, 4)
    albedo = np.array([0.58, 0.53, 0.45]) * (0.65 + 0.45 * g1[..., None]) * (0.85 + 0.2 * g2[..., None])
    save_set("Gravel", albedo, normal_from_height(g1, 4.0), 0.2 + 0.1 * g1)


def roof_flat():
    S, r = 1024, rng(41)
    g = noise(S, 120, 41, 6)
    albedo = np.array([0.20, 0.20, 0.21]) * (0.7 + 0.6 * g[..., None])
    for _ in range(10):  # patched membrane
        x, y, w, h = r.integers(0, S - 200, 4)
        albedo[y:y + h // 2 + 40, x:x + w // 2 + 40] *= 0.85 + 0.3 * r.random()
    save_set("RoofFlat", albedo, normal_from_height(noise(S, 4, 42, 2), 2.0), 0.25 + 0.3 * (1 - g))


def roof_slate():
    S, r = 1024, rng(51)
    albedo = np.zeros((S, S, 3), np.float32)
    height = np.zeros((S, S), np.float32)
    rows, cols = 16, 8
    rh, cw = S // rows, S // cols
    g = noise(S, 200, 51, 5)
    for i in range(rows):
        off = (cw // 2) * (i % 2)
        for j in range(cols + 1):
            x0 = j * cw - off
            tone = 0.75 + 0.35 * r.random()
            c = np.array([0.11, 0.12, 0.14]) * tone
            xs = slice(max(0, x0 + 2), min(S, x0 + cw - 2))
            ys = slice(i * rh, (i + 1) * rh)
            albedo[ys, xs] = c
            height[ys, xs] = np.linspace(1, 0, rh)[:, None]
    albedo *= (0.85 + 0.3 * g[..., None])
    save_set("RoofSlate", albedo, normal_from_height(height, 4.0), 0.45 + 0.2 * g)


def concrete():
    S = 1024
    g = noise(S, 150, 61, 6)
    fine = noise(S, 5, 62, 2)
    albedo = np.array([0.52, 0.51, 0.48]) * (0.75 + 0.35 * g[..., None]) * (0.92 + 0.12 * fine[..., None])
    for k in range(0, S, S // 2):
        albedo[k:k + 3] *= 0.6
        albedo[:, k:k + 3] *= 0.6
    save_set("Concrete", albedo, normal_from_height(fine * 0.5 + g * 0.5, 3.0), 0.25 + 0.15 * g)


def leaves():
    """Alpha-tested leaf clusters for tree canopies (RGBA, 512)."""
    S, r = 512, rng(71)
    img = np.zeros((S, S, 4), np.float32)
    for _ in range(900):
        cx, cy = r.normal(S / 2, S / 4.5, 2)
        a = r.random() * np.pi
        L, Wd = 18 + 10 * r.random(), 8 + 4 * r.random()
        yy, xx = np.mgrid[-24:25, -24:25]
        u = (xx * np.cos(a) + yy * np.sin(a)) / L
        v = (-xx * np.sin(a) + yy * np.cos(a)) / Wd
        m = (u * u + v * v) < 1
        x0, y0 = int(cx) - 24, int(cy) - 24
        if x0 < 0 or y0 < 0 or x0 + 49 > S or y0 + 49 > S:
            continue
        tone = np.array([0.12, 0.24, 0.06]) * (0.6 + 0.8 * r.random()) + np.array([0.05, 0.04, 0]) * r.random()
        shade = (0.8 + 0.2 * u)[..., None]
        reg = img[y0:y0 + 49, x0:x0 + 49]
        reg[m, :3] = (tone * shade)[m]
        reg[m, 3] = 1
    Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8), "RGBA").save(os.path.join(OUT, "Leaves_BaseColor.png"))
    print("wrote Leaves")


def bark():
    S = 512
    g = noise(S, 30, 81, 4)
    stretch = np.asarray(Image.fromarray(g).resize((S // 8, S)).resize((S, S), Image.BICUBIC))
    albedo = np.array([0.30, 0.27, 0.22]) * (0.6 + 0.6 * stretch[..., None])
    patches = noise(S, 80, 82, 3) > 0.62   # plane-tree camouflage
    albedo[patches] = albedo[patches] * 0.6 + np.array([0.35, 0.33, 0.22]) * 0.5
    save_set("Bark", albedo, normal_from_height(stretch, 4.0), 0.2 * np.ones((S, S)), half_maps=False)


if __name__ == "__main__":
    cv, bn = facade_brick("FacadeStock", "Brick_Stock.jpg", 3.0, 3.4, 101); finish_facade("FacadeStock", cv, bn)
    cv, bn = facade_brick("FacadeRed", "Brick_Red.jpg", 3.0, 3.4, 202); finish_facade("FacadeRed", cv, bn)
    cv, _ = facade_stucco("FacadeStucco", 3.0, 3.6, 303); finish_facade("FacadeStucco", cv)
    finish_facade("FacadeGlass", facade_office_glass(404), strength=3.0)
    finish_facade("FacadeGlassBlue", facade_office_glass(405, tint=(0.07, 0.11, 0.2)), strength=3.0)
    finish_facade("FacadeStone", facade_stone_office(505))
    finish_facade("FacadeConcrete", facade_concrete(606))
    cv, bn = facade_warehouse(707); finish_facade("FacadeWarehouse", cv, bn)
    shopfronts()
    paving(); grass(); gravel(); roof_flat(); roof_slate(); concrete(); leaves(); bark()
