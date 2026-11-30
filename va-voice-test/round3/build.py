"""Round 3 voice tuning: `python3 build.py v2` makes v2.mp3 + v2.json from config.json.
Next round: patch config.json (never start over), build the next number, commit with "[round3 v2]" to get it on Telegram."""
import asyncio, json, subprocess, sys
from pathlib import Path
import edge_tts
import numpy as np

HERE = Path(__file__).parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.resolve().parents[1] / "tools/marketing-render"))
import voice_ar  # read-only reuse of squeeze()
cfg = json.loads((HERE / "config.json").read_text())
name = sys.argv[1]
out = HERE / f"{name}.mp3"
if out.exists():
    sys.exit(f"{out.name} already exists: use the next number")

def spoken(line):
    for a, b in cfg["say"].items():  # pronunciation patches, applied in order
        line = line.replace(a, b)
    return line

async def synth(text, rate, pitch):
    for attempt in range(15):
        audio, words = bytearray(), []
        async def read():
            c = edge_tts.Communicate(text, cfg["voice"], rate=rate, pitch=pitch, boundary="WordBoundary")
            async for x in c.stream():
                if x["type"] == "audio": audio.extend(x["data"])
                elif x["type"] == "WordBoundary":
                    words.append({"word": x["text"], "start": round(x["offset"] / 1e7, 3), "end": round((x["offset"] + x["duration"]) / 1e7, 3)})
        try:
            await asyncio.wait_for(read(), 40)
            if audio and words: return bytes(audio), words
        except Exception as e:
            print("retry:", type(e).__name__, flush=True)
        await asyncio.sleep(min(2 * (attempt + 1), 8))
    sys.exit("no audio from the voice")

SR = 24000

def render(text, prosody):
    """One TTS request -> (samples, word timings)."""
    mp3, words = asyncio.run(synth(text, prosody.get("rate", cfg["rate"]), prosody.get("pitch", cfg["pitch"])))
    pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "-", "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"], input=mp3, capture_output=True, check=True).stdout
    audio = np.frombuffer(pcm, np.float32)
    if cfg.get("max_pause"):  # shorten long breaks and move the word timings with them
        voice_ar.PAUSE = cfg["max_pause"]
        audio, words = voice_ar.squeeze(audio, words)
    return audio.copy(), [{**w, "start": round(float(w["start"]), 3), "end": round(float(w["end"]), 3)} for w in words]

def breathe(audio, words):
    """cfg["gaps"] {word: seconds}: a tiny silence after that word, cut at the quietest point before the next one."""
    for k in range(len(words) - 1):
        sec = cfg.get("gaps", {}).get(words[k]["word"])
        if not sec: continue
        lo, hi = int((words[k]["end"] - 0.04) * SR), int((words[k + 1]["start"] + 0.04) * SR)
        step, fade = SR // 200, SR // 125
        cut = min(range(lo, max(hi - step, lo + 1), step // 2), key=lambda a: float(np.square(audio[a:a + step]).mean())) + step // 2
        left, right = audio[:cut].copy(), audio[cut:].copy()
        left[-fade:] *= np.linspace(1, 0, fade); right[:fade] *= np.linspace(0, 1, fade)
        audio = np.concatenate([left, np.zeros(int(sec * SR), np.float32), right])
        for n, w in enumerate(words[k + 1:], k + 1):
            words[n] = {**w, "start": round(w["start"] + sec, 3), "end": round(w["end"] + sec, 3)}
    return audio, words

def trim(audio, head=0.05):
    """Cut leading/trailing silence, keeping `head` / cfg["tail"] seconds. Returns (audio, seconds cut at the start)."""
    loud = np.flatnonzero(np.abs(audio) > 0.006)
    a, z = max(loud[0] - int(head * SR), 0), min(loud[-1] + int(cfg["tail"] * SR), len(audio))
    out, fade = audio[a:z].copy(), SR // 50
    out[-fade:] *= np.linspace(1, 0, fade)
    return out, a / SR

said = [spoken(l) for l in cfg["lines"]]
# one request per line so each gets its own rate/pitch; silence is trimmed and the line gap is set here
parts, words, segments, t = [], [], [], 0.0
for n, line in enumerate(said):
    audio, got = breathe(*render(line, cfg["prosody"][n]))
    audio, cut = trim(audio)
    got = [{**w, "start": round(max(w["start"] - cut, 0) + t, 3), "end": round(w["end"] - cut + t, 3)} for w in got]
    words += got
    segments.append({"line": line, "start": got[0]["start"], "end": got[-1]["end"]})
    if n < len(said) - 1:
        audio = np.concatenate([audio, np.zeros(max(int((cfg["line_gap"] - cfg["tail"] - 0.05) * SR), 0), np.float32)])
    parts.append(audio); t += len(audio) / SR
pcm = np.concatenate(parts).tobytes()
subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "f32le", "-ac", "1", "-ar", "24000", "-i", "-", "-af", cfg["audio_filter"], "-ar", "48000", "-b:a", "160k", str(out)], input=pcm, check=True)
(HERE / f"{name}.json").write_text(json.dumps({"config": cfg, "segments": segments, "words": words}, ensure_ascii=False, indent=1))
print(out.name, f"{words[-1]['end']:.1f}s", len(words), "words")
