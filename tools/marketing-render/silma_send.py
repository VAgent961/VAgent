"""Sends the benchmark clip to the owner's Telegram through HQ (the workflow's own token; no secret here)."""
import subprocess, sys, urllib.error, urllib.parse
from pathlib import Path
import job

out = Path(sys.argv[1])
note = (out / "note.txt").read_text() + "\nRun: " + sys.argv[2]
failed = False
for wav in sorted(out.glob("silma_*.wav")):  # one message per variant, so they can be compared on the phone
    mp3 = wav.with_suffix(".mp3")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-b:a", "128k", str(mp3)], check=True)
    try:
        got = job.hq(raw=mp3.read_bytes(), query={"action": "audition", "note": f"CLIP {wav.stem[6:]}\n{note}"})
        print(f"::notice title=SILMA telegram::sent {wav.stem[6:]} by bot @{got.get('bot')}")
    except Exception as e:
        failed = True; print(f"::error title=SILMA telegram::{e}")
sys.exit(1 if failed else 0)
