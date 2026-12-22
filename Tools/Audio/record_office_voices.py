"""
The stand-in voices for the office scene, made with Kokoro (Apache 2.0). One plain 24 kHz file per line.

    python Tools/Audio/record_office_voices.py <project root> <kokoro-v1.0.onnx> <voices-v1.0.bin>
"""
import os
import sys

import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro

ROOT, MODEL, VOICES = sys.argv[1:4]
sys.path.insert(0, os.path.join(ROOT, "Tools/Audio"))
from office_scene import FIRST, LINES                         # noqa: E402

k = Kokoro(MODEL, VOICES)
for i, (who, words, _, speed) in enumerate(LINES, FIRST):
    a, sr = k.create(words, voice={"PETER": "bm_daniel", "JOSIAH": "bm_lewis"}[who], speed=speed, lang="en-gb")
    loud = np.where(np.abs(a) > .012)[0]
    a = a[max(0, loud[0] - 1200):loud[-1] + 2400]
    sf.write(os.path.join(ROOT, f"Tools/Audio/OfficeVoices/{i}.wav"), a, sr)
    print(i, who, round(len(a) / sr, 2), words, flush=True)
