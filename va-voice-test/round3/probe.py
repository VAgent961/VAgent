"""Spelling probe: says every candidate in probe.json with the config voice and reports what the transcriber heard; commit "[round3 probe]"."""
import asyncio, difflib, json, re, subprocess
from pathlib import Path
import edge_tts
import numpy as np
from faster_whisper import WhisperModel

here = Path(__file__).parent
cfg = json.loads((here / "config.json").read_text())
norm = lambda s: re.sub(r"[\W_ً-ْ]", "", s.lower().translate(str.maketrans("أإآةىڤ", "اااهيف")))
model = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8")

async def say(text):
    for attempt in range(8):
        try:
            c = edge_tts.Communicate(text, cfg["voice"], rate=cfg["rate"], pitch=cfg["pitch"])
            mp3 = b"".join([x["data"] async for x in c.stream() if x["type"] == "audio"])
            if mp3: return mp3
        except Exception as e:
            print("retry:", type(e).__name__)
        await asyncio.sleep(2 * (attempt + 1))
    raise SystemExit("no audio")

for slot, texts in json.loads((here / "probe.json").read_text()).items():
    rows = []
    for t in texts:
        pcm = np.frombuffer(subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "-", "-f", "f32le", "-ac", "1", "-ar", "16000", "-"], input=asyncio.run(say(t)), capture_output=True, check=True).stdout, np.float32)
        heard = " ".join(s.text.strip() for s in model.transcribe(pcm, language="ar", beam_size=5, temperature=0, condition_on_previous_text=False)[0])
        hit = difflib.SequenceMatcher(None, norm(t), norm(heard), autojunk=False).ratio()
        rows.append(f"{hit:.0%} | {t} => {heard}")
    print(f"::notice title=probe {slot}::" + "%0A".join(rows), flush=True)
