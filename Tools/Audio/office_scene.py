"""
The sound and timing of the second scene: Josiah and Peter at the Cabinet Office, straight after the train.

    python Tools/Audio/office_scene.py <project root>

Reads the plain recordings in Tools/Audio/OfficeVoices and writes, in Assets/_BigG/Intro:
  * OfficeVoice/16.ogg ... : the lines. The numbers carry on from the train, so own voices can share one folder;
  * Room.ogg (loops) and Door.ogg;
  * OfficeScene.json  : when every line and shot happens. Tools/Blender/office_cast.py and Scripts/Intro/OfficeScene.cs follow it;
  * OfficeSubtitles.srt.
Change a word, a pause or a camera here and run this again; if times move, run office_cast.py too.
Needs numpy, scipy, soundfile.
"""
import json
import os
import sys

FIRST = 16
# (speaker, words, pause before the line, speed of the stand-in voice)
LINES = [
    ("PETER", "Was that Gareth?", 5.2, .95),
    ("JOSIAH", "He's on his way in. Is that door shut?", .8, .97),
    ("PETER", "It's shut. How bad is it?", .7, .97),
    ("JOSIAH", "This country has already felt enough turmoil this month, Peter. I won't let it have any more.", 1.0, .95),
    ("PETER", "You mean Sterling.", .6, .95),
    ("JOSIAH", "Elizabeth Sterling. A Labour Prime Minister walks up to the lectern, and declares the metaphysical deficit. The whole country was in uproar.", .6, .97),
    ("PETER", "I took the minutes. I still don't know what it means.", .7, .97),
    ("JOSIAH", "Nobody does. Luckily, Mariah Banu has returned.", .6, .95),
    ("PETER", "Labour's Prime Minister before Sterling. And now, after her.", .6, .97),
    ("JOSIAH", "She's the only reason things are calm. And somebody in this building wants her gone.", .8, .93),
    ("PETER", "What do you need me to do?", 1.1, .95),
    ("JOSIAH", "Bring Gareth straight up. Nothing in the diary. Nothing in writing.", .6, .97),
    ("PETER", "And if anyone asks?", .6, .97),
    ("JOSIAH", "We discussed the Christmas rota.", .9, .93),
]

