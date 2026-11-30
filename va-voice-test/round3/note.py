"""Runs in the silma-test workflow: sends note.txt as one Telegram text message; commit "[round3 note]"."""
import sys
from pathlib import Path
here = Path(__file__).parent
sys.path.insert(0, str(here.parents[1] / "tools/marketing-render"))
import job

got = job.hq(raw=(here / "note.txt").read_bytes(), query={"action": "note"})
print(f"::notice title=Round 3::sent note by bot @{got.get('bot')}")
