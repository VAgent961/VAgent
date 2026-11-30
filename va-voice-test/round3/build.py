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

def own_take():
    """cfg["source"]: use a recorded take instead of TTS: trim, gentle cleanup, one constant gain to cfg["loudness"] + limiter."""
    a, z = cfg["trim"]
    base = f"atrim={a}:{z},asetpts=PTS-STARTPTS,{cfg['cleanup']}"
    cmd = ["ffmpeg", "-hide_banner", "-nostats", "-i", str(HERE / cfg["source"])]
    log = subprocess.run(cmd + ["-af", base + ",ebur128", "-f", "null", "-"], capture_output=True, check=True).stderr.decode()
    gain = cfg["loudness"] - float(log.rsplit("I:", 1)[1].split()[0])
    af = f"{base},volume={gain:.2f}dB,{cfg['audio_filter']},afade=t=in:d=0.03,afade=t=out:st={z - a - 0.12:.3f}:d=0.12"
    subprocess.run(cmd + ["-loglevel", "error", "-af", af, "-ar", "48000", "-b:a", "160k", str(out)], check=True)
    # no word timings for a recording; the lines are the intended script, times can be added from a transcript
    (HERE / f"{name}.json").write_text(json.dumps({"config": cfg, "segments": [{"line": l, "start": None, "end": None} for l in cfg["lines"]], "words": []}, ensure_ascii=False, indent=1))
    print(out.name, f"{z - a:.1f}s", f"gain {gain:+.1f}dB")

if cfg.get("track"):  # an already cleaned voice track: copied byte for byte, timings come from its own json
    out.write_bytes((HERE / cfg["track"]).read_bytes())
    made = json.loads((HERE / cfg["track"]).with_suffix(".json").read_text())
    (HERE / f"{name}.json").write_text(json.dumps({**made, "config": cfg}, ensure_ascii=False, indent=1))
    print(out.name, "copy of", cfg["track"])
    sys.exit()

if cfg.get("source"):
    own_take()
    sys.exit()

def spoken(line):
    for a, b in cfg["say"].items():  # pronunciation patches, applied in order
        line = line.replace(a, b)
    return line

async def synth(text):
    for attempt in range(15):
        audio, words = bytearray(), []
        async def read():
            c = edge_tts.Communicate(text, cfg["voice"], rate=cfg["rate"], pitch=cfg["pitch"], boundary="WordBoundary")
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

def render(text):
    """One TTS request -> (samples, word timings)."""
    mp3, words = asyncio.run(synth(text))
    pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "-", "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"], input=mp3, capture_output=True, check=True).stdout
    return np.frombuffer(pcm, np.float32).copy(), words

def trim(audio, head=0.05):
    """Cut leading/trailing silence, keeping `head` / cfg["tail"] seconds. Returns (audio, seconds cut at the start)."""
    loud = np.flatnonzero(np.abs(audio) > 0.006)
    a, z = max(loud[0] - int(head * SR), 0), min(loud[-1] + int(cfg["tail"] * SR), len(audio))
    out, fade = audio[a:z].copy(), SR // 50
    out[-fade:] *= np.linspace(1, 0, fade)
    return out, a / SR

said = [spoken(l) for l in cfg["lines"]]
# one take: a single request, nothing spliced inside speech, so intonation and word links stay as the voice made them
audio, words = render(cfg["join"].join(said))
voice_ar.PAUSE = cfg["max_pause"]  # only shortens the long full-silence breaks between sentences
audio, words = voice_ar.squeeze(audio, words)
audio, cut = trim(audio)
words = [{**w, "start": round(max(w["start"] - cut, 0), 3), "end": round(w["end"] - cut, 3)} for w in words]
segments, at = [], 0  # per script line: match the words, in order, to the line that contains them
for line in said:
    got, pos = [], 0
    while at < len(words) and (i := line.find(words[at]["word"], pos)) >= 0:
        got.append(words[at]); pos = i + len(words[at]["word"]); at += 1
    segments.append({"line": line, "start": got[0]["start"] if got else None, "end": got[-1]["end"] if got else None})
if at != len(words): print("warning: segment timings incomplete")
pcm = audio.tobytes()
# one constant gain to the target loudness (dynamic loudnorm pumps the voice and sounds processed)
log = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-f", "f32le", "-ac", "1", "-ar", str(SR), "-i", "-", "-af", "ebur128", "-f", "null", "-"], input=pcm, capture_output=True, check=True).stderr.decode()
gain = cfg["loudness"] - float(log.rsplit("I:", 1)[1].split()[0])
af = f"volume={gain:.2f}dB,{cfg['audio_filter']}"
subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "f32le", "-ac", "1", "-ar", "24000", "-i", "-", "-af", af, "-ar", "48000", "-b:a", "160k", str(out)], input=pcm, check=True)
(HERE / f"{name}.json").write_text(json.dumps({"config": cfg, "segments": segments, "words": words}, ensure_ascii=False, indent=1))
print(out.name, f"{words[-1]['end']:.1f}s", len(words), "words")
