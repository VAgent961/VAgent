"""Animated ad scene (HyperFrames): Claude Pet talks to the viewer through one story beat per script line.
render(reel, out_dir, take) -> (issues, frames, sync). Local only: no network, no credits, posts nothing.
Needs the pinned CLI in ~/vagent-render/hf (npm i hyperframes@0.10.2)."""
import html, json, math, os, shutil, subprocess, wave
from pathlib import Path
import numpy as np
import align

HERE = Path(__file__).parent
ROOT = HERE.parents[2]
HF = Path.home() / "vagent-render/hf/node_modules/.bin/hyperframes"
FPS, RATE, TAIL = 30, 48000, 1.7
ENV = {**os.environ, "HYPERFRAMES_NO_TELEMETRY": "1", "DO_NOT_TRACK": "1", "HYPERFRAMES_SKIP_SKILLS": "1"}
e = lambda s: html.escape(str(s))

def timeline(r, made):
    """Word times per line: from the audio itself when voiced, estimated for a silent preview."""
    said, shown = [], []
    for n, line in enumerate(r["lines"]):
        keep = lambda s: align_tokens(s)
        a, b = keep(line.get("say", line["text"])), keep(line["text"])
        if len(a) != len(b): raise SystemExit(f"line {n + 1}: caption and spoken text have different word counts")
        said += a; shown += [(n, w.replace("_", " ")) for w in b]
    sync = {}
    if made:
        got = align.words(made[0], said)
        sync = {"heard": got["heard"], "pauses_pinned": got["pauses_pinned"]}
        times = got["words"]
    else:  # about 2.2 words a second, a short breath between lines
        times, at, last = [], .12, 0
        for tok, (n, _) in zip(said, shown):
            if n != last: at += .3; last = n
            d = max(.24, len(tok) * .075)
            times.append({"t": round(at, 3), "end": round(at + d * .92, 3)}); at += d
    lines = [[] for _ in r["lines"]]
    for t, (n, w) in zip(times, shown): lines[n].append({"w": w, "t": t["t"], "end": t["end"]})
    starts = [0.0] + [round(max(lines[n - 1][-1]["t"] + .1, lines[n][0]["t"] - .15), 3) for n in range(1, len(lines))]
    voice_end = made[1] if made else times[-1]["end"]
    total = round(math.ceil((voice_end + TAIL) * FPS) / FPS, 3)
    return lines, starts, total, sync

def align_tokens(s):
    import re
    return re.sub(r"(ڤي|V) (إيجنت|Agent)|Comment DEMO", lambda m: m[0].replace(" ", "_"), s).split()

def groups(ws):
    """Short caption groups: end on punctuation, 4 words, or about 20 characters."""
    out, first = [], 0
    for k, w in enumerate(ws):
        full = k + 1 < len(ws) and len(" ".join(x["w"] for x in ws[first:k + 2])) > 22
        if w["w"][-1] in ".?!,،؟" or k - first == 3 or full or k == len(ws) - 1: out.append(ws[first:k + 1]); first = k + 1
    return out

