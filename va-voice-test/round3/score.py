"""Compares the free neural voices on the Round 3 script (commit "[round3 pick]"): what a transcriber hears, English words kept, longest pause."""
import asyncio, difflib, json, re, subprocess
from pathlib import Path
import edge_tts
import numpy as np
from faster_whisper import WhisperModel

cfg = json.loads((Path(__file__).parent / "config.json").read_text())
text = " ".join(cfg["lines"])
VOICES = ["ar-LB-RamiNeural", "ar-LB-LaylaNeural", "en-US-AndrewMultilingualNeural", "en-US-BrianMultilingualNeural",
          "en-US-AvaMultilingualNeural", "en-US-EmmaMultilingualNeural", "fr-FR-RemyMultilingualNeural", "fr-FR-VivienneMultilingualNeural"]
norm = lambda s: re.sub(r"[\W_ً-ْ]", "", s.lower().translate(str.maketrans("أإآةى", "اااهي")))
english = re.findall(r"[A-Za-z]+", text)
model = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8")
for v in VOICES:
    mp3 = f"/tmp/{v}.mp3"
    for attempt in range(4):
        try:
            asyncio.run(asyncio.wait_for(edge_tts.Communicate(text, v, rate=cfg["rate"]).save(mp3), 40)); break
        except Exception as e:
            err = type(e).__name__
    else:
        print(f"::notice title={v}::no audio ({err})"); continue
    pcm = np.frombuffer(subprocess.run(["ffmpeg", "-loglevel", "error", "-i", mp3, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                                       capture_output=True, check=True).stdout, np.float32)
    seg, _ = model.transcribe(pcm, language="ar", beam_size=5, temperature=0, condition_on_previous_text=False)
    heard = " ".join(s.text.strip() for s in seg)
    a, b = norm(text), norm(heard)
    match = sum(m.size for m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()) / len(a)
    kept = sum(w.lower() in heard.lower() for w in english)
    loud = np.flatnonzero(np.abs(pcm) > 0.01)
    pause = np.diff(loud).max() / 16000
    print(f"::notice title={v}::match {match:.0%} · english {kept}/{len(english)} · {len(pcm)/16000:.1f}s · longest pause {pause:.2f}s · {heard}", flush=True)
