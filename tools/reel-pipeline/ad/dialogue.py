"""Two-character dialogue ad (ad.style = "dialogue"): Claude Pet is Carla, a busy shop owner asks, Carla explains.
Quick cuts between close-ups, the phone screen cut in while Carla explains, captions in step with the voice.
Voices: Carla = the Hamsa take of her lines only (paid, made by pipeline.voice); the owner = edge-tts ar-LB-RamiNeural
(free, cached in out/<id>/owner/). Lines carry who: carla|owner; ad.beats has one shot per line:
wide | carla | owner | ui (step ask|reply|book) | end. Local only; posts nothing."""
import asyncio, hashlib, json, math, shutil, subprocess, wave
from pathlib import Path
import numpy as np
import align
from ad import ad as base

HERE = Path(__file__).parent
RATE, FPS = base.RATE, base.FPS
OWNER = {"voice": "ar-LB-RamiNeural", "rate": "+4%", "pitch": "-3Hz"}
e = base.e
who = lambda line: line.get("who", "carla")

def pcm(path):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(RATE), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).copy()

def fade(x, ms=12):
    n = min(len(x) // 2, int(RATE * ms / 1000))
    if n: x[:n] *= np.linspace(0, 1, n); x[-n:] *= np.linspace(1, 0, n)
    return x

def trim(x):
    loud = np.flatnonzero(np.abs(x) > .01)
    if not len(loud): raise SystemExit("owner voice came back silent")
    return fade(x[max(0, loud[0] - int(.03 * RATE)):loud[-1] + int(.07 * RATE)].copy())

def owner_clip(text, d):
    """The owner's line from edge-tts (free), cached by text and voice settings."""
    import edge_tts
    tag = hashlib.sha1(json.dumps([text, OWNER], ensure_ascii=False).encode()).hexdigest()[:12]
    f = d / "owner" / f"{tag}.mp3"; f.parent.mkdir(exist_ok=True)
    async def go():
        with open(f, "wb") as out:
            async for c in edge_tts.Communicate(text, OWNER["voice"], rate=OWNER["rate"], pitch=OWNER["pitch"]).stream():
                if c["type"] == "audio": out.write(c["data"])
    for _ in range(8):  # the free service sometimes returns nothing: try again (costs nothing)
        if f.exists() and f.stat().st_size > 2000: break
        try: asyncio.run(go())
        except Exception: f.unlink(missing_ok=True)
    if not (f.exists() and f.stat().st_size > 2000): raise SystemExit("edge-tts gave no audio for the owner line: " + text)
    return trim(pcm(f))

def level_of(x):
    v = x[np.abs(x) > .02]
    return float(np.sqrt(np.mean(v ** 2))) if len(v) else 1.0

def audio(r, d, made):
    """One dialogue track: Carla's take cut at her line ends, the owner's lines between, short gaps like a real exchange."""
    lines = r["lines"]
    mine = [n for n, l in enumerate(lines) if who(l) == "carla"]
    toks = {n: base.align_tokens(lines[n].get("say", lines[n]["text"])) for n in mine}
    got = align.words(made[0], [t for n in mine for t in toks[n]])["words"]
    take, k, span = pcm(made[0]), 0, []
    for n in mine:
        ws = got[k:k + len(toks[n])]; k += len(toks[n])
        span.append([ws[0]["t"], ws[lines[n].get("keep_words", len(ws)) - 1]["end"]])  # keep_words: the recorded line is cut after that word
    clips = {}
    for j, n in enumerate(mine):
        a, b = span[j][0] - .1, span[j][1] + .18
        if j: a = max(a, (span[j - 1][1] + span[j][0]) / 2)
        if j + 1 < len(mine): b = min(b, (span[j][1] + span[j + 1][0]) / 2)
        clips[n] = fade(take[int(max(0, a) * RATE):int(b * RATE)].copy())
    target = np.median([level_of(clips[n]) for n in mine])
    for n, l in enumerate(lines):
        if who(l) == "owner":
            c = owner_clip(l.get("say", l["text"]), d)
            clips[n] = np.clip(c * (target / level_of(c)) * .95, -1, 1)
    parts, at = [], .2
    for n in range(len(lines)):
        if n: at += .32 if who(lines[n]) == who(lines[n - 1]) else .2
        parts.append((at, clips[n])); at += len(clips[n]) / RATE
    out = np.zeros(int((at + .1) * RATE), np.float32)
    for s, c in parts: out[int(s * RATE):int(s * RATE) + len(c)] += c
    f = d / "dlg" / "dialogue.wav"; f.parent.mkdir(exist_ok=True)
    with wave.open(str(f), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes((np.clip(out, -1, 1) * 32767).astype("<i2").tobytes())
    return f, len(out) / RATE

# ── the owner: a pixel shopkeeper in the same 1-unit grid style as Claude Pet ──
def owner():
    grid = ["...hhhhhhhh...", "..hhhhhhhhhh..", "..hssssssssh..", "..ssssssssss..", "..ssssssssss..", "..ssssssssss..", "...ssssssss...",
            ".....ssss.....", "..gggwwwwggg..", ".ggggwwwwgggg.", ".gggwwwwwwggg.", ".sggwwwwwwggs.", "..gwwwwwwwwg..", "..pppppppppp.."]
    col = {"h": "#3B2A22", "s": "#E8B48F", "g": "#2F6F5E", "w": "#F3F1EA", "p": "#33302C"}
    rects = "".join(f'<rect x="{x}" y="{y}" width="1.03" height="1.03" fill="{col[c]}"/>' for y, row in enumerate(grid) for x, c in enumerate(row) if c in col)
    eye = lambda i, x: (f'<g id="oeye{i}"><rect x="{x}" y="3.1" width="1" height="1.2" fill="#141413"/><rect x="{x + .55}" y="3.25" width=".3" height=".3" fill="#fff"/></g>'
                        f'<path id="ojoy{i}" d="M{x - .15} 4.1 L{x + .5} 3.3 L{x + 1.15} 4.1" fill="none" stroke="#141413" stroke-width=".34" opacity="0"/>')
    return f'''<svg id="owner" viewBox="0 -1 14 15" width="364" height="390"><g id="obody">{rects}
<rect x="2.6" y="4.75" width="1.1" height=".45" fill="#D98C6C" opacity=".8"/><rect x="10.3" y="4.75" width="1.1" height=".45" fill="#D98C6C" opacity=".8"/>
<g id="obrows" stroke="#3B2A22" stroke-width=".42" stroke-linecap="round"><path id="obrow0" d="M3.6 2.55 L5.2 2.55"/><path id="obrow1" d="M8.8 2.55 L10.4 2.55"/></g>
{eye(0, 4)}{eye(1, 9)}
<rect id="omouth" x="6.2" y="5.55" width="1.6" height=".34" rx=".12" fill="#141413"/>
<path id="osweat" d="M12.6 1.2 Q13.25 2.15 12.6 2.45 Q11.95 2.15 12.6 1.2Z" fill="#6AA6C8" opacity="0"/></g></svg>'''

CHECK = base.CHECK

def beat_html(i, b):
    """Markup for one shot (only ui and end shots add elements; the rest is camera). Returns (html target, html, cues)."""
    cues = []
    def cue(sel, at, kind, sound=None): cues.append((sel, at, kind, sound))
    k, p = b["kind"], f"b{i}"
    if k == "wide":
        for n in range(1 if i == 0 else 0, 3): cue(f"#{p}n{n}", .15 + n * .42, "pop", "buzz")  # the first is on the cover frame
        return "world", "".join(f'<div class="notif" id="{p}n{n}" style="left:{440 + n * 24}px;top:{760 - n * 90}px"><i></i><span>رسالة جديدة</span></div>' for n in range(3)), cues
    if k == "ui":
        s = b["step"]
        if s == "ask":
            cue(f"#{p}m", .1, "left", "pop"); cue("#badge", .45, "pop", "buzz")
            return "chat", f'<div class="msg in" id="{p}m">{e(b["msg"])}</div>', cues
        if s == "reply":
            cue(f"#{p}dots", .2, "dots"); cue(f"#{p}a", .85, "right", "send"); cue(f"#{p}ok", 1.35, "pop", "chime")
            return "chat", (f'<div class="slot"><div class="msg out typing" id="{p}dots"><u></u><u></u><u></u></div><div class="msg out" id="{p}a">{e(b["answer"])}</div></div>'
                            f'<div class="stamp" id="{p}ok">{CHECK}<span>{e(b["stamp"])}</span></div>'), cues
        if s == "book":
            tag, what = b["card"]
            cue(f"#{p}m", .1, "left", "pop"); cue(f"#{p}c", .75, "up", "pop"); cue(f"#{p}k", 1.15, "pop", "tick")
            return "chat", (f'<div class="msg in" id="{p}m">{e(b["msg"])}</div>'
                            f'<div class="ticket" id="{p}c"><small>{e(tag)}</small><strong dir="auto">{e(what)}</strong><span id="{p}k">{CHECK}</span></div>'), cues
        raise SystemExit(f"unknown ui step {s}")
    if k == "end":
        cue(f"#{p}box", .05, "up", "pop"); cue(f"#{p}send", .95, "pop", "send"); cue(f"#{p}follow", 1.15, "pop", "chime"); cue(f"#{p}why", 1.4, "up")
        return "endcard", f'''<div class="comment" id="{p}box"><small>{e(b["box"])}</small><strong dir="ltr">{"".join(f'<em>{c}</em>' for c in "DEMO")}</strong><span id="{p}send">↑</span></div>
<div class="follow" id="{p}follow">{e(b["follow"])}</div><div class="why" id="{p}why">{e(b["why"])}</div>''', cues
    if k in ("carla", "owner"): return None, "", cues
    raise SystemExit(f"unknown shot {k}")

PROBE = base.PROBE.replace("'.cg span,h1 b,.msg,.bar,.stamp,.ticket,.note,.comment,.follow,.why,#brand'", "'.cg span,.msg,.bar,.stamp,.ticket,.comment,.follow,.why,#brand'") \
    .replace("stage=zone('.msg,.bar,.stamp,.ticket,.owner,.comment,.follow,.why'), head=zone('h1 b'), host=zone('#petbody > rect, #brows')",
             "stage=zone('.msg,.bar,.stamp,.ticket,.comment,.follow,.why,.notif'), head=zone('#brand'), host=[]")

def render(r, d, made):
    lines, beats = r["lines"], r["ad"]["beats"]
    if len(beats) != len(lines): raise SystemExit("ad.beats needs one shot per script line")
    if made: made = audio(r, d, made)
    text_lines, starts, total, sync = base.timeline(r, made)
    proj = d / "hf"; shutil.rmtree(proj, ignore_errors=True); assets = proj / "assets"; (assets / "fonts").mkdir(parents=True)
    for f in ("Alexandria.ttf", "IBMPlexSansArabic-Bold.ttf", "IBMPlexSansArabic-SemiBold.ttf"): shutil.copy(base.ROOT / "tools/marketing-render/fonts" / f, assets / "fonts" / f)
    shutil.copy(base.ROOT / "www/vendor/gsap.min.js", assets / "gsap.min.js")
    shutil.copy(base.ROOT / "assets/brand/lockup.svg", assets / "lockup.svg")
    voice = pcm(made[0]) if made else None
    frames = round(total * FPS)
    allw = [w for ws in text_lines for w in ws]
    if made:
        hop = RATE // FPS
        rms = [float(np.sqrt(np.mean(c ** 2))) if len(c) else 0.0 for c in (voice[i * hop:(i + 1) * hop] for i in range(frames))]
        peak = float(np.percentile([v for v in rms if v > .005] or [1], 92))
        level = [round(min(1.0, v / peak), 3) if v > .008 else 0 for v in rms]
    else:
        level = [round(next((.35 + .55 * abs(math.sin(i / FPS * 17)) for w in allw if w["t"] <= i / FPS < w["end"]), 0), 3) for i in range(frames)]
    slots, cues, caps = {"world": [], "chat": [], "endcard": []}, [], []
    for i, b in enumerate(beats):
        where, mark, cs = beat_html(i, b)
        if where: slots[where].append(mark)
        end = starts[i + 1] if i + 1 < len(starts) else total
        last = max([at for _, at, _, _ in cs] or [0])
        squeeze = min(1.0, max(.3, (end - starts[i] - .55) / last)) if last else 1.0
        cues += [{"sel": s, "at": round(starts[i] + at * squeeze, 3), "kind": k, "sound": snd} for s, at, k, snd in cs]
        caps += base.groups(text_lines[i])
    spans, flat = [], []
    for n, g in enumerate(caps):
        spans.append(f'<p class="cg" id="cg{n}" dir="rtl">' + " ".join(f'<span id="w{len(flat) + k}" dir="auto">{e(w["w"])}</span>' for k, w in enumerate(g)) + "</p>")
        flat += [{**w, "g": n} for w in g]
    cuts = [s for i, s in enumerate(starts) if i and beats[i]["kind"] in ("ui", "end") and beats[i - 1]["kind"] != beats[i]["kind"]]
    mix = base.sounds([(c["at"], c["sound"]) for c in cues if c["sound"]] + [(s, "whoosh") for s in cuts], total, voice)
    raw_wav = d / "mix.raw.wav"
    with wave.open(str(raw_wav), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes((mix * 32767).astype("<i2").tobytes())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw_wav), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11" if made else "volume=10dB", "-ar", str(RATE), "-ac", "2", str(assets / "mix.wav")], check=True)
    ask = next((b for b in beats if b.get("step") == "ask"), {})
    data = {"fps": FPS, "total": total, "starts": starts, "shots": [b["kind"] for b in beats], "moods": [b.get("mood", "") for b in beats],
            "who": [who(l) for l in lines], "words": flat, "level": level, "cues": cues}
    page = (HERE / "dialogue.html").read_text()
    for key, val in {"__TOTAL__": str(total), "__WORLD__": "".join(slots["world"]), "__CHAT__": "".join(slots["chat"]), "__END__": "".join(slots["endcard"]),
                     "__WHO__": e(ask.get("who", "زبون")), "__CAPS__": "".join(spans), "__PET__": base.pet().replace('width="480" height="326"', 'width="360" height="245"'),
                     "__OWNER__": owner(), "__DATA__": json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")}.items():
        page = page.replace(key, val)
    (proj / "index.html").write_text(page)
    (proj / "hyperframes.json").write_text(json.dumps({"paths": {"assets": "assets"}}))
    issues = []
    res = subprocess.run([str(base.HF), "check", str(proj), "--json", "--samples", "30", "--at-transitions", "--safe-zone", "reels", "--no-cache"], capture_output=True, text=True, env=base.ENV)
    (d / "check.json").write_text(res.stdout)
    try: report = json.loads(res.stdout[res.stdout.index("{"):])
    except ValueError: raise SystemExit("hyperframes check gave no report:\n" + (res.stdout + res.stderr)[-800:])
    if not report.get("ok"): issues.append("hyperframes check failed (see check.json)")
    issues += base.probe(proj, data, sync, PROBE)
    if issues: print("\n".join(issues))
    video = d / "reel.mp4"
    res = subprocess.run([str(base.HF), "render", str(proj), "-o", str(video), "-f", str(FPS), "--crf", "20"], capture_output=True, text=True, env=base.ENV)
    if res.returncode or not video.exists(): raise SystemExit("hyperframes render failed:\n" + (res.stdout + res.stderr)[-1200:])
    streams = json.loads(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries", "stream=codec_type,width,height,nb_read_frames", "-of", "json", str(video)], capture_output=True, text=True, check=True).stdout)["streams"]
    v = next(s for s in streams if s["codec_type"] == "video")
    if (v["width"], v["height"]) != (1080, 1920) or abs(int(v["nb_read_frames"]) - frames) > 1: issues.append(f"broken video: {v}")
    if not any(s["codec_type"] == "audio" for s in streams): issues.append("no audio track")
    if "black_start" in subprocess.run(["ffmpeg", "-i", str(video), "-vf", "blackdetect=d=0.2:pix_th=0.03", "-an", "-f", "null", "-"], capture_output=True, text=True).stderr: issues.append("black frames")
    if video.stat().st_size > 15_000_000: issues.append("video over 15 MB: too big for the review queue")
    cover = min(total - .1, text_lines[0][-1]["t"] + .05)  # the hook shot, before the first cut
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(cover), "-i", str(video), "-frames:v", "1", str(d / "cover.png")], check=True)
    ends = starts[1:] + [total]
    picks = [int(t * FPS) for s, en in zip(starts, ends) for t in (s + (en - s) * .5, en - .12)]
    sel = "+".join(f"eq(n\\,{p})" for p in picks)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-vf", f"select='{sel}',scale=270:-1,tile=5x4", "-frames:v", "1", str(d / "sheet.jpg")], check=True)
    return sorted(set(issues)), frames, sync
