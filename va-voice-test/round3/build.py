"""Round 3 voice tuning: `python3 build.py v2` makes v2.mp3 + v2.json from config.json.
Next round: patch config.json (never start over), build the next number, commit with "[round3 v2]" to get it on Telegram."""
import asyncio, json, subprocess, sys
from pathlib import Path
import edge_tts

HERE = Path(__file__).parent
cfg = json.loads((HERE / "config.json").read_text())
name = sys.argv[1]
out = HERE / f"{name}.mp3"
if out.exists():
    sys.exit(f"{out.name} already exists: use the next number")

def spoken(line):
    for a, b in cfg["say"].items():  # pronunciation patches, applied in order
        line = line.replace(a, b)
    return line

async def synth(text):
    for attempt in range(5):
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
        await asyncio.sleep(2 * (attempt + 1))
    sys.exit("no audio from the voice")

said = [spoken(l) for l in cfg["lines"]]
mp3, words = asyncio.run(synth(cfg["join"].join(said)))  # one request: no stitched pauses between lines
subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "-", "-af", cfg["audio_filter"], "-ar", "48000", "-b:a", "160k", str(out)], input=mp3, check=True)
(HERE / f"{name}.json").write_text(json.dumps({"config": cfg, "spoken": said, "words": words}, ensure_ascii=False, indent=1))
print(out.name, f"{words[-1]['end']:.1f}s", len(words), "words")
