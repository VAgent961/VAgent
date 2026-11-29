"""Sends the benchmark clip to the owner's Telegram through HQ (the workflow's own token; no secret here)."""
import subprocess, sys, urllib.error, urllib.parse
from pathlib import Path
import job

out = Path(sys.argv[1])
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(out / "silma_full.wav"), "-b:a", "128k", str(out / "silma_full.mp3")], check=True)
note = (out / "note.txt").read_text() + " Run: " + sys.argv[2]
try:
    print(job.hq(raw=(out / "silma_full.mp3").read_bytes(), query={"action": "audition", "note": note}))
    print("::notice title=SILMA telegram::sent")
except Exception as e:
    print(f"::error title=SILMA telegram::{e}"); sys.exit(1)
