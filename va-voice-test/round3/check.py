"""Transcript match of saved clips against one clip's Arabic spoken text: `check.py v2 v1 v2` (first name = reference); commit "[round3 check v2]" runs it without sending."""
import difflib, json, re, subprocess, sys
from pathlib import Path
import numpy as np
from faster_whisper import WhisperModel

here = Path(__file__).parent
ref, *clips = sys.argv[1:]
norm = lambda s: re.sub(r"[\W_ً-ْ]", "", s.lower().translate(str.maketrans("أإآةىڤ", "اااهيف")))
want = norm(" ".join(s["line"] for s in json.loads((here / f"{ref}.json").read_text())["segments"]))
model = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8")
for c in clips:
    pcm = np.frombuffer(subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(here / f"{c}.mp3"), "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                                       capture_output=True, check=True).stdout, np.float32)
    seg, _ = model.transcribe(pcm, language="ar", beam_size=5, temperature=0, condition_on_previous_text=False, word_timestamps=True)
    seg = list(seg)
    heard = " ".join(s.text.strip() for s in seg)
    if c == ref:  # word timings, for clips that have none (recordings)
        print(f"::notice title=words {c}::" + json.dumps([[w.word.strip(), round(w.start, 2), round(w.end, 2)] for s in seg for w in s.words], ensure_ascii=False, separators=(",", ":")), flush=True)
    hit = sum(m.size for m in difflib.SequenceMatcher(None, want, norm(heard), autojunk=False).get_matching_blocks()) / len(want)
    print(f"::notice title=check {c}::match {hit:.0%} · {heard}", flush=True)
