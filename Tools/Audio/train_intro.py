"""
The sound and timing of the train intro.

    python Tools/Audio/train_intro.py <project root>

Reads the plain voice recordings in Tools/Audio/TrainVoices (24 kHz, one file per line) and writes, in Assets/_BigG/Intro:
  * Voice/01.ogg ... : each line, with Josiah put down a phone line;
  * Train.ogg and Score.ogg (both loop), Buzz.ogg, LineDead.ogg, TitleHit.ogg;
  * TrainIntro.json  : when every line, shot and event happens. The animation (Tools/Blender/train_gareth.py) and the
    game (Scripts/Intro/TrainIntro.cs) both follow it.
Change a pause or a camera here and run this again; if times move, run train_gareth.py too.
Needs numpy, scipy, soundfile.
"""
import json
import os
import sys

import numpy as np
import soundfile as sf
from scipy.signal import butter, resample_poly, sosfilt

ROOT = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
SRC = os.path.join(ROOT, "Tools/Audio/TrainVoices")
OUT = os.path.join(ROOT, "Assets/_BigG/Intro")
SR = 44100
rng = np.random.default_rng(22)

# (speaker, words, pause before the line)
LINES = [
    ("GARETH", "Josiah. I'm on the train.", 8.0),
    ("JOSIAH", "Good. Anyone sitting near you?", .45),
    ("GARETH", "No. Carriage is empty. What's wrong?", .45),
    ("JOSIAH", "There's a conspiracy, Gareth. Against the Prime Minister.", .9),
    ("GARETH", "You mean a leadership challenge.", .9),
    ("JOSIAH", "No. I mean a conspiracy. Names. Dates. Money. People inside the building.", .45),
    ("GARETH", "Then we take it upstairs.", .7),
    ("JOSIAH", "Upstairs might be in on it.", .6),
    ("JOSIAH", "Listen to me. We're civil servants. We don't pick sides, and we do not get involved. Not directly.", 1.1),
    ("GARETH", "Not directly.", .7),
    ("JOSIAH", "No emails. No statements. Nothing with our names on it.", .5),
    ("GARETH", "So what do we do?", .8),
    ("JOSIAH", "We watch. We listen. And we make sure the right people find out.", .5),
    ("JOSIAH", "Get off at Charing Cross, and walk. And Gareth? Don't use your work phone again.", .9),
    ("GARETH", "Josiah. This is my work phone.", .9),
]


def band(x, lo, hi, order=4):
    if lo:
        x = sosfilt(butter(order, lo, "high", fs=SR, output="sos"), x)
    if hi:
        x = sosfilt(butter(order, hi, "low", fs=SR, output="sos"), x)
    return x


def level(x, rms):
    loud = np.abs(x) > 0.02 * np.abs(x).max()
    return x * rms / (np.sqrt(np.mean(x[loud] ** 2)) + 1e-9)


def write(name, x, peak=.95):
    m = np.abs(x).max()
    if m > peak:
        x = x * peak / m
    with sf.SoundFile(os.path.join(OUT, name), "w", SR, 1, format="OGG", subtype="VORBIS") as f:
        for i in range(0, len(x), SR):              # libvorbis overflows on one huge write
            f.write(x[i:i + SR].astype(np.float32))