# ── the host: Claude Pet's own 12×8 pixel body (claude-pet/renderer/sprites.js), rigged in parts ──
def pet():
    legs = "".join(f'<rect class="leg" id="leg{i}" x="{x}" y="6" width="1" height="2"/>' for i, x in enumerate((2, 4, 7, 9)))
    eye = lambda i, x: (f'<g id="eye{i}"><rect x="{x}" y=".95" width="1" height="1.3" fill="#141413"/><rect class="glint" x="{x + .55}" y="1.1" width=".3" height=".3" fill="#fff"/></g>'
                        f'<path id="joy{i}" d="M{x - .15} 2 L{x + .5} 1.15 L{x + 1.15} 2" fill="none" stroke="#141413" stroke-width=".36" opacity="0"/>')
    return f'''<svg id="pet" viewBox="-1.5 -2 15 10.2" width="480" height="326">
<g id="petlegs" fill="#CA7C5D" shape-rendering="crispEdges">{legs}</g>
<g id="petbody">
 <g id="armL"><rect x="0" y="2" width="2.05" height="2" fill="#CA7C5D"/></g><g id="armR"><rect x="9.95" y="2" width="2.05" height="2" fill="#CA7C5D"/></g>
 <rect x="2" y="0" width="8" height="6.05" fill="#CA7C5D" shape-rendering="crispEdges"/>
 <rect x="2" y="5.55" width="8" height=".5" fill="#A9533A" opacity=".55"/><rect x="2.35" y=".3" width="2.2" height=".28" fill="#F4B196"/>
 <path d="M1.75 1.9 C1.6 -1.75 10.4 -1.75 10.25 1.9" fill="none" stroke="#141413" stroke-width=".34"/>
 <rect x="1.45" y="1.35" width=".75" height="1.7" rx=".28" fill="#141413"/><rect x="9.8" y="1.35" width=".75" height="1.7" rx=".28" fill="#141413"/>
 <g id="brows" stroke="#141413" stroke-width=".22" opacity="0"><path d="M2.9 .75 L4.1 .4"/><path d="M7.9 .4 L9.1 .75"/></g>
 <g id="eyes">{eye(0, 3)}{eye(1, 8)}</g>
 <rect x="2.55" y="2.65" width=".9" height=".42" fill="#F4B196" opacity=".9"/><rect x="8.55" y="2.65" width=".9" height=".42" fill="#F4B196" opacity=".9"/>
 <rect id="mouth" x="5.25" y="3.2" width="1.5" height=".24" rx=".1" fill="#141413"/><rect id="tongue" x="5.55" y="3.9" width=".9" height=".25" fill="#F4B196" opacity="0"/>
 <path d="M1.9 3 C2.1 4.5 3.1 4.8 4.15 4.75" fill="none" stroke="#141413" stroke-width=".22"/><rect x="3.95" y="4.5" width=".75" height=".5" rx=".2" fill="#141413"/>
 <path id="sweat" d="M10.9 .1 Q11.55 1.05 10.9 1.35 Q10.25 1.05 10.9 .1Z" fill="#6AA6C8" opacity="0"/>
</g></svg>'''

def owner():
    grid = ["....hhhhhh....", "...hhhhhhhh...", "...hssssssh...", "...skssssks...", "...ssssssss...", "...sskssksss...", "....sskkss....", "..ggggggggggcc", ".gggwwwwwwggcc", ".ggwwwwwwwwsc.", ".sgwwwwwwwwg..", "..gwwwwwwwwg..", "..pppppppppp..", "..ppp....ppp.."]
    col = {"h": "#3B2A22", "s": "#E8B48F", "k": "#141413", "g": "#2F6F5E", "w": "#F3F1EA", "c": "#B5532F", "p": "#33302C"}
    rects = "".join(f'<rect x="{x}" y="{y}" width="1.03" height="1.03" fill="{col[c]}"/>' for y, row in enumerate(grid) for x, c in enumerate(row) if c in col)
    return f'<svg viewBox="0 -2 14 16" width="270" height="309" shape-rendering="crispEdges"><g id="steam" stroke="#8A857C" stroke-width=".35" fill="none"><path d="M12.3 6.5 q-.6 -.8 0 -1.6 t0 -1.6"/><path d="M13.5 6.5 q-.6 -.8 0 -1.6 t0 -1.6"/></g>{rects}</svg>'

CHECK = '<svg viewBox="0 0 24 24" width="46" height="46"><circle cx="12" cy="12" r="12" fill="#2F6F5E"/><path d="M6.5 12.5l3.6 3.6L17.5 8.6" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>'