if __name__ == "__main__":
    import numpy as np
    import soundfile as sf
    from scipy.signal import butter, resample_poly, sosfilt

    ROOT = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
    OUT = os.path.join(ROOT, "Assets/_BigG/Intro")
    SR = 44100
    rng = np.random.default_rng(70)

    def band(x, lo, hi, order=2):
        if lo:
            x = sosfilt(butter(order, lo, "high", fs=SR, output="sos"), x)
        if hi:
            x = sosfilt(butter(order, hi, "low", fs=SR, output="sos"), x)
        return x

    def level(x, rms):
        loud = np.abs(x) > 0.02 * np.abs(x).max()
        return x * rms / (np.sqrt(np.mean(x[loud] ** 2)) + 1e-9)

    def write(name, x, peak=.95):
        x = x * min(1, peak / np.abs(x).max())
        with sf.SoundFile(os.path.join(OUT, name), "w", SR, 1, format="OGG", subtype="VORBIS") as f:
            for i in range(0, len(x), SR):          # libvorbis overflows on one huge write
                f.write(x[i:i + SR].astype(np.float32))

    # ------------------------------------------------------------ the lines
    os.makedirs(os.path.join(OUT, "OfficeVoice"), exist_ok=True)
    t, lines = 0.0, []
    for i, (who, words, pause, _) in enumerate(LINES, FIRST):
        raw, sr = sf.read(os.path.join(ROOT, f"Tools/Audio/OfficeVoices/{i}.wav"))
        x = level(band(resample_poly(raw, 147, 80), 75, None), .125)
        wet = np.zeros(len(x) + SR // 3)            # a tall panelled room: a little more echo than the train
        wet[:len(x)] = x
        for d, g in ((.013, .15), (.023, .12), (.037, .10), (.059, .07), (.083, .05), (.121, .03)):
            k = int(d * SR)
            wet[k:k + len(x)] += band(x, 200, 3800) * g
        write(f"OfficeVoice/{i}.ogg", wet)
        t += pause
        lines.append(dict(speaker=who, text=words, start=round(t, 2), end=round(t + len(raw) / sr, 2)))
        t += len(raw) / sr
    L = lambda n: lines[n - FIRST]
    fade_out = round(L(29)["end"] + 2.6, 2)
    length = round(fade_out + 1.4, 2)

    # ------------------------------------------------------------ the room
    n = SR * 16

    def noise(centre, width):
        """Noise around one pitch. Made with an FFT, so it joins up at the ends."""
        f = np.maximum(np.fft.rfftfreq(n, 1 / SR), 1)
        x = np.fft.irfft(np.fft.rfft(rng.normal(size=n)) * np.exp(-((np.log(f) - np.log(centre)) / width) ** 2), n)
        return x / x.std()

    s = np.arange(n) / SR
    room = .010 * noise(85, .5) * (1 + .5 * np.sin(2 * np.pi * s / 16)) + .0035 * noise(420, .7) * (1 + .5 * np.sin(2 * np.pi * s / 8 + 1))   # Whitehall, through old glass
    for k in range(16):                             # a clock on the shelf
        m = int(.05 * SR)
        u = np.arange(m) / SR
        pitch = 2100 if k % 2 else 1750
        tick = (np.sin(2 * np.pi * pitch * u) * .5 + rng.normal(size=m) * .5) * np.exp(-u * 210) * .020
        room[int((k + .3) * SR):][:m] += band(tick, 700, 5000)
    write("Room.ogg", room)

    u = np.arange(int(1.3 * SR)) / SR               # a heavy door: the latch, then the weight of it
    def thud(at, f, decay, g):
        v = np.maximum(u - at, 0)
        return (u >= at) * np.sin(2 * np.pi * (f * v + 5 * (1 - np.exp(-v * 25)))) * np.exp(-v * decay) * g
    def clack(at, lo, hi, decay, g):
        v = np.maximum(u - at, 0)
        return band((u >= at) * rng.normal(size=len(u)) * np.exp(-v * decay), lo, hi) * g
    door = thud(.10, 62, 16, .8) + clack(.10, 90, 1200, 34, .5) + clack(.02, 1400, 5000, 160, .25) + clack(.27, 1200, 4500, 120, .35)
    for d, g in ((.05, .22), (.11, .14), (.19, .08)):
        k = int(d * SR)
        door[k:] += band(door, None, 1500)[:-k] * g
    write("Door.ogg", door * .55)

    # ------------------------------------------------------------ shots
    # Room coordinates as modelled in office_set.py: x along the window wall, y towards the windows, z up.
    # Josiah stands at (-.60, .90), Peter at (.75, .60). The camera stays on the fireplace side of the two of them.
    def V(p): return dict(x=round(-p[0], 3), y=round(p[2], 3), z=round(-p[1], 3))

    JF, PF = (-.55, .86, 1.60), (.69, .58, 1.56)    # their faces
    WIDE = dict(a=(-2.35, -1.95, 1.50), b=(-2.05, -1.80, 1.50), la=(.22, .95, 1.30), lens=28, focus=JF)
    WINDOW = dict(a=(-1.62, .10, 1.62), b=(-1.52, .16, 1.62), la=(-.40, .92, 1.56), lens=50, focus=JF)
    OVER_J = dict(a=(-1.16, .52, 1.66), b=(-1.12, .47, 1.66), la=(.72, .60, 1.43), lens=46, focus=PF)
    OVER_P = dict(a=(1.36, .12, 1.64), b=(1.30, .09, 1.64), la=(-.52, .86, 1.44), lens=46, focus=JF)
    CLOSE_J = dict(a=(.42, .02, 1.58), b=(.34, .08, 1.58), la=(-.54, .87, 1.585), lens=66, focus=JF)
    CLOSE_P = dict(a=(-.22, -.16, 1.55), b=(-.16, -.10, 1.55), la=(.69, .59, 1.535), lens=66, focus=PF)
    TWO = dict(a=(-.05, -1.75, 1.48), b=(.03, -1.62, 1.48), la=(.05, .80, 1.36), lens=38, focus=(.05, .70, 1.5))
    END = dict(a=(2.30, -1.75, 1.75), b=(2.55, -1.95, 1.80), la=(-.20, .80, 1.22), lens=30, focus=JF)
    cut = lambda n: (L(n)["end"] + L(n + 1)["start"]) / 2
    plan = [(0, WIDE), (L(17)["start"] - .5, WINDOW), (cut(17), OVER_J), (L(19)["start"] - .45, OVER_P), (cut(19), CLOSE_P), (cut(20), CLOSE_J),
            (L(21)["start"] + 4.4, TWO), (cut(21), OVER_J), (cut(22), OVER_P), (cut(23), CLOSE_P), (cut(24), CLOSE_J), (L(26)["start"] - .4, OVER_J),
            (cut(26), OVER_P), (cut(27), CLOSE_P), (L(29)["start"] - .55, CLOSE_J), (L(29)["end"] + .55, END)]
    shots = [{"start": round(at, 2), "from": V(c["a"]), "to": V(c["b"]), "look": V(c["la"]), "focus": V(c["focus"]), "lens": c["lens"], "outside": False} for at, c in plan]
    score = [[0, 0], [L(19)["start"], .12], [L(21)["end"], .4], [L(23)["end"], .3], [L(25)["end"], .8], [L(28)["end"], .55], [L(29)["end"] + .3, .9], [fade_out, .75], [length, 0]]
    json.dump(dict(fadeOut=fade_out, length=length, door=1.5, score=[dict(time=round(a, 2), level=b) for a, b in score], lines=lines, shots=shots),
              open(os.path.join(OUT, "OfficeScene.json"), "w"), indent=2)
    print("length", length)

    def stamp(t):
        ms = round(t * 1000)
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"

    with open(os.path.join(OUT, "OfficeSubtitles.srt"), "w", encoding="utf-8", newline="\r\n") as f:
        for i, l in enumerate(lines, 1):
            f.write(f"{i}\n{stamp(l['start'])} --> {stamp(l['end'])}\n{l['speaker']}: {l['text']}\n\n")