os.makedirs(os.path.join(OUT, "Voice"), exist_ok=True)
t, lines = 0.0, []
for i, (who, words, pause) in enumerate(LINES, 1):
    raw, sr = sf.read(os.path.join(SRC, f"{i:02d}.wav"))
    x = resample_poly(raw, 147, 80)                 # 24 kHz -> 44.1 kHz
    if who == "JOSIAH":
        x = band(x, 380, 3300)
        x = np.tanh(level(x, .22) * 2.2) / 2.2
        x += band(rng.normal(0, .004, len(x)), 500, 3000)
        x = level(band(x, 380, 3600), .085)
        fade = np.minimum(1, np.minimum(np.arange(len(x)), np.arange(len(x))[::-1]) / 900)
        x *= fade
    else:
        x = level(band(x, 75, None, 2), .125)
        wet = np.zeros(len(x) + SR // 4)            # a small, soft-furnished room
        wet[:len(x)] = x
        for d, g in ((.011, .16), (.019, .11), (.031, .08), (.047, .05)):
            k = int(d * SR)
            wet[k:k + len(x)] += band(x, 200, 4000, 2) * g
        x = wet
    write(f"Voice/{i:02d}.ogg", x)
    t += pause
    dur = len(raw) / sr
    lines.append(dict(speaker=who, text=words, start=round(t, 2), end=round(t + dur, 2)))
    t += dur
L = lambda n: lines[n - 1]
hang = round(L(15)["end"] + .45, 2)
fade_out = round(hang + 5.0, 2)
length = round(fade_out + 4.4, 2)
buzzes = [2.9, 4.4, 5.9]

# ---------------------------------------------------------------- beds
n = SR * 12


def noise(shape):
    """Noise with the given spectrum. Made with an FFT, so it joins up at the ends."""
    f = np.fft.rfftfreq(n, 1 / SR)
    spec = np.fft.rfft(rng.normal(size=n)) * shape(np.maximum(f, 1))
    x = np.fft.irfft(spec, n)
    return x / x.std()


bed = .055 * noise(lambda f: np.exp(-((np.log(f) - np.log(62)) / .55) ** 2)) \
    + .018 * noise(lambda f: np.exp(-((np.log(f) - np.log(260)) / .6) ** 2)) \
    + .0055 * noise(lambda f: np.exp(-((np.log(f) - np.log(1500)) / .8) ** 2))
tt = np.arange(n) / SR
bed *= 1 + .16 * np.sin(2 * np.pi * tt / 6) + .1 * np.sin(2 * np.pi * tt / 2.4 + 1)
for k in range(9):                                  # rail joints: two axles, then two more
    for off, g in ((0, 1), (.17, .8), (.52, .55), (.69, .45)):
        at = int((k * 12 / 9 + off + rng.normal(0, .006)) * SR)
        m = int(.16 * SR)
        s = np.arange(m) / SR
        hit = (np.sin(2 * np.pi * 88 * s) * np.exp(-s * 38) * .11 + band(rng.normal(size=m), 250, 1400) * np.exp(-s * 75) * .05) * g
        bed[(at + np.arange(m)) % n] += hit
write("Train.ogg", bed)

m = int(.95 * SR)
s = np.arange(m) / SR
buzz = np.sign(np.sin(2 * np.pi * 158 * s)) * .5 + np.sin(2 * np.pi * 316 * s) * .3
buzz = band(buzz, 120, 1300) * np.clip(np.minimum(s / .03, (.92 - s) / .05), 0, 1) * (1 + .3 * np.sin(2 * np.pi * 23 * s))
write("Buzz.ogg", level(buzz, .07))

s = np.arange(int(1.5 * SR)) / SR
dead = sum(np.sin(2 * np.pi * 420 * s) * ((s > a) & (s < a + .19)) for a in (.12, .5, .88))
click = np.zeros(len(s)); click[:300] = rng.normal(size=300) * np.exp(-np.arange(300) / 60)
write("LineDead.ogg", level(band(dead + click, 300, 3300), .05))

levels = [[0, 0], [L(4)["start"], 0], [L(4)["end"], .35], [L(9)["start"], .55], [L(9)["end"], .85], [hang, .7], [fade_out - .1, 1], [fade_out, 0]]
n = SR * 24                                          # loops; the game sets how loud it is from the levels above
s = np.arange(n) / SR
turns = lambda f: round(f * 24) / 24                 # whole turns in the loop, so it joins up
drone = np.zeros(n)
for f, g in ((36.7, .9), (55, .7), (73.4, .5), (110.3, .22), (146.8, .12), (174.6, .10)):   # D, with a low minor third on top
    drone += g * np.sin(2 * np.pi * turns(f) * s + 1.7 * np.sin(2 * np.pi * s * turns(.11) + f)) * (1 + .35 * np.sin(2 * np.pi * s * turns(.07 + f / 4000) + f))
air = .25 * noise(lambda f: np.exp(-((np.log(f) - np.log(350)) / .5) ** 2)) * .6 * (1 + .6 * np.sin(2 * np.pi * s * turns(.11)))
write("Score.ogg", drone * .05 + air * .03)
h = np.arange(int(3.4 * SR)) / SR                    # one low hit as the title lands
hit = .5 * np.sin(2 * np.pi * (34 * h + 9 * (1 - np.exp(-h * 9)))) * np.exp(-h * 1.15) + band(rng.normal(size=len(h)), 60, 900) * np.exp(-h * 16) * .3
write("TitleHit.ogg", hit * np.minimum(1, (h[-1] - h) / .8))

# ---------------------------------------------------------------- shots
# Positions are where the set was modelled: x to Gareth's left (the window), y behind him, z up. He sits at the origin.


def V(p): return dict(x=round(-p[0], 3), y=round(p[2], 3), z=round(-p[1], 3))


EYES = (0, .02, 1.27)
AISLE = dict(a=(-1.0, -4.7, 1.42), b=(-1.0, -4.1, 1.38), la=(-.42, 0, 1.02), lens=36)
FRONT = dict(a=(-.30, -1.62, 1.24), b=(-.27, -1.52, 1.24), la=(-.03, 0, 1.17), lens=42)
NEAR = dict(a=(.16, -1.12, 1.27), b=(.14, -1.02, 1.27), la=(-.02, 0, 1.25), lens=58)
SIDE = dict(a=(-.98, -1.12, 1.30), b=(-.92, -1.04, 1.30), la=(0, -.03, 1.22), lens=62)
LOW = dict(a=(.02, -1.34, 1.02), b=(.02, -1.16, 1.05), la=(-.03, 0, 1.21), lens=50)
OUT_A = dict(a=(2.35, -1.55, 1.42), b=(1.95, -1.3, 1.38), la=(-.02, -.12, 1.16), lens=42, outside=True)
OUT_B = dict(a=(1.75, -.95, 1.34), b=(1.6, -.8, 1.33), la=(0, 0, 1.24), lens=58, outside=True)
PHONE = dict(a=(-.27, .13, 1.42), b=(-.25, .10, 1.39), la=(-.06, -.36, .93), lens=46, focus=(-.06, -.34, .95))
PHONE_END = dict(PHONE)
BACK = dict(a=(-1.02, 2.7, 1.5), b=(-1.02, 3.3, 1.55), la=(-.5, -1.2, 1.05), lens=32)
cut = lambda a, b: (L(a)["end"] + L(b)["start"]) / 2
plan = [(0, OUT_A), (4.55, PHONE), (6.75, FRONT), (cut(1, 2), AISLE), (cut(2, 3), FRONT), (L(4)["start"] - .15, NEAR),
        (cut(5, 6), SIDE), (cut(6, 7), FRONT), (cut(7, 8), SIDE), (L(9)["start"] - .3, LOW), (cut(10, 11), OUT_B),
        (cut(11, 12), FRONT), (cut(12, 13), AISLE), (cut(13, 14), SIDE), (L(15)["start"] - .45, NEAR),
        (hang + 1.35, PHONE_END), (hang + 3.0, BACK)]
shots = []
for start, c in plan:
    look = c["la"]
    shots.append({"start": round(start, 2), "from": V(c["a"]), "to": V(c["b"]), "look": V(look), "focus": V(c.get("focus", EYES)),
                  "lens": c["lens"], "outside": bool(c.get("outside"))})
json.dump(dict(answer=6.4, hangUp=hang, fadeOut=fade_out, length=length, buzzes=buzzes, score=[dict(time=round(a, 2), level=b) for a, b in levels], lines=lines, shots=shots),
          open(os.path.join(OUT, "TrainIntro.json"), "w"), indent=2)
print("length", length, "hang", hang, "fade", fade_out)

# ---------------------------------------------------------------- the words, for recording other voices
def stamp(t):
    ms = round(t * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


with open(os.path.join(OUT, "Subtitles.srt"), "w", encoding="utf-8", newline="\r\n") as f:
    for i, l in enumerate(lines, 1):
        f.write(f"{i}\n{stamp(l['start'])} --> {stamp(l['end'])}\n{l['speaker']}: {l['text']}\n\n")
