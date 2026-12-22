"""Seat fabric, floor, phone screens and the destination board for the train intro.   python train_textures.py <project root>"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
A = os.path.join(ROOT, "Assets/_BigG/")
OUT = A + "Textures/Train/"
os.makedirs(OUT, exist_ok=True)
rng = np.random.default_rng(3)
font = lambda size, bold=True: ImageFont.truetype(A + "UI/Fonts/" + ("Barlow-600.ttf" if bold else "Barlow-500.ttf"), size)

# seat fabric: repeats every 0.4 m
N = 1024
im = Image.new("RGB", (N, N), (24, 36, 62))
d = ImageDraw.Draw(im)
for row in range(16):
    for col in range(8):
        x, y = col * 128 + (64 if row % 2 else 0), row * 64
        c = [(58, 98, 140), (38, 60, 98), (190, 120, 52)][(row * 5 + col * 3) % 7 % 3 if (row + col * 2) % 5 else 2]
        for ox in (0, -N):
            d.polygon([(x + ox + 18, y + 14), (x + ox + 78, y + 14), (x + ox + 66, y + 32), (x + ox + 6, y + 32)], fill=c)
            d.polygon([(x + ox + 90, y + 40), (x + ox + 112, y + 40), (x + ox + 106, y + 50), (x + ox + 84, y + 50)], fill=(46, 72, 112))
a = np.asarray(im, np.float32)
yy, xx = np.mgrid[:N, :N]
weave = 1 + .10 * np.sin(xx * np.pi / 2) * np.sin(yy * np.pi / 2) + rng.normal(0, .05, (N, N))
Image.fromarray(np.clip(a * weave[..., None], 0, 255).astype(np.uint8)).save(OUT + "Seat_Fabric.jpg", quality=92)

# speckled floor
f = np.full((512, 512, 3), (62, 66, 74), np.float32) + rng.normal(0, 3, (512, 512, 1))
for _ in range(2600):
    x, y, c = rng.integers(0, 512), rng.integers(0, 512), rng.choice([34, 44, 98, 120])
    f[y:y + rng.integers(1, 4), x:x + rng.integers(1, 4)] = (c, c, c + 6)
Image.fromarray(np.clip(f, 0, 255).astype(np.uint8)).save(OUT + "Train_Floor.jpg", quality=92)


def screen(name, draw):
    W, H = 660, 1435
    y = np.linspace(0, 1, H)[:, None, None]
    bg = np.array([18, 30, 48]) * (1 - y) + np.array([6, 8, 14]) * y
    im = Image.fromarray(np.broadcast_to(bg, (H, W, 3)).astype(np.uint8))
    d = ImageDraw.Draw(im)
    mid = lambda y, s, size, col=(240, 243, 247), bold=True: d.text((W / 2, y), s, font=font(size, bold), fill=col, anchor="mm")
    d.text((62, 56), "09:41", font=font(38), fill=(235, 238, 242), anchor="lm")
    d.rounded_rectangle((540, 42, 598, 70), 7, outline=(235, 238, 242), width=3)
    d.rectangle((546, 48, 580, 64), fill=(235, 238, 242))
    draw(d, mid, W, H)
    im.save(OUT + name)


def avatar(d, W):
    d.ellipse((W / 2 - 118, 300, W / 2 + 118, 536), fill=(70, 88, 112))
    d.text((W / 2, 420), "JR", font=font(104), fill=(232, 237, 243), anchor="mm")


def handset(d, x, y, r, col, down):
    d.ellipse((x - r, y - r, x + r, y + r), fill=col)
    ic = Image.new("L", (200, 200), 0)
    q = ImageDraw.Draw(ic)
    q.arc((22, 60, 178, 216), 200, 340, fill=255, width=30)
    q.rounded_rectangle((14, 92, 62, 142), 10, fill=255)
    q.rounded_rectangle((138, 92, 186, 142), 10, fill=255)
    ic = ic.rotate(0 if down else 135, resample=Image.BICUBIC).resize((int(r * 1.3),) * 2)
    d._image.paste((255, 255, 255), (int(x - r * .65), int(y - r * .65)), ic)


def calling(d, mid, W, H):
    mid(170, "Incoming call", 40, (150, 165, 184), False)
    avatar(d, W)
    mid(612, "Josiah Richards", 72)
    mid(686, "Work", 40, (150, 165, 184), False)
    handset(d, 170, 1180, 74, (206, 52, 46), True)
    handset(d, W - 170, 1180, 74, (44, 168, 84), False)
    d.text((170, 1290), "Decline", font=font(34, False), fill=(200, 206, 214), anchor="mm")
    d.text((W - 170, 1290), "Answer", font=font(34, False), fill=(200, 206, 214), anchor="mm")


def ended(d, mid, W, H):
    mid(170, "Call ended", 46, (226, 96, 84))
    avatar(d, W)
    mid(612, "Josiah Richards", 72)
    mid(690, "00:58", 46, (150, 165, 184), False)


screen("Phone_Calling.png", calling)
screen("Phone_Ended.png", ended)

# amber dot-matrix board over the door
W, H = 192, 24
t = Image.new("L", (W, H), 0)
ImageDraw.Draw(t).text((W / 2, H / 2), "London Charing Cross", font=font(17), fill=255, anchor="mm")
m = np.asarray(t, np.float32) / 255
k = 8
dots = np.zeros((H * k, W * k, 3), np.float32)
cy, cx = np.mgrid[:k, :k] - (k - 1) / 2
dot = np.clip(3.4 - np.hypot(cx, cy), 0, 1)
for c, v in enumerate((255, 150, 30)):
    dots[..., c] = np.kron(np.where(m > .42, 1, .035), dot) * v
Image.fromarray(dots.astype(np.uint8)).save(OUT + "Train_Board.png")
print("wrote", OUT)
