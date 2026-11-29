"""Transcript match of saved clips against one clip's Arabic spoken text: `check.py v2 v1 v2` (first name = reference); commit "[round3 check v2]" runs it without sending."""
import difflib, json, re, sys
from pathlib import Path
from faster_whisper import WhisperModel

here = Path(__file__).parent
ref, *clips = sys.argv[1:]
norm = lambda s: re.sub(r"[\W_ً-ْ]", "", s.lower().translate(str.maketrans("أإآةىڤ", "اااهيف")))
want = norm(" ".join(s["line"] for s in json.loads((here / f"{ref}.json").read_text())["segments"]))
model = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8")
for c in clips:
    seg, _ = model.transcribe(str(here / f"{c}.mp3"), language="ar", beam_size=5, temperature=0, condition_on_previous_text=False)
    heard = " ".join(s.text.strip() for s in seg)
    hit = sum(m.size for m in difflib.SequenceMatcher(None, want, norm(heard), autojunk=False).get_matching_blocks()) / len(want)
    print(f"::notice title=check {c}::match {hit:.0%} · {heard}", flush=True)
