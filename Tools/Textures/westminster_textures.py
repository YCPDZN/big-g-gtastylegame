"""
Paints the textures Westminster needs on top of the ones city_textures.py makes:

    python Tools/Textures/westminster_textures.py <project root>

  Facade*           Portland stone, the Palace's Perpendicular Gothic, its towers, the Abbey, striped brick, dark bronze
  Ashlar, RoadRed   plain cut stone, and the red tarmac of The Mall
  Clock_Dial        the Great Clock's dial (the hands are separate, and tell the game's time)
  Rose_Window, Flag_Union, Signs   signs is an atlas of street nameplates; Signs.json says which is where

Facades are 8 x 8 bays like the others; bay sizes must match FACADES in Tools/Blender/westminster_city.py.
Shapes are drawn with cairo (pip install pycairo) on several canvases at once: colour, height, smoothness, light.
"""
import json
import math
import os
import random
import sys

import cairo
import cv2
import numpy as np

ROOT = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
TEX = os.path.join(ROOT, "Assets/_BigG/Textures")
OUT = os.path.join(TEX, "City")
os.makedirs(OUT, exist_ok=True)
N, CELL = 2048, 256


def noise(n, cells, seed, octaves=4):
    r = np.random.default_rng(seed)
    out = np.zeros((n, n), np.float32)
    amp = 1.0
    for o in range(octaves):
        c = min(cells * 2 ** o, n)
        g = r.random((c, c)).astype(np.float32)
        g = np.pad(g, 2, mode="wrap")
        k = n / c
        big = cv2.resize(g, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC)
        s = int(2 * k)
        out += big[s:s + n, s:s + n] * amp
        amp *= 0.5
    out -= out.mean()
    return np.clip(out / (out.std() * 4 + 1e-6) + 0.5, 0, 1)


