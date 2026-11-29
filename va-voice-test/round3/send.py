"""Runs in the silma-test workflow (its OIDC identity is what HQ accepts): `send.py v1` sends that clip to the owner's Telegram."""
import sys
from pathlib import Path
here = Path(__file__).parent
sys.path.insert(0, str(here.parents[1] / "tools/marketing-render"))
import json, job

name = sys.argv[1]
cfg = json.loads((here / f"{name}.json").read_text())["config"]
got = job.hq(raw=(here / f"{name}.mp3").read_bytes(), query={"action": "audition",
             "note": f"CLIP {name}\nRound 3 · {cfg['voice']} · rate {cfg['rate']}\nReply with your listening notes."})
print(f"::notice title=Round 3::sent {name} by bot @{got.get('bot')}")