def beat_html(i, b):
    """Static markup of one story beat. Returns (html, [(css selector, seconds after the beat starts, kind, sound)])."""
    p, cues = f"b{i}", []
    def cue(sel, at, kind, sound=None): cues.append((sel, at, kind, sound))
    k = b["kind"]
    if k == "inbox":
        body = f'<div class="chat"><div class="bar"><i></i><span>{e(b["who"])}</span><b id="{p}badge">{len(b["msgs"])}</b></div>'
        for n, m in enumerate(b["msgs"]):
            body += f'<div class="msg in" id="{p}m{n}">{e(m)}</div>'
            if i or n: cue(f"#{p}m{n}", .12 + n * .62, "left", "pop")  # the very first message is on the first frame (cover)
        body += "</div>"; cue(f"#{p}badge", .12 + len(b["msgs"]) * .62, "pop", "buzz")
    elif k == "reply":
        body = f'''<div class="chat"><div class="bar"><i></i><span>{e(b["who"])}</span></div><div class="msg in" id="{p}ask">{e(b["ask"])}</div>
<div class="msg out typing" id="{p}dots"><u></u><u></u><u></u></div><div class="msg out" id="{p}ans">{e(b["answer"])}</div>
<div class="stamp" id="{p}ok">{CHECK}<span>{e(b["stamp"])}</span></div></div>'''
        cue(f"#{p}ask", .05, "left", "pop"); cue(f"#{p}dots", .45, "dots"); cue(f"#{p}ans", 1.15, "right", "send"); cue(f"#{p}ok", 1.7, "pop", "chime")
    elif k == "organize":
        body = '<div class="board">'
        for n, (tag, what) in enumerate(b["cards"]):
            body += f'<div class="ticket" id="{p}c{n}"><small>{e(tag)}</small><strong dir="auto">{e(what)}</strong><span id="{p}k{n}">{CHECK}</span></div>'
            cue(f"#{p}c{n}", .1 + n * .55, "right", "pop"); cue(f"#{p}k{n}", .45 + n * .55, "pop", "tick")
        body += f'<div class="owner" id="{p}owner">{owner()}<div class="note">{e(b["happy"])}</div></div></div>'
        cue(f"#{p}owner", .15 + len(b["cards"]) * .55, "up", "chime")
    elif k == "end":
        body = f'''<div class="end"><div class="comment" id="{p}box"><small>{e(b["box"])}</small><strong dir="ltr">{"".join(f'<em>{c}</em>' for c in "DEMO")}</strong><span id="{p}send">↑</span></div>
<div class="follow" id="{p}follow">{e(b["follow"])}</div><div class="why" id="{p}why">{e(b["why"])}</div></div>'''
        cue(f"#{p}box", .05, "up", "pop"); cue(f"#{p}send", .95, "pop", "send"); cue(f"#{p}follow", 1.15, "pop", "chime"); cue(f"#{p}why", 1.4, "up")
    else: raise SystemExit(f"unknown beat {k}")
    title = "".join(f'<b dir="auto">{e(w)}</b> ' for w in b["title"].split("|"))
    return f'<section class="beat" id="{p}" data-kind="{k}"><h1 dir="{"ltr" if b["title"].isascii() else "rtl"}">{title}</h1>{body}</section>', cues

def sounds(cues, total, voice):
    """Small synthesised effects under the voice (no files, no licences)."""
    out = np.zeros(int(total * RATE) + 1, np.float32)
    if voice is not None: out[:len(voice)] += voice[:len(out)]
    def tone(f0, f1, dur, vol):
        t = np.arange(int(dur * RATE)) / RATE
        phase = 2 * np.pi * np.cumsum(np.linspace(f0, f1, len(t))) / RATE
        return (np.sin(phase) * np.minimum(1, t / .004) * np.exp(-t / (dur * .3)) * vol).astype(np.float32)
    lib = {"pop": [(0, tone(420, 820, .12, .16))], "send": [(0, tone(500, 1300, .18, .11))], "tick": [(0, tone(1500, 1500, .06, .1))],
           "buzz": [(0, tone(180, 170, .12, .16)), (.14, tone(180, 170, .12, .16))], "chime": [(0, tone(880, 880, .35, .1)), (.09, tone(1318, 1318, .45, .09))],
           "whoosh": [(0, tone(240, 620, .22, .06))]}
    quiet = .55 if voice is not None else 1.0
    for at, name in cues:
        for off, s in lib[name]:
            a = int((at + off) * RATE); n = min(len(s), len(out) - a)
            if n > 0: out[a:a + n] += s[:n] * quiet
    return np.clip(out, -1, 1)

