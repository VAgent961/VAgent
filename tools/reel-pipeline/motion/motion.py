"""Motion version of an already voiced reel: one continuous camera world (scene.html), 3D plates (art.py).
Reuses the recorded Carla audio and word times, so it spends NO credits and posts nothing.
usage: ~/vagent-render/venv311/bin/python -B motion.py <reel-id>"""
import json, math, re, shutil, subprocess, sys, wave, mimetypes
from pathlib import Path
import numpy as np
from playwright.sync_api import sync_playwright
HERE = Path(__file__).parent; PIPE = HERE.parent; ROOT = PIPE.parents[1]
sys.path.insert(0, str(PIPE)); import pipeline
rid = sys.argv[1]; r = pipeline.load(rid); src = PIPE / "out" / rid; out = PIPE / "out" / f"{rid}-motion"; FPS = 30
facts, bad = pipeline.fact_check(r)
if bad: sys.exit("\n".join(bad))
assert (src / "voice.txt").read_text() == pipeline.spoken(r), "script changed since the take"
heard = json.loads((src / "words.json").read_text())
with wave.open(str(src / "voice.wav")) as w: seconds = w.getnframes() / w.getframerate()
pool, lines = list(heard["words"]), []
for line in r["lines"]:
    shown = [x.replace("_", " ") for x in line["text"].replace("Comment DEMO", "Comment_DEMO").split()]
    lines.append([{**pool.pop(0), "w": w} for w in shown])
assert not pool, "word count mismatch"
starts = [0.0] + [max(lines[n - 1][-1]["t"] + .1, lines[n][0]["t"] - .15) for n in range(1, len(lines))]
total = seconds + 1.4; scenes = []
for n, (line, ws) in enumerate(zip(r["lines"], lines)):
    groups, first = [], 0
    for k, w in enumerate(ws):
        full = k + 1 < len(ws) and len(" ".join(x["w"] for x in ws[first:k + 2])) > 22
        if w["w"][-1] in ".?!,،؟" or k - first == 3 or full or k == len(ws) - 1: groups.append([first, k]); first = k + 1
    scenes.append({**line["scene"], "start": starts[n], "words": ws, "groups": groups})
scenes[0].update(title="زبونك عم يسأل؟", items=["عندكن منّو؟", "بتوصّلوا؟"])
frames = round(total * FPS)
pcm = np.frombuffer(subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(src / "voice.wav"), "-f", "f32le", "-ac", "1", "-ar", "24000", "-"], capture_output=True, check=True).stdout, np.float32)
rms = [float(np.sqrt(np.mean(c ** 2))) if len(c) else 0 for c in (pcm[i * 800:(i + 1) * 800] for i in range(frames))]
peak = float(np.percentile(rms, 95)) or 1; level = [min(1, v / peak) for v in rms]
def serve(route):
    p = route.request.url.split("scene.local/", 1)[1]
    f = HERE / p if p == "scene.html" else out / p if p.startswith("art/") else ROOT / p
    if not f.is_file(): errors.append("missing file: " + p); return route.abort()
    route.fulfill(path=str(f), content_type=mimetypes.guess_type(f.name)[0] or "application/octet-stream")
PROBE = """(moving) => { const bad=[], vis=e=>{for(let x=e;x;x=x.parentElement)if(+getComputedStyle(x).opacity<.99)return false;return true};
 for (const e of document.querySelectorAll('h1 b,.bubble,#cap span,#cta,#box,#ticket strong,.note,.card em,.lang,#brand')) { const b=e.getBoundingClientRect();
  if (!vis(e) || b.bottom<=0 || b.top>=1920) continue; const mid=(b.top+b.bottom)/2; if (mid<120||mid>1800) continue;
  if (b.left<20||b.right>1060||(!moving&&!e.matches('h1 b')&&(b.top<110||b.bottom>1660))) bad.push('outside safe area: '+(e.id||e.className||e.tagName)); }
 const c=document.getElementById('cap').getBoundingClientRect(); if (c.bottom>1680) bad.push('caption too low');
 if (![...document.fonts].filter(f=>f.status==='loaded').length) bad.push('fonts not loaded'); return bad; }"""