class Layers:
    """Colour, height, smoothness and light, painted with the same shapes. y goes up, in pixels."""

    def __init__(self, w, h, base, smooth=0.25):
        self.w, self.h = w, h
        self.s = [cairo.ImageSurface(cairo.FORMAT_RGB24, w, h) for _ in range(4)]
        self.c = [cairo.Context(s) for s in self.s]
        for c, v in zip(self.c, (base, (0.5,) * 3, (smooth,) * 3, (0, 0, 0))):
            c.set_source_rgb(*v)
            c.paint()
            c.translate(0, h)
            c.scale(1, -1)

    def fill(self, path, colour=None, height=None, smooth=None, light=None):
        for c, v in zip(self.c, (colour, None if height is None else (height,) * 3, None if smooth is None else (smooth,) * 3,
                                 light if light is not None else ((0, 0, 0) if colour is not None else None))):
            if v is None:
                continue
            path(c)
            if isinstance(v, cairo.Pattern):
                c.set_source(v)
            else:
                c.set_source_rgb(*v)
            c.fill()

    def rect(self, x, y, w, h, **k):
        self.fill(lambda c: c.rectangle(x, y, w, h), **k)

    def stroke(self, path, width, colour=None, height=None):
        for c, v in zip(self.c, (colour, None if height is None else (height,) * 3, None, (0, 0, 0))):
            if v is None:
                continue
            path(c)
            c.set_line_width(width)
            c.set_source_rgb(*v)
            c.stroke()

    def arrays(self):
        out = []
        for s in self.s:
            s.flush()
            a = np.ndarray((self.h, s.get_stride() // 4, 4), np.uint8, s.get_data())[:, :self.w, :3]
            out.append(a[..., ::-1].astype(np.float32) / 255)
        return out[0], out[1][..., 0], out[2][..., 0], out[3]


def save(name, colour, height, smooth, light=None, metal=None, strength=5.0, folder=OUT):
    w = lambda a: (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)
    cv2.imwrite(os.path.join(folder, f"{name}_BaseColor.jpg"), w(colour)[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 90])
    h = cv2.resize(height, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA) if height.shape[0] > 1024 else height
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * strength
    gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * strength
    n = np.stack([-gx, gy, np.ones_like(h)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    cv2.imwrite(os.path.join(folder, f"{name}_Normal.png"), w(n * 0.5 + 0.5)[..., ::-1])
    m = np.zeros(smooth.shape + (4,), np.float32)
    m[..., 3] = smooth
    if metal is not None:
        m[..., 2] = metal         # red, in OpenCV's order
    m = cv2.resize(m, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA) if smooth.shape[0] > 1024 else m
    cv2.imwrite(os.path.join(folder, f"{name}_Mask.png"), w(m))
    if light is not None:
        e = cv2.resize(light, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
        cv2.imwrite(os.path.join(folder, f"{name}_Emission.png"), w(e)[..., ::-1])
    print("wrote", name)


def weather(colour, seed, amount=0.22, streaks=0.10):
    """Soot under the ledges, rain streaks, and stone that isn't all one colour."""
    a = noise(N, 6, seed, 5)[..., None]
    s = cv2.resize(np.random.default_rng(seed).random((8, 512)).astype(np.float32), (N, N), interpolation=cv2.INTER_CUBIC)[..., None]
    return colour * (1 - amount / 2 + amount * a) * (1 - streaks / 2 + streaks * s)


def ashlar_lines(L, course, block, colour, seed, depth=0.42, width=2):
    y, k = 0.0, 0
    while y < L.h - 1:
        L.rect(0, y, L.w, width, colour=colour, height=depth)
        x = (k % 2) * block / 2
        while x < L.w:
            L.rect(x, y, width, course, colour=colour, height=depth)
            x += block
        y += course
        k += 1


def pane(r, bright=1.0, lit=0.32):
    """Glass: sky at the top, dark below; some rooms lit. Returns (colour pattern maker, light pattern maker)."""
    t = 0.7 + 0.6 * r.random()
    top, low = [c * t * bright for c in (0.20, 0.25, 0.30)], [c * t * bright for c in (0.035, 0.042, 0.05)]
    on = r.random() < lit
    warm = (1.0, 0.72, 0.42) if r.random() < 0.8 else (0.8, 0.88, 1.0)
    k = 0.45 + 0.5 * r.random()

    def colour(y0, y1):
        p = cairo.LinearGradient(0, y0, 0, y1)
        p.add_color_stop_rgb(0, *(low if not on else [a + b * 0.22 * k for a, b in zip(low, warm)]))
        p.add_color_stop_rgb(1, *(top if not on else [a * 0.7 + b * 0.22 * k for a, b in zip(top, warm)]))
        return p

    def light(y0, y1):
        if not on:
            return (0, 0, 0)
        p = cairo.LinearGradient(0, y0, 0, y1)
        p.add_color_stop_rgb(0, *[c * k * 0.55 for c in warm])
        p.add_color_stop_rgb(1, *[c * k for c in warm])
        return p
    return colour, light


def pointed(cx, y0, w, h, rise=None):
    """A pointed (two-centred) arch: springs at h - rise."""
    rise = rise or w * 0.85

    def path(c):
        a, b, s, t = cx - w / 2, cx + w / 2, y0 + h - rise, y0 + h
        c.move_to(a, y0)
        c.line_to(a, s)
        c.curve_to(a, s + rise * 0.55, cx - w * 0.22, t - rise * 0.12, cx, t)
        c.curve_to(cx + w * 0.22, t - rise * 0.12, b, s + rise * 0.55, b, s)
        c.line_to(b, y0)
        c.close_path()
    return path


def round_head(cx, y0, w, h):
    def path(c):
        c.move_to(cx - w / 2, y0)
        c.line_to(cx - w / 2, y0 + h - w / 2)
        c.arc_negative(cx, y0 + h - w / 2, w / 2, math.pi, 0)
        c.line_to(cx + w / 2, y0)
        c.close_path()
    return path


def box(x, y, w, h):
    return lambda c: c.rectangle(x, y, w, h)


# ----------------------------------------------------------------------------- facades

def portland():
    bay, fh = 3.2, 4.2
    X, Y = CELL / bay, CELL / fh
    st = np.array([0.79, 0.765, 0.70])
    L = Layers(N, N, tuple(st))
    r = random.Random(1)
    ashlar_lines(L, 0.42 * Y, 1.15 * X, tuple(st * 0.87), 1)
    lt, dk = tuple(st * 1.07), tuple(st * 0.72)

    def window(cx, y, w, h, arched=False, bars=(2, 4)):
        shape = round_head(cx, y, w, h) if arched else box(cx - w / 2, y, w, h)
        big = round_head(cx, y - 3, w + 34, h + 20) if arched else box(cx - w / 2 - 15, y - 3, w + 30, h + 18)
        L.fill(big, colour=lt, height=0.72)
        L.fill(shape, colour=(0.05, 0.05, 0.05), height=0.12)
        g, e = pane(r)
        i = 7
        inner = round_head(cx, y + 4, w - 2 * i, h - 4 - i) if arched else box(cx - w / 2 + i, y + 4, w - 2 * i, h - 4 - i)
        L.fill(inner, colour=g(y, y + h), light=e(y, y + h), height=0.2, smooth=0.93)
        fc = (0.80, 0.79, 0.74)
        for k in range(bars[0] + 1):
            x = cx - w / 2 + i + (w - 2 * i) * k / bars[0]
            L.rect(x - (4 if k in (0, bars[0]) else 2), y + 4, 8 if k in (0, bars[0]) else 4, h - (w / 2 if arched else 0) - 4 - i, colour=fc, height=0.3, smooth=0.5)
        for k in range(bars[1] + 1):
            yy = y + 4 + (h - (w / 2 if arched else 0) - 4 - i) * k / bars[1]
            L.rect(cx - w / 2 + i, yy - (4 if k in (0, bars[1] // 2) else 2), w - 2 * i, 8 if k in (0, bars[1] // 2) else 4, colour=fc, height=0.3, smooth=0.5)
        L.rect(cx - w / 2 - 20, y - 13, w + 40, 13, colour=lt, height=0.9)
        L.rect(cx - w / 2 - 20, y - 17, w + 40, 4, colour=dk, height=0.4)

    for f in range(8):
        y = f * CELL
        for b in range(8):
            cx = b * CELL + CELL / 2
            if f == 0:      # rusticated ground floor with round-headed windows
                if b == 0:
                    for k in range(7):
                        L.rect(0, y + k * CELL / 7, N, 7, colour=tuple(st * 0.6), height=0.1)
                window(cx, y + 0.75 * Y, 1.35 * X, 2.55 * Y, arched=True)
                L.fill(lambda c: (c.move_to(cx - 9, y + 3.22 * Y), c.line_to(cx + 9, y + 3.22 * Y), c.line_to(cx + 15, y + 3.75 * Y), c.line_to(cx - 15, y + 3.75 * Y), c.close_path()), colour=lt, height=0.95)
            elif f == 1:    # the piano nobile, with pediments
                window(cx, y + 0.7 * Y, 1.4 * X, 2.6 * Y, bars=(2, 5))
                L.rect(cx - 0.95 * X, y + 3.42 * Y, 1.9 * X, 9, colour=lt, height=0.95)
                if b % 2:
                    L.fill(lambda c: (c.move_to(cx - 0.95 * X, y + 3.52 * Y), c.line_to(cx + 0.95 * X, y + 3.52 * Y), c.line_to(cx, y + 3.98 * Y), c.close_path()), colour=lt, height=0.9)
                else:
                    L.fill(lambda c: (c.move_to(cx - 0.95 * X, y + 3.52 * Y), c.curve_to(cx - 0.5 * X, y + 4.02 * Y, cx + 0.5 * X, y + 4.02 * Y, cx + 0.95 * X, y + 3.52 * Y), c.close_path()), colour=lt, height=0.9)
            else:
                window(cx, y + 0.8 * Y, 1.3 * X, (2.35 if f % 3 else 1.9) * Y, bars=(2, 4))
                if f % 3 == 2:
                    L.rect(cx - 10, y + 0.8 * Y + 2.35 * Y, 20, 30, colour=lt, height=0.9)
            if f in (1, 2):  # giant pilasters tie two floors together
                L.rect(b * CELL - 0.24 * X, y, 0.48 * X, CELL, colour=lt, height=0.85)
                for k in range(3):
                    L.rect(b * CELL - 0.15 * X + k * 0.12 * X, y + (14 if f == 1 else 0), 3, CELL - (14 if f == 1 else 34), colour=dk, height=0.6)
                if f == 2:
                    L.rect(b * CELL - 0.32 * X, y + CELL - 30, 0.64 * X, 22, colour=lt, height=1.0)
        band = 0.34 if f in (0, 2, 7) else 0.12
        L.rect(0, y + CELL - band * Y, N, band * Y, colour=lt, height=0.95)
        L.rect(0, y + CELL - band * Y - 5, N, 5, colour=dk, height=0.35)
    c, h, s, e = L.arrays()
    save("FacadePortland", weather(c, 11), h, s, e)


def gothic():
    bay, fh = 2.6, 5.2
    X, Y = CELL / bay, CELL / fh
    st = np.array([0.73, 0.62, 0.43])
    L = Layers(N, N, tuple(st))
    r = random.Random(2)
    ashlar_lines(L, 0.36 * Y, 0.9 * X, tuple(st * 0.88), 2)
    lt, dk, deep = tuple(st * 1.1), tuple(st * 0.62), tuple(st * 0.42)
    for f in range(8):
        y = f * CELL
        for b in range(8):
            x0, cx = b * CELL, b * CELL + CELL / 2
            w, h, y0 = 1.5 * X, 3.05 * Y, y + 1.15 * Y
            L.fill(pointed(cx, y0 - 4, w + 26, h + 18, w * 0.62), colour=lt, height=0.8)      # hood mould
            L.fill(pointed(cx, y0, w, h, w * 0.55), colour=deep, height=0.1)
            g, e = pane(r, 0.8, 0.36)
            L.fill(pointed(cx, y0 + 3, w - 12, h - 9, w * 0.52), colour=g(y0, y0 + h), light=e(y0, y0 + h), height=0.18, smooth=0.9)
            for k in (1, 2):                                                                  # mullions, transom, cusped heads
                L.rect(cx - w / 2 + w * k / 3 - 4, y0, 8, h * 0.86, colour=lt, height=0.55)
            L.rect(cx - w / 2, y0 + h * 0.42, w, 8, colour=lt, height=0.55)
            for k in range(3):
                q = cx - w / 2 + w * (k + 0.5) / 3
                L.stroke(pointed(q, y0 + h * 0.42 + 8, w / 3 - 6, h * 0.30, w * 0.2), 5, colour=lt, height=0.55)
                L.stroke(pointed(q, y0, w / 3 - 6, h * 0.41, w * 0.2), 5, colour=lt, height=0.55)
            L.stroke(lambda c: (c.arc(cx, y0 + h * 0.83, w * 0.11, 0, 2 * math.pi)), 5, colour=lt, height=0.55)
            for k in range(4):                                                                # blind tracery below the sill
                q = cx - w * 0.62 + w * 1.24 * (k + 0.5) / 4
                L.fill(pointed(q, y + 0.22 * Y, w * 0.25, 0.78 * Y, w * 0.12), colour=dk, height=0.28)
                L.fill(lambda c: c.arc(q, y + 0.5 * Y, w * 0.06, 0, 2 * math.pi), colour=lt, height=0.6)
            L.rect(x0 - 0.2 * X, y, 0.4 * X, CELL, colour=lt, height=0.95)                    # shaft between the bays
            L.rect(x0 - 0.045 * X, y + 10, 0.09 * X, CELL - 24, colour=dk, height=0.55)
            L.fill(pointed(x0, y + CELL * 0.45, 0.24 * X, 0.9 * Y, 0.2 * X), colour=dk, height=0.5)
        L.rect(0, y, N, 0.1 * Y, colour=lt, height=0.95)
        L.rect(0, y + CELL - 0.62 * Y, N, 0.1 * Y, colour=lt, height=0.95)
        for k in range(40):                                                                   # carved band
            q = (k + 0.5) * N / 40
            L.fill(lambda c: (c.move_to(q, y + CELL - 0.48 * Y), c.line_to(q + 17, y + CELL - 0.27 * Y), c.line_to(q, y + CELL - 0.06 * Y), c.line_to(q - 17, y + CELL - 0.27 * Y), c.close_path()), colour=dk, height=0.3)
    c, h, s, e = L.arrays()
    save("FacadeGothic", weather(c, 12, 0.26, 0.14), h, s, e, strength=6)


def tower():
    """Tall blind panels with cusped heads, and slit windows: the shafts of Parliament's towers."""
    bay, fh = 1.55, 6.2
    X, Y = CELL / bay, CELL / fh
    st = np.array([0.73, 0.62, 0.43])
    L = Layers(N, N, tuple(st))
    r = random.Random(3)
    lt, dk = tuple(st * 1.1), tuple(st * 0.66)
    ashlar_lines(L, 0.36 * Y, 0.8 * X, tuple(st * 0.88), 3)
    for f in range(8):
        y = f * CELL
        for b in range(8):
            cx = b * CELL + CELL / 2
            L.fill(pointed(cx, y + 0.5 * Y, 1.02 * X, 5.0 * Y, 0.7 * X), colour=dk, height=0.25)
            L.fill(pointed(cx, y + 0.62 * Y, 0.78 * X, 4.7 * Y, 0.55 * X), colour=tuple(st * 0.92), height=0.45)
            if b % 2 == 0:
                g, e = pane(r, 0.6, 0.25)
                L.fill(pointed(cx, y + 1.5 * Y, 0.42 * X, 2.6 * Y, 0.3 * X), colour=(0.06, 0.05, 0.04), height=0.05)
                L.fill(pointed(cx, y + 1.56 * Y, 0.33 * X, 2.46 * Y, 0.25 * X), colour=g(y, y + CELL), light=e(y, y + CELL), height=0.1, smooth=0.85)
            else:
                L.fill(lambda c: c.arc(cx, y + 4.0 * Y, 0.2 * X, 0, 2 * math.pi), colour=lt, height=0.7)
            L.rect(b * CELL - 0.13 * X, y, 0.26 * X, CELL, colour=lt, height=0.95)
        L.rect(0, y, N, 0.22 * Y, colour=lt, height=1.0)
        L.rect(0, y + 0.22 * Y, N, 0.06 * Y, colour=dk, height=0.4)
    c, h, s, e = L.arrays()
    save("FacadeTower", weather(c, 13, 0.24, 0.16), h, s, e, strength=6)


def abbey():
    bay, fh = 5.2, 11.0
    X, Y = CELL / bay, CELL / fh
    st = np.array([0.74, 0.70, 0.60])
    L = Layers(N, N, tuple(st))
    r = random.Random(4)
    ashlar_lines(L, 0.55 * Y, 1.0 * X, tuple(st * 0.84), 4, width=1.5)
    lt, deep = tuple(st * 1.08), tuple(st * 0.4)
    for f in range(8):
        y = f * CELL
        for b in range(8):
            cx = b * CELL + CELL / 2
            w, h, y0 = 2.7 * X, 8.2 * Y, y + 1.5 * Y
            L.fill(pointed(cx, y0 - 3, w + 22, h + 14, w), colour=lt, height=0.8)
            L.fill(pointed(cx, y0, w, h, w * 0.92), colour=deep, height=0.1)
            g, e = pane(r, 0.55, 0.5)
            L.fill(pointed(cx, y0 + 2, w - 9, h - 7, w * 0.88), colour=g(y0, y0 + h), light=e(y0, y0 + h), height=0.18, smooth=0.8)
            L.rect(cx - 3, y0, 6, h * 0.66, colour=lt, height=0.55)
            for s in (-1, 1):
                L.stroke(pointed(cx + s * w / 4, y0, w / 2 - 6, h * 0.68, w * 0.42), 5, colour=lt, height=0.55)
            L.stroke(lambda c: c.arc(cx, y0 + h * 0.76, w * 0.17, 0, 2 * math.pi), 5, colour=lt, height=0.55)
            for k in range(5):
                L.rect(cx - w / 2, y0 + h * 0.12 * (k + 1), w, 1.5, colour=(0.05, 0.05, 0.05), height=0.2)
            L.rect(b * CELL - 0.42 * X, y, 0.84 * X, CELL, colour=tuple(st * 1.02), height=0.9)       # buttress
            for k in range(3):
                L.rect(b * CELL - 0.5 * X, y + (k + 1) * CELL / 3.3, 1.0 * X, 5, colour=lt, height=1.0)
        L.rect(0, y, N, 0.35 * Y, colour=lt, height=0.95)
    c, h, s, e = L.arrays()
    save("FacadeAbbey", weather(c, 14, 0.30, 0.20), h, s, e, strength=6)


def brick_tile(name, bay, fh):
    b = cv2.imread(os.path.join(TEX, name)).astype(np.float32)[..., ::-1] / 255
    b = cv2.resize(b, (int(CELL / bay * 1.8), int(CELL / fh * 1.8)), interpolation=cv2.INTER_AREA)
    return np.tile(b, (N // b.shape[0] + 1, N // b.shape[1] + 1, 1))[:N, :N]


def banded():
    """Red brick striped with Portland stone: Norman Shaw's Scotland Yard and Westminster Cathedral."""
    bay, fh = 3.2, 3.8
    X, Y = CELL / bay, CELL / fh
    key = (1.0, 0.0, 1.0)
    st = np.array([0.80, 0.76, 0.68])
    L = Layers(N, N, key)
    r = random.Random(5)
    lt = tuple(st)
    for f in range(8):
        y = f * CELL
        for k in range(3):
            L.rect(0, y + (0.25 + k * 1.27) * Y, N, 0.42 * Y, colour=lt, height=0.6)
        for b in range(8):
            cx = b * CELL + CELL / 2
            w, h, y0 = 1.15 * X, 2.1 * Y, y + 0.85 * Y
            L.fill(round_head(cx, y0 - 4, w + 34, h + 22), colour=lt, height=0.8)
            L.fill(round_head(cx, y0, w, h), colour=(0.05, 0.04, 0.04), height=0.1)
            g, e = pane(r)
            L.fill(round_head(cx, y0 + 4, w - 12, h - 10), colour=g(y0, y0 + h), light=e(y0, y0 + h), height=0.2, smooth=0.92)
            L.rect(cx - 3, y0, 6, h, colour=lt, height=0.35)
            for k in range(1, 4):
                L.rect(cx - w / 2 + 6, y0 + h * 0.75 * k / 3, w - 12, 5, colour=lt, height=0.35)
    c, h, s, e = L.arrays()
    k = (np.abs(c - np.array(key)).max(-1) < 0.3)[..., None]
    c = np.where(k, brick_tile("Brick_Red.jpg", bay, fh) * 1.15, c)
    save("FacadeBanded", weather(c, 15), h, s, e)


def bronze():
    """Portcullis House: bronze ribs over deep-set glass."""
    bay, fh = 3.6, 3.9
    X, Y = CELL / bay, CELL / fh
    L = Layers(N, N, (0.14, 0.115, 0.085), 0.5)
    r = random.Random(6)
    for f in range(8):
        y = f * CELL
        for b in range(8):
            x0, cx = b * CELL, b * CELL + CELL / 2
            for s in (-1, 1):
                g, e = pane(r, 0.9, 0.45)
                L.rect(cx + (s - 1) * 0.68 * X + 0.05 * X, y + 0.75 * Y, 1.26 * X, 2.75 * Y, colour=g(y, y + CELL), light=e(y, y + CELL), height=0.2, smooth=0.95)
            L.rect(x0 - 0.26 * X, y, 0.52 * X, CELL, colour=(0.66, 0.60, 0.48), height=0.95, smooth=0.3)
            L.rect(cx - 0.07 * X, y, 0.14 * X, CELL, colour=(0.2, 0.165, 0.12), height=0.75)
        L.rect(0, y, N, 0.5 * Y, colour=(0.17, 0.14, 0.10), height=0.7)
        L.rect(0, y + 0.5 * Y, N, 0.07 * Y, colour=(0.05, 0.045, 0.04), height=0.3)
    c, h, s, e = L.arrays()
    save("FacadeBronze", c * (0.9 + 0.2 * noise(N, 8, 16)[..., None]), h, s, e, metal=np.where(s > 0.4, 0.35, 0.0))


# ----------------------------------------------------------------------------- plain surfaces

def ashlar():
    n = 1024
    L = Layers(n, n, (0.80, 0.79, 0.76))
    r = random.Random(7)
    for k in range(8):
        x = (k % 2) * 128
        for j in range(-1, 5):
            v = 0.80 * (0.965 + 0.05 * r.random())
            for wrap in (0, n) if j == -1 else (0,):
                L.rect(x + j * 256 + wrap, k * 128, 256, 128, colour=(v, v * 0.985, v * 0.955), height=0.6)
                L.rect(x + j * 256 + wrap, k * 128, 256, 5, colour=(v * 0.72,) * 3, height=0.3)
                L.rect(x + j * 256 + wrap, k * 128, 4, 128, colour=(v * 0.72,) * 3, height=0.3)
    c, h, s, _ = L.arrays()
    g, f = noise(n, 5, 21, 5), noise(n, 128, 22, 3)
    save("Ashlar", c * (0.93 + 0.11 * g[..., None]) * (0.95 + 0.10 * f[..., None]), h + 0.10 * f, 0.22 + 0.12 * g, strength=4)


def plane_leaves():
    """The old leaf cluster, in the paler yellow-green of a London plane."""
    a = cv2.imread(os.path.join(OUT, "Leaves_BaseColor.png"), cv2.IMREAD_UNCHANGED).astype(np.float32) / 255
    c = a[..., :3][..., ::-1]
    c = np.clip(c * np.array([2.5, 1.95, 1.9]) + np.array([0.015, 0.02, 0.0]), 0, 1)
    a[..., :3] = c[..., ::-1]
    cv2.imwrite(os.path.join(OUT, "PlaneLeaves_BaseColor.png"), (a * 255 + 0.5).astype(np.uint8))
    print("wrote PlaneLeaves")


def road_red():
    b = cv2.imread(os.path.join(TEX, "Road_BaseColor.jpg")).astype(np.float32)[..., ::-1] / 255
    l = b.mean(-1, keepdims=True)
    l = 0.5 + (l - l.mean()) * 1.6
    c = np.array([0.46, 0.235, 0.20]) * (l * 2) * (0.9 + 0.2 * noise(b.shape[0], 200, 31, 2)[..., None])
    cv2.imwrite(os.path.join(OUT, "RoadRed_BaseColor.jpg"), (np.clip(c, 0, 1) * 255).astype(np.uint8)[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 90])
    print("wrote RoadRed")


# ----------------------------------------------------------------------------- one-off pictures

def surface(w, h):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    return s, cairo.Context(s)


def png(s, name):
    s.flush()
    a = np.ndarray((s.get_height(), s.get_stride() // 4, 4), np.uint8, s.get_data())[:, :s.get_width(), :3].copy()
    cv2.imwrite(os.path.join(TEX, name), a)
    print("wrote", name)


def clock_dial():
    """Opal glass in a Prussian-blue iron frame, gilded stone round it. The hands are models."""
    n = 1024
    s, c = surface(n, n)
    gold, blue = (0.80, 0.60, 0.22), (0.05, 0.10, 0.24)
    c.set_source_rgb(0.70, 0.60, 0.42)
    c.paint()
    c.set_source_rgb(*gold)
    c.set_line_width(26)
    c.rectangle(16, 16, n - 32, n - 32)
    c.stroke()
    m = n / 2
    for a in range(4):                                         # gilded spandrels
        c.save()
        c.translate(m, m)
        c.rotate(a * math.pi / 2)
        for k in range(6):
            c.set_source_rgb(*(gold if k % 2 == 0 else (0.42, 0.33, 0.2)))
            c.arc(m * 0.80, m * 0.80, 74 - k * 12, 0, 2 * math.pi)
            c.fill()
        c.restore()
    for rad, col in ((486, gold), (470, blue), (456, (0.95, 0.93, 0.84))):
        c.set_source_rgb(*col)
        c.arc(m, m, rad, 0, 2 * math.pi)
        c.fill()
    c.set_source_rgb(*blue)
    for rad, w in ((452, 5), (400, 6), (392, 2), (268, 5), (258, 2), (120, 5), (60, 6)):
        c.set_line_width(w)
        c.arc(m, m, rad, 0, 2 * math.pi)
        c.stroke()
    for k in range(60):
        a = k * math.pi / 30
        c.save()
        c.translate(m, m)
        c.rotate(a)
        c.rectangle(-(8 if k % 5 == 0 else 3), -446, 16 if k % 5 == 0 else 6, 40)
        c.fill()
        c.restore()
    for k in range(24):                                        # tracery in the middle
        a = k * math.pi / 12
        c.set_line_width(4 if k % 2 == 0 else 2)
        c.move_to(m + 60 * math.cos(a), m + 60 * math.sin(a))
        c.line_to(m + 258 * math.cos(a), m + 258 * math.sin(a))
        c.stroke()
        c.set_line_width(3)
        c.arc(m + 226 * math.cos(a), m + 226 * math.sin(a), 27, 0, 2 * math.pi)
        c.stroke()
    c.select_font_face("DejaVu Serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    for k, t in enumerate(["XII", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI"]):
        c.save()
        c.translate(m, m)
        c.rotate(k * math.pi / 6)
        c.translate(0, -282)
        c.scale(0.62 if len(t) > 3 else 0.72, 1.18)
        c.set_font_size(104)
        x = c.text_extents(t)
        c.move_to(-x.x_advance / 2, 0)
        c.show_text(t)
        c.restore()
    png(s, "Clock_Dial.png")


def rose_window():
    n = 512
    s, c = surface(n, n)
    m = n / 2
    c.set_source_rgb(0.70, 0.66, 0.57)
    c.paint()
    r = random.Random(9)
    glass = [(0.10, 0.16, 0.42), (0.42, 0.08, 0.09), (0.12, 0.30, 0.22), (0.48, 0.34, 0.10), (0.18, 0.12, 0.36)]
    c.set_source_rgb(0.12, 0.11, 0.10)
    c.arc(m, m, 240, 0, 2 * math.pi)
    c.fill()
    for ring, (rad, size, num) in enumerate(((198, 30, 16), (132, 26, 16), (74, 20, 8))):
        for k in range(num):
            a = 2 * math.pi * (k + 0.5 * ring) / num
            for q, z in ((1.0, 0), (0.62, 1)):
                c.set_source_rgb(*[v * (1.0 if z == 0 else 1.7) for v in r.choice(glass)])
                c.arc(m + rad * math.cos(a), m + rad * math.sin(a), size * q, 0, 2 * math.pi)
                c.fill()
    c.set_source_rgb(0.74, 0.70, 0.60)
    for rad, w in ((240, 16), (166, 7), (100, 7), (44, 8)):
        c.set_line_width(w)
        c.arc(m, m, rad, 0, 2 * math.pi)
        c.stroke()
    for k in range(16):
        a = 2 * math.pi * k / 16
        c.set_line_width(7)
        c.move_to(m + 44 * math.cos(a), m + 44 * math.sin(a))
        c.line_to(m + 236 * math.cos(a), m + 236 * math.sin(a))
        c.stroke()
    png(s, "Rose_Window.png")


def flag_union():
    """The Union Flag, 2:1, to the usual construction in 60 x 30 units."""
    w, h = 512, 256
    s, c = surface(w, h)
    c.scale(w / 60, h / 30)
    blue, white, red = (0.004, 0.13, 0.41), (0.95, 0.95, 0.95), (0.78, 0.06, 0.18)
    c.set_source_rgb(*blue)
    c.paint()
    c.set_source_rgb(*white)
    c.set_line_width(6)
    for a, b in (((0, 0), (60, 30)), ((60, 0), (0, 30))):
        c.move_to(*a)
        c.line_to(*b)
        c.stroke()
    c.set_source_rgb(*red)
    for clip, line in ((((30, 15), (60, 30), (60, 15)), ((0, 0), (60, 30))), (((30, 15), (0, 30), (30, 30)), ((60, 0), (0, 30))),
                       (((30, 15), (0, 0), (0, 15)), ((0, 0), (60, 30))), (((30, 15), (60, 0), (30, 0)), ((60, 0), (0, 30)))):
        c.save()
        c.move_to(*clip[0])
        for p in clip[1:]:
            c.line_to(*p)
        c.close_path()
        c.clip()
        c.set_line_width(4)
        c.move_to(*line[0])
        c.line_to(*line[1])
        c.stroke()
        c.restore()
    for col, t in ((white, 10), (red, 6)):
        c.set_source_rgb(*col)
        c.rectangle(30 - t / 2, 0, t, 30)
        c.fill()
        c.rectangle(0, 15 - t / 2, 60, t)
        c.fill()
    png(s, "Flag_Union.png")


def signs():
    """Street nameplates, four across and sixty-four down, and the places they go."""
    with open(os.path.join(ROOT, "Tools/Blender/westminster_data.json"), encoding="utf8") as f:
        roads = json.load(f)["roads"]
    names = sorted({r["n"] for r in roads if r["n"] and r["n"] != "Waterloo Bridge"})
    SE = {"York Road", "Lambeth Palace Road", "Lambeth Road", "Belvedere Road", "Royal Street", "Upper Marsh", "Addington Street", "Chicheley Street", "Westminster Bridge Road", "Pratt Walk", "Albert Embankment"}
    W1 = {"Piccadilly", "Albemarle Street", "Berkeley Street", "Dover Street", "Old Bond Street", "Stratton Street", "Bolton Street", "Mayfair Place", "Clarges Street", "Half Moon Street", "Curzon Street", "Stafford Street"}
    WC = {"Strand", "Northumberland Avenue", "Craven Street", "Villiers Street", "Charing Cross Road", "Duncannon Street", "Northumberland Street", "Craven Passage", "Trafalgar Square"}
    special = ["#WESTMINSTER STATION", "#BUS STOP", "#TELEPHONE", "#ROAD CLOSED", "#WESTMINSTER PIER", "#ST JAMES'S PARK STATION", "#CHARING CROSS STATION", "#LONDON EYE PIER"]
    allnames = (special + names)[:256]
    s, c = surface(2048, 4096)
    index = {}
    for i, n in enumerate(allnames):
        x, y = (i % 4) * 512, (i // 4) * 64
        blue = n.startswith("#") and ("STATION" in n)
        red = n in ("#BUS STOP", "#ROAD CLOSED")
        bg, fg = ((0.05, 0.13, 0.45), (0.97,) * 3) if blue else ((0.72, 0.05, 0.05), (0.97,) * 3) if red else ((0.93, 0.93, 0.90), (0.04, 0.04, 0.05))
        c.set_source_rgb(*bg)
        c.rectangle(x, y, 512, 64)
        c.fill()
        c.set_source_rgb(*fg)
        c.set_line_width(2)
        c.rectangle(x + 4, y + 4, 504, 56)
        c.stroke()
        code = "" if n.startswith("#") else "SE1" if n in SE else "W1" if n in W1 else "WC2" if n in WC else "SW1"
        c.select_font_face("DejaVu Sans Condensed", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        size = 38
        t = n.lstrip("#").upper()
        while True:
            c.set_font_size(size)
            w = c.text_extents(t).x_advance
            if w < (400 if code else 480) or size < 12:
                break
            size -= 1
        c.move_to(x + (16 if code else 256 - w / 2), y + 32 + size * 0.36)
        c.show_text(t)
        if code:
            c.set_source_rgb(0.72, 0.05, 0.05)
            c.set_font_size(28)
            c.move_to(x + 498 - c.text_extents(code).x_advance, y + 43)
            c.show_text(code)
        index[n] = i
    png(s, "Signs.png")
    if len(special + names) > 256:
        print("no room for", (special + names)[256:])
    with open(os.path.join(ROOT, "Tools/Textures/westminster_signs.json"), "w", encoding="utf8") as f:
        json.dump(index, f, indent=0, ensure_ascii=False)
    print(len(allnames), "signs")


if __name__ == "__main__":
    for job in (portland, gothic, tower, abbey, banded, bronze, ashlar, road_red, plane_leaves, clock_dial, rose_window, flag_union, signs):
        job()