def render(r, d, made):
    lines, starts, total, sync = timeline(r, made)
    beats = r["ad"]["beats"]
    if len(beats) != len(lines): raise SystemExit("ad.beats needs one beat per script line")
    proj = d / "hf"; shutil.rmtree(proj, ignore_errors=True); assets = proj / "assets"; (assets / "fonts").mkdir(parents=True)
    for f in ("Alexandria.ttf", "IBMPlexSansArabic-Bold.ttf", "IBMPlexSansArabic-SemiBold.ttf"): shutil.copy(ROOT / "tools/marketing-render/fonts" / f, assets / "fonts" / f)
    shutil.copy(ROOT / "www/vendor/gsap.min.js", assets / "gsap.min.js")
    shutil.copy(ROOT / "assets/brand/lockup.svg", assets / "lockup.svg")
    voice = None
    if made:
        raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(made[0]), "-f", "f32le", "-ac", "1", "-ar", str(RATE), "-"], capture_output=True, check=True).stdout
        voice = np.frombuffer(raw, np.float32)
    # mouth: loudness of the real take, per frame (silent preview: the estimated word times)
    frames = round(total * FPS)
    allw = [w for ws in lines for w in ws]
    if made:
        hop = RATE // FPS
        rms = [float(np.sqrt(np.mean(c ** 2))) if len(c) else 0.0 for c in (voice[i * hop:(i + 1) * hop] for i in range(frames))]
        peak = float(np.percentile([v for v in rms if v > .005] or [1], 92))
        level = [round(min(1.0, v / peak), 3) if v > .008 else 0 for v in rms]
    else:
        level = [round(next((.35 + .55 * abs(math.sin(i / FPS * 17)) for w in allw if w["t"] <= i / FPS < w["end"]), 0), 3) for i in range(frames)]
    sections, cues, caps = [], [], []
    for i, b in enumerate(beats):
        mark, cs = beat_html(i, b); sections.append(mark)
        end = starts[i + 1] if i + 1 < len(starts) else total
        span = end - starts[i]
        last = max(at for _, at, _, _ in cs)
        squeeze = min(1.0, max(.3, (span - .55) / last)) if last else 1.0  # every item lands inside its beat
        cues += [{"sel": s, "at": round(starts[i] + at * squeeze, 3), "kind": k, "sound": snd} for s, at, k, snd in cs]
        for g in groups(lines[i]): caps.append(g)
    spans, flat = [], []
    for n, g in enumerate(caps):
        spans.append(f'<p class="cg" id="cg{n}" dir="rtl">' + " ".join(f'<span id="w{len(flat) + k}" dir="auto">{e(w["w"])}</span>' for k, w in enumerate(g)) + "</p>")
        flat += [{**w, "g": n} for w in g]
    sfx = [(c["at"], c["sound"]) for c in cues if c["sound"]] + [(s, "whoosh") for s in starts[1:]]
    mix = sounds(sfx, total, voice)
    raw_wav = d / "mix.raw.wav"
    with wave.open(str(raw_wav), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes((mix * 32767).astype("<i2").tobytes())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw_wav), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11" if made else "volume=10dB", "-ar", str(RATE), "-ac", "2", str(assets / "mix.wav")], check=True)
    data = {"fps": FPS, "total": total, "starts": starts, "kinds": [b["kind"] for b in beats], "words": flat, "level": level, "cues": cues}
    page = (HERE / "scene.html").read_text()
    for key, val in {"__TOTAL__": str(total), "__BEATS__": "\n".join(sections), "__CAPS__": "".join(spans), "__PET__": pet(), "__DATA__": json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")}.items():
        page = page.replace(key, val)
    (proj / "index.html").write_text(page)
    (proj / "hyperframes.json").write_text(json.dumps({"paths": {"assets": "assets"}}))
    issues = []
    # 1. HyperFrames' own lint, runtime, layout, motion and contrast checks, inside the Reels safe area
    res = subprocess.run([str(HF), "check", str(proj), "--json", "--samples", "30", "--at-transitions", "--safe-zone", "reels", "--no-cache"], capture_output=True, text=True, env=ENV)
    (d / "check.json").write_text(res.stdout)
    try: report = json.loads(res.stdout[res.stdout.index("{"):])
    except ValueError: raise SystemExit("hyperframes check gave no report:\n" + (res.stdout + res.stderr)[-800:])
    if not report.get("ok"): issues.append("hyperframes check failed (see check.json)")
    # 2. captions in step with the voice, nothing clipped or overlapping (every word, plus every 5th frame)
    issues += probe(proj, data, sync)
    if issues: print("\n".join(issues))
    video = d / "reel.mp4"
    res = subprocess.run([str(HF), "render", str(proj), "-o", str(video), "-f", str(FPS), "--crf", "20"], capture_output=True, text=True, env=ENV)
    if res.returncode or not video.exists(): raise SystemExit("hyperframes render failed:\n" + (res.stdout + res.stderr)[-1200:])
    export(video)
    streams = json.loads(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries", "stream=codec_type,width,height,nb_read_frames", "-of", "json", str(video)], capture_output=True, text=True, check=True).stdout)["streams"]
    v = next(s for s in streams if s["codec_type"] == "video")
    if (v["width"], v["height"]) != (1080, 1920) or abs(int(v["nb_read_frames"]) - frames) > 1: issues.append(f"broken video: {v}")
    if not any(s["codec_type"] == "audio" for s in streams): issues.append("no audio track")
    if "black_start" in subprocess.run(["ffmpeg", "-i", str(video), "-vf", "blackdetect=d=0.2:pix_th=0.03", "-an", "-f", "null", "-"], capture_output=True, text=True).stderr: issues.append("black frames")
    if video.stat().st_size > 15_000_000: issues.append("video over 15 MB: too big for the review queue")
    cover = min(total - .1, lines[0][-1]["end"])
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(cover), "-i", str(video), "-frames:v", "1", str(d / "cover.png")], check=True)
    ends = [(starts[i + 1] if i + 1 < len(starts) else total) for i in range(len(starts))]
    picks = [int(t * FPS) for s, en in zip(starts, ends) for t in (s + (en - s) * .45, en - .15)]
    sel = "+".join(f"eq(n\\,{p})" for p in picks)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-vf", f"select='{sel}',scale=360:-1,tile=4x2", "-frames:v", "1", str(d / "sheet.jpg")], check=True)
    return sorted(set(issues)), frames, sync

