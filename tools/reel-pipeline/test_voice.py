"""`~/vagent-render/venv311/bin/python -B test_voice.py`: a cut download never re-synthesizes or double-charges (no network)."""
import functools, io, json, subprocess, tempfile, time, urllib.request, wave
from pathlib import Path
import ledger, pipeline as p

tmp = Path(tempfile.mkdtemp()); path = tmp / "l.json"
for name in ("reserve", "recorded", "settle", "release"): setattr(ledger, name, functools.partial(getattr(ledger, name), path=path))
buf = io.BytesIO()
with wave.open(buf, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000); w.writeframes(b"\1\0" * 80000)  # 10 s
good, calls, cut = buf.getvalue(), [], [True]
def fake(req, timeout):
    if req.data:
        calls.append(1); return io.BytesIO(json.dumps({"data": {"id": "j1", "totalCost": 1 / 3, "mediaUrl": "https://x/a.wav"}}).encode())
    return io.BytesIO(good[:len(good) // 2] if cut[0] else good)
urllib.request.urlopen, time.sleep, p.api_key, p.OUT = fake, lambda s: None, lambda: "k", tmp
r, d = {"id": "t", "lines": [{"text": "كلمة " * 20}]}, tmp / "t"; d.mkdir()
try: p.voice(r, d); raise AssertionError("cut audio accepted")
except SystemExit as x: assert "no new credits" in str(x), x
assert not (d / "voice.wav").exists() and p.saved(p.spoken(r), d)["link"]
cut[0] = False
assert round(p.voice(r, d)[1]) == 10
entries = [e for m in json.loads(path.read_text()).values() for e in m]
assert len(calls) == 1 and len(entries) == 1 and entries[0]["state"] == "spent", (calls, entries)
# Hamsa's streaming WAV (no sizes) already on disk is used as it is, even when the link has expired
stream = bytearray(good); stream[4:8] = stream[40:44] = b"\xff" * 4
def expired(req, timeout): raise AssertionError("network used for a recording already on disk")
urllib.request.urlopen = expired
(d / "voice.wav").unlink(); (d / "voice.src").write_bytes(stream)
assert round(p.voice(r, d)[1]) == 10 and len(calls) == 1
print("voice download ok: one synthesis, one charge, cut audio refused")