errors, issues, checked, video = [], {}, 0, out / "reel.mp4"
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome"); page = b.new_page(viewport={"width": 1080, "height": 1920})
    page.on("pageerror", lambda e: errors.append(str(e))); page.route("http://scene.local/**", serve)
    page.goto("http://scene.local/scene.html")
    page.evaluate("d => setup(d)", {"fps": FPS, "total": total, "scenes": scenes, "level": level})
    page.evaluate("async () => { await Promise.all([...document.fonts].map(f=>f.load())); await Promise.all([...document.images].map(i=>i.decode())) }")
    if "--stills" in sys.argv:
        for i, t in enumerate(sys.argv[sys.argv.index("--stills") + 1].split(",")):
            page.evaluate("i => seek(i)", int(float(t) * FPS)); page.screenshot(path=str(out / f"still{i}.jpg"), type="jpeg", quality=80)
        print(errors, [round(s, 2) for s in starts], round(total, 2)); sys.exit()
    enc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(FPS), "-i", "-", "-i", str(src / "reel.mp4"),
        "-map", "0:v", "-map", "1:a", "-vf", "scale=in_range=pc:out_range=tv,format=yuv420p", "-c:v", "libx264", "-crf", "20", "-maxrate", "6M", "-bufsize", "12M", "-c:a", "copy", "-movflags", "+faststart", str(video)], stdin=subprocess.PIPE)
    for i in range(frames):
        page.evaluate("i => seek(i)", i)
        if i % 6 == 0:
            for x in page.evaluate(PROBE, any(-.25 < i / FPS - a < .45 for a in starts[1:])): issues.setdefault(x, f"{x} @{i / FPS:.1f}s")  # camera moves cross vertical edges on purpose
        enc.stdin.write(page.screenshot(type="jpeg", quality=95))
    enc.stdin.close(); assert enc.wait() == 0
    page.evaluate("i => seek(i)", int(2.8 * FPS)); page.screenshot(path=str(out / "cover.png"))
    for sc in scenes:
        for k, w in enumerate(sc["words"]):
            f = math.ceil(w["t"] * FPS - 1e-6); page.evaluate("i => seek(i)", f)
            shown = page.evaluate("() => document.querySelector('#cap span.cur')?.textContent"); checked += 1
            if shown != w["w"]: errors.append(f"caption out of step at {w['t']}s: {shown!r} vs {w['w']!r}")
    b.close()
info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries", "stream=codec_type,width,height,nb_read_frames,duration", "-of", "json", str(video)], capture_output=True, text=True, check=True).stdout)["streams"]
v = next(s for s in info if s["codec_type"] == "video")
if (v["width"], v["height"]) != (1080, 1920) or abs(int(v["nb_read_frames"]) - frames) > 1 or len(info) != 2: errors.append(f"broken video: {info}")
if "black_start" in subprocess.run(["ffmpeg", "-i", str(video), "-vf", "blackdetect=d=0.2:pix_th=0.03", "-an", "-f", "null", "-"], capture_output=True, text=True).stderr: errors.append("black frames")
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-vf", f"fps=10/{frames / FPS},scale=270:-1,tile=5x2", "-frames:v", "1", str(out / "sheet.jpg")], check=True)
(out / "caption.txt").write_text(r["caption"])
res = {"issues": sorted([*issues.values(), *errors]), "frames": frames, "seconds": round(frames / FPS, 2), "words_checked": checked, "heard": heard["heard"], "bytes": video.stat().st_size, "facts": facts}
(out / "checks.json").write_text(json.dumps(res, ensure_ascii=False, indent=1)); print({k: res[k] for k in res if k != "facts"})