PROBE = """() => { const bad=[], W=1080, vis=el=>{for(let x=el;x&&x!==document.body;x=x.parentElement){const c=getComputedStyle(x);if(c.display==='none'||c.visibility==='hidden'||+c.opacity<.98)return false}return true};
 const box=el=>el.getBoundingClientRect();
 for (const el of document.querySelectorAll('.cg span,h1 b,.msg,.bar,.stamp,.ticket,.note,.comment,.follow,.why,#brand')) { if(!vis(el))continue; const b=box(el), id=el.id||el.className||el.tagName;
  if (b.left<40||b.right>W-40||b.top<150||b.bottom>1540) bad.push('outside safe area: '+id);
  if (el.scrollWidth>el.clientWidth+3 && el.clientWidth) bad.push('text overflows: '+id); }
 const zone=s=>[...document.querySelectorAll(s)].filter(vis).map(box).filter(b=>b.width);
 const hit=(a,b)=>a.some(p=>b.some(q=>p.left<q.right-2&&q.left<p.right-2&&p.top<q.bottom-2&&q.top<p.bottom-2));
 const caps=zone('.cg span'), stage=zone('.msg,.bar,.stamp,.ticket,.owner,.comment,.follow,.why'), head=zone('h1 b'), host=zone('#petbody > rect, #brows');
 if (hit(caps,stage)) bad.push('caption overlaps the story'); if (hit(caps,host)) bad.push('caption overlaps the host'); if (hit(head,stage)) bad.push('headline overlaps the story');
 if (hit(stage,host)) bad.push('story overlaps the host');
 if ([...document.fonts].filter(f=>f.status==='loaded').length<2) bad.push('fonts not loaded'); return bad; }"""

def export(video):
    """The Instagram upload format: H.264 yuv420p 1080x1920 30 fps, faststart, AAC 48 kHz stereo 128k (silence if there is no sound)."""
    heard = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(video)], capture_output=True, text=True, check=True).stdout.strip()
    out = video.with_name("export.mp4")
    silence = [] if heard else ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), *silence, "-map", "0:v:0", "-map", "0:a:0" if heard else "1:a:0",
                    "-vf", "scale=1080:1920,format=yuv420p", "-r", str(FPS), "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-profile:v", "high", "-level:v", "4.0", "-refs", "4", "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
                    "-shortest", "-movflags", "+faststart", str(out)], check=True)
    out.replace(video)

def probe(proj, data, sync):
    from playwright.sync_api import sync_playwright
    bad, checked = {}, 0
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", args=["--allow-file-access-from-files"])
        page = browser.new_page(viewport={"width": 1080, "height": 1920})
        page.on("pageerror", lambda x: bad.setdefault(str(x), f"page error: {x}"))
        page.goto((proj / "index.html").resolve().as_uri()); page.evaluate("() => document.fonts.ready.then(() => 1)")
        seek = lambda f: page.evaluate("t => { window.__timelines.main.totalTime(t, false) }", f / FPS)
        for f in range(0, round(data["total"] * FPS), 5):
            seek(f)
            settled = all(f / FPS - s > .5 for s in data["starts"] if s <= f / FPS) and not any(-.02 < f / FPS - c["at"] < .45 for c in data["cues"])
            for x in page.evaluate(PROBE):
                if settled or "caption" in x or "error" in x: bad.setdefault(x, f"{x} @{f / FPS:.1f}s")
        words = data["words"]
        for k, w in enumerate(words):
            nxt = words[k + 1]["t"] if k + 1 < len(words) else data["total"]
            f = math.ceil(w["t"] * FPS - 1e-6)
            if f / FPS >= nxt: continue
            seek(f); checked += 1
            now = page.evaluate("() => [...document.querySelectorAll('.cg span.cur')].map(x=>x.textContent).join('|')")
            if now != w["w"]: bad.setdefault(f"w{k}", f"caption out of step at {w['t']}s: shows {now!r}, voice says {w['w']!r}")
        browser.close()
    if sync: sync["checked"] = checked
    return list(bad.values())
