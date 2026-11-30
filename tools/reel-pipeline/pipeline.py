"""Four-stage Lebanese reel pipeline. Nothing here can post to a social network.
  pipeline.py check <id>            1. script rules + fact check
  pipeline.py build <id> [--voice] [--next]  1-3: voice (--voice spends Hamsa credits; --next records the waiting next_say take),
                                    render in the published Instagram style, frame check, cover, caption -> preview
  pipeline.py approve <id> <id>     4. owner approval (id typed twice; refuses silent drafts)
  pipeline.py reject <id>           4. owner rejection (never scheduled)
  pipeline.py schedule              4. gives approved reels the next post slot (hand-off file only)
  pipeline.py status | site | notify "text"
"""
import array, html, json, math, os, re, shutil, subprocess, sys, urllib.error, urllib.request, wave
from datetime import timedelta
from pathlib import Path
import ledger

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
OUT = HERE / "out"
CFG = json.loads((HERE / "config.json").read_text())
FPS = 30
MSA = "سوف الذي التي الذين لماذا الآن نحن يمكنك ليس لكي أيضا هل ماذا".split()
HYPE = ["100%", "مضمون", "guarantee", "أفضل شركة", "مجاناً", "ببلاش"]

def load(rid):
    if not re.fullmatch(r"[a-z0-9-]+", rid): sys.exit("bad id")
    return json.loads((HERE / "reels" / f"{rid}.json").read_text())

def state(rid, **change):
    p = OUT / rid / "state.json"
    s = json.loads(p.read_text()) if p.exists() else {}
    if change:
        s.update(change); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(s, ensure_ascii=False, indent=1))
    return s

def fact_check(r):
    """Every line is a hook/cta with no claim, or cites a quote that really is in the repo."""
    rows, bad = [], []
    words = " ".join(l["text"] for l in r["lines"] + [{"text": r["caption"]}])
    bad += [f"formal Arabic word: {w}" for w in MSA if re.search(rf"(?<!\w){w}(?!\w)", words)]
    bad += [f"unprovable claim: {w}" for w in HYPE if w.lower() in words.lower()]
    for n, line in enumerate(r["lines"], 1):
        if "evidence" in line:
            file, quote = line["evidence"]
            text = " ".join(re.sub(r"<[^>]+>", " ", (ROOT / file).read_text()).split())
            ok = quote in text
            rows.append({"line": n, "verdict": "supported" if ok else "NOT FOUND", "source": file, "quote": quote})
            if not ok: bad.append(f"line {n}: evidence not found in {file}")
        elif line.get("kind") in ("hook", "cta"):
            rows.append({"line": n, "verdict": f"{line['kind']}, no factual claim"})
        else:
            bad.append(f"line {n} has no evidence")
    return rows, bad

def spoken(r):
    return " ".join(l.get("say", l["text"]) for l in r["lines"])

def api_key():
    f = Path.home() / "agent-tools/.hamsa-key"
    return os.environ.get("HAMSA_API_KEY") or (f.read_text().strip() if f.exists() else "")

def voice(r, d):
    """One Carla request per reel, reused if the script did not change. Returns (wav, seconds) or None."""
    wav, said = d / "voice.wav", d / "voice.txt"
    text = spoken(r)
    if not (wav.exists() and said.read_text() == text):
        key = api_key()
        if not key: sys.exit("no HAMSA_API_KEY (env or ~/agent-tools/.hamsa-key): nothing was generated or spent")
        try:
            entry = ledger.reserve(r["id"], ledger.estimate(text))
        except ledger.Blocked as e:
            notify(f"VAgent reels paused: {r['id']} was not voiced. Credit guard: {e}")
            sys.exit(f"BLOCKED: {e}")
        v = CFG["voice"]
        req = urllib.request.Request(v["url"], json.dumps({"voiceId": v["voiceId"], "text": text}).encode(),
                                     {"Authorization": f"Token {key}", "Content-Type": "application/json", "User-Agent": "reel-pipeline"})
        try:  # never retried automatically: a retry could be charged twice
            job = json.load(urllib.request.urlopen(req, timeout=180))["data"]
        except urllib.error.HTTPError as err:
            why = err.read()[:300].decode(errors="replace").replace(key, "***")
            if err.code in (400, 401, 402, 403, 404, 422, 429): ledger.release(entry)  # refused: nothing made
            sys.exit(f"Hamsa answered {err.code}: {why}")
        (d / "job.json").write_text(json.dumps({k: job.get(k) for k in ("id", "status", "totalCost", "ttsVoiceId", "createdAt")}))
        link = (job.get("jobResponse") or {}).get("ttsMediaFile") or job.get("mediaUrl")
        if not link: sys.exit(f"no audio link (job {job.get('id')}, {job.get('status')}); the reserved credits stay counted")
        raw = d / "voice.src"
        raw.write_bytes(urllib.request.urlopen(urllib.request.Request(link, headers={"User-Agent": "reel-pipeline"}), timeout=120).read())  # no key sent to the file host
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-c:a", "pcm_s16le", str(wav)], check=True)
        said.write_text(text)
        with wave.open(str(wav)) as w: ledger.settle(entry, w.getnframes() / w.getframerate(), job.get("totalCost"), job.get("id"))
    with wave.open(str(wav)) as w: return wav, w.getnframes() / w.getframerate()

def pauses(wav):
    """Where speech starts again after each pause in the voice file."""
    log = subprocess.run(["ffmpeg", "-nostats", "-i", str(wav), "-af", "silencedetect=n=-38dB:d=0.18", "-f", "null", "-"], capture_output=True, text=True).stderr
    return [float(t) for t in re.findall(r"silence_end: ([\d.]+)", log)]

def mouth(wav):
    """Loudness per video frame (0..1): the pet's mouth follows the real voice."""
    with wave.open(str(wav)) as w:
        pcm, rate = array.array("h", w.readframes(w.getnframes())), w.getframerate() * w.getnchannels()
    step = rate // FPS
    rms = [math.sqrt(sum(x * x for x in pcm[i:i + step]) / step) for i in range(0, len(pcm), step)]
    top = sorted(rms)[int(len(rms) * .95)] or 1
    return [0 if v < top * .06 else round(min(1, v / top), 3) for v in rms]

def timings(r, seconds, snaps=()):
    """Caption times: each line gets its share of the audio by length, moved to the nearest real pause (within 0.9 s)."""
    sizes = [len(l.get("say", l["text"])) for l in r["lines"]]
    total = seconds or len(spoken(r).split()) / 2.1
    at, out = 0.0, []
    for s in sizes:
        out.append([round(at, 2), round(at + total * s / sum(sizes), 2)]); at = out[-1][1]
    for i in range(1, len(out)):
        near = min(snaps, key=lambda t: abs(t - out[i][0]), default=None)
        if near is not None and abs(near - out[i][0]) <= .9 and near > out[i - 1][0]:
            out[i - 1][1] = out[i][0] = round(near, 2)
    return out, round(total + 1.2, 2)

PROBE = """() => { const bad=[];
 for (const id of ['title','cap','kw']) { const e=document.getElementById(id); if(!e) continue; const c=getComputedStyle(e), b=e.getBoundingClientRect();
  if (c.display==='none'||c.visibility==='hidden'||+c.opacity<.99||!e.textContent.trim()||!b.width) continue;
  const r=document.createRange(); r.selectNodeContents(e);  // title words slide inside clipping boxes: measure the boxes
  for (const q of id==='title' ? [...e.querySelectorAll('b')].map(x=>x.getBoundingClientRect()) : r.getClientRects()) if (q.left<0||q.right>1081||q.top<0||q.bottom>1921) { bad.push('text off screen: '+id); break; }
  if (id!=='title' && e.scrollWidth>e.clientWidth+4) bad.push('text overflows: '+id); }
 return bad;}"""

def render(r, d, made):
    """The published Instagram style: tools/marketing-render's own scene, world, presenter, sound and timeline check
    (imported read-only), fed with our voice take instead of its voice."""
    sys.path.insert(0, str(ROOT / "tools/marketing-render"))
    import numpy as np, render as mk
    from playwright.sync_api import sync_playwright
    rate, video = 24000, d / "reel.mp4"
    look = json.loads((mk.ROOT / "worlds" / f"{r['world']}.json").read_text())
    if made:
        pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(made[0]), "-f", "f32le", "-ac", "1", "-ar", str(rate), "-"], capture_output=True, check=True).stdout
        take = np.frombuffer(pcm, np.float32)
    snaps = pauses(made[0]) if made else []
    times, total = timings(r, made[1] if made else None, snaps)
    parts, scenes, t = [], [], 0.0
    for n, (line, (a, b)) in enumerate(zip(r["lines"], times)):
        end = len(take) if made and n == len(times) - 1 else int(b * rate)
        audio = mk.tighten(take[int(a * rate):end], rate, "ar-LB") if made else np.zeros(int((b - a) * rate), np.float32)
        clip = np.concatenate([audio, np.zeros(int(rate * (1.4 if n == len(times) - 1 else look["tail"])), np.float32)])
        words, groups = mk.captions(line["text"], t, audio if made else clip + .03, rate)
        scenes.append({**line["scene"], "mood": "think" if n == 0 else "talk", "say": line["text"], "start": t, "voice": len(audio) / rate, "dur": len(clip) / rate, "words": words, "groups": groups})
        t += len(clip) / rate; parts.append(clip)
    voice = np.concatenate(parts)
    hop = rate / FPS
    level = [float(np.sqrt(np.mean(voice[int(i * hop):int((i + 1) * hop)] ** 2))) for i in range(int(len(voice) / hop))]
    peak = float(np.percentile(level, 95)) or 1
    level = [min(1.0, v / peak) for v in level]
    level = [.2 * level[max(0, i - 1)] + .6 * v + .2 * level[min(len(level) - 1, i + 1)] for i, v in enumerate(level)]
    data = {"lang": "ar-LB", "fps": FPS, "total": t, "scenes": scenes, "level": level, "world": r["world"], "keyword": r["keyword"],
            "logos": {f: mk.uri(mk.ASSETS / "brand" / f) for f in ("lockup.svg", "lockup-dark.svg")}}
    post = {"id": r["id"], "keyword": r["keyword"], "direction": {"concept": r["title"]}}
    issues, errors = {}, []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1080, "height": 1920})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("http://scene.local/**", mk.serve)
        page.goto("http://scene.local/scene.html")
        page.wait_for_function("() => window.FX")
        page.evaluate("d => setup(d)", data)
        cues = page.evaluate("() => cues()")
        wav = d / "mix.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
            w.writeframes((np.clip(mk.mix(voice, rate, cues, look["sound"], .5), -1, 1) * 32767).astype("<i2").tobytes())
        plan = d / "timeline.json"
        plan.write_text(json.dumps(mk.timeline(scenes, t, page, cues, post, r["world"])))
        checked = mk.director("check_timeline.py", plan)
        if checked.returncode: errors.append("timeline check: " + (checked.stdout + checked.stderr).strip()[-300:])
        sound = ["-i", str(wav), "-af", mk.master(wav), "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"] if made else []
        enc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(FPS), "-i", "-", *sound,
                                "-vf", "scale=in_range=pc:out_range=tv,format=yuv420p", "-c:v", "libx264", "-tune", "animation", "-crf", "18",
                                "-movflags", "+faststart", "-shortest", str(video)] if made else
                               ["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(FPS), "-i", "-",
                                "-vf", "scale=in_range=pc:out_range=tv,format=yuv420p", "-c:v", "libx264", "-crf", "18", "-movflags", "+faststart", str(video)], stdin=subprocess.PIPE)
        frames = len(level)
        for i in range(frames):
            page.evaluate("i => seek(i)", i)
            if i % 10 == 0:
                for x in page.evaluate(PROBE): issues.setdefault(x, f"{x} @{i / FPS:.1f}s")
            enc.stdin.write(page.screenshot(type="jpeg", quality=95))
        enc.stdin.close()
        if enc.wait(): sys.exit("ffmpeg failed")
        page.evaluate("i => seek(i)", int((scenes[0]["start"] + scenes[0]["voice"] * .85) * FPS))  # cover: the hook
        page.screenshot(path=str(d / "cover.png"))
        browser.close()
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries", "stream=width,height,nb_read_frames", "-of", "json", str(video)], capture_output=True, text=True, check=True).stdout)["streams"][0]
    if (info["width"], info["height"]) != (1080, 1920) or abs(int(info["nb_read_frames"]) - frames) > 1: errors.append(f"broken video: {info}")
    if "black_start" in subprocess.run(["ffmpeg", "-i", str(video), "-vf", "blackdetect=d=0.2:pix_th=0.03", "-an", "-f", "null", "-"], capture_output=True, text=True).stderr: errors.append("black frames")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-vf", f"fps=8/{frames / FPS},scale=360:-1,tile=8x1", "-frames:v", "1", str(d / "sheet.jpg")], check=True)
    sync = [round(min((abs(x - a[0]) for x in snaps), default=9), 2) for a in times[1:]] if made else []
    return sorted([*issues.values(), *errors]), frames, sync

def build(rid, with_voice, next_take=False):
    r, d = load(rid), OUT / rid
    if next_take:
        for l in r["lines"]:
            if "next_say" in l: l.update(say=l["next_say"], text=l["next_text"])
    if state(rid).get("status") in ("approved", "scheduled"): sys.exit("already approved: not rebuilt")
    d.mkdir(parents=True, exist_ok=True)
    facts, bad = fact_check(r)
    if bad: sys.exit("script rejected:\n" + "\n".join(bad))
    made = voice(r, d) if with_voice else None
    issues, frames, sync = render(r, d, made)
    if next_take and made:  # recorded: the waiting lines are now the current ones
        for l in r["lines"]: l.pop("next_say", None); l.pop("next_text", None)
        (HERE / "reels" / f"{rid}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1))
    (d / "caption.txt").write_text(r["caption"])
    state(rid, id=rid, title=r["title"], status="failed_checks" if issues else "preview", voiced=bool(made), style="Instagram (" + r["world"] + ")", pending=[l["next_say"] for l in r["lines"] if "next_say" in l], seconds=round(frames / FPS, 1),
          facts=facts, issues=issues, sync=sync, estimated_credits=ledger.estimate(spoken(r)), built=ledger.now().isoformat(timespec="seconds"), approved=None, slot=None)
    print(rid, r["world"], f"{frames / FPS:.1f}s", "voiced" if made else "SILENT DRAFT", "issues:", issues or "none")

def approve(rid, again):
    s = state(rid)
    if rid != again: sys.exit("type the id twice to confirm")
    if s.get("status") != "preview": sys.exit(f"not in preview (status: {s.get('status')})")
    if not s.get("voiced"): sys.exit("silent draft: build with --voice first")
    state(rid, status="approved", approved=ledger.now().isoformat(timespec="seconds")); print(rid, "approved")

def reject(rid):
    if state(rid).get("status") not in ("preview", "approved", "scheduled"): sys.exit("nothing to reject")
    state(rid, status="rejected", approved=None, slot=None); print(rid, "rejected")

def schedule():
    taken = {s.get("slot") for s in map(lambda p: json.loads(p.read_text()), OUT.glob("*/state.json"))}
    for p in sorted(OUT.glob("*/state.json")):
        s = json.loads(p.read_text())
        if s["status"] != "approved": continue
        day = ledger.now()
        while True:
            day += timedelta(days=1); slot = f"{day.date()} {CFG['post_time']}"
            if day.strftime("%a") in CFG["post_days"] and slot not in taken: break
        taken.add(slot); state(s["id"], status="scheduled", slot=slot); print(s["id"], "->", slot, "(hand-off only, not posted)")

def notify(text):
    """Telegram alert to the owner: commits only the note file; the GitHub workflow sends it."""
    note = ROOT / "va-voice-test/round3/note.txt"
    note.write_text(text.strip() + "\n")
    git = ["git", "-C", str(ROOT)]
    subprocess.run([*git, "add", str(note)], check=True)
    subprocess.run([*git, "commit", "-qm", "chore(reels): telegram note [round3 note]", "--", str(note)], check=True)
    subprocess.run([*git, "push", "-q"], check=True)

# choices are keyed by build, so a re-rendered reel starts undecided
REVIEW_JS = """
const rows=[...document.querySelectorAll('.choose')], out=document.getElementById('out'), copy=document.getElementById('copy'), key=r=>'reel:'+r.dataset.id+':'+r.dataset.built;
function show(){const lines=[];rows.forEach(r=>{const v=localStorage.getItem(key(r));r.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.v===v));if(v)lines.push(v+' '+r.dataset.id)});
 out.textContent=lines.join('\\n')||'No choice yet.';copy.disabled=!lines.length;copy.textContent='Copy decision'}
rows.forEach(r=>r.addEventListener('click',e=>{const v=e.target.dataset.v;if(!v||e.target.disabled)return;localStorage.getItem(key(r))===v?localStorage.removeItem(key(r)):localStorage.setItem(key(r),v);show()}));
copy.onclick=()=>navigator.clipboard.writeText(out.textContent).then(()=>copy.textContent='Copied');show();
"""

def site():
    """Static review page in out/site (for a Vercel PREVIEW deployment)."""
    s_dir = OUT / "site"; shutil.rmtree(s_dir, ignore_errors=True); s_dir.mkdir(parents=True)
    e, cards = html.escape, []
    month = ledger.status(json.loads(ledger.PATH.read_text()) if ledger.PATH.exists() else {}, ledger.now())
    for p in sorted(OUT.glob("*/state.json")):
        s = json.loads(p.read_text()); rid, r = s["id"], load(s["id"])
        (s_dir / "media").mkdir(exist_ok=True)
        for name in ("reel.mp4", "cover.png"): shutil.copy(p.parent / name, s_dir / "media" / f"{rid}-{name}")
        facts = "".join(f"<li>Line {f['line']}: {e(f['verdict'])}{' · “' + e(f['quote']) + '” (' + e(f['source']) + ')' if 'quote' in f else ''}</li>" for f in s["facts"])
        waiting = f"<p class=warn>Pronunciation fix not recorded yet (weekly voice limit, free again Monday 7 December). This audio still says the old wording for:</p><ul dir=rtl lang=ar>{''.join(f'<li>{e(x)}</li>' for x in s['pending'])}</ul>" if s.get("pending") else ""
        sound = "Voice: Carla (Hamsa, Lebanese)" if s["voiced"] else "NO VOICEOVER YET (silent draft, estimated timing). Cannot be approved."
        cards.append(f"""<article><h2>{e(s['title'])}</h2><p class=tag>{e(s['status'])} · not published · {s['seconds']}s · {e(s['style'])} style</p><p class=warn>{e(sound)}</p>
{waiting}<video controls playsinline preload=metadata poster="/media/{rid}-cover.png" src="/media/{rid}-reel.mp4"></video><h3>Script</h3><div dir=rtl lang=ar>{''.join(f'<p>{e(l["text"])}</p>' for l in r['lines'])}</div>
<h3>Caption</h3><pre dir=rtl lang=ar>{e(r['caption'])}</pre><h3>Cover</h3><img src="/media/{rid}-cover.png" alt="Cover frame"><h3>Fact check</h3><ul>{facts}</ul><p>Frame check: {e('; '.join(s['issues']) or 'passed')}</p><p>Caption changes, seconds from a voice pause: {e(', '.join(map(str, s.get('sync') or [])) or 'not measured (silent)')}</p><div class=choose data-id="{rid}" data-built="{s['built']}"><button data-v=approve{'' if s['voiced'] and s['status'] == 'preview' else ' disabled'}>Approve</button><button data-v=reject>Reject</button></div></article>""")
    (s_dir / "marketing.html").write_text(f"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><meta name=robots content="noindex,nofollow"><title>Reel review (preview)</title>
<style>body{{margin:0;padding:24px;background:#141413;color:#FAF9F5;font:16px/1.6 system-ui}}main{{display:grid;gap:24px;grid-template-columns:repeat(auto-fit,minmax(300px,420px));justify-content:center}}article{{background:#1f1e1c;padding:18px;border-radius:16px;min-width:0}}video,img{{width:100%;border-radius:10px}}pre{{white-space:pre-wrap}}article pre{{font:inherit}}.warn{{color:#ffb597}}h1{{text-align:center}}.choose{{display:flex;gap:12px}}button{{flex:1;min-height:48px;border:2px solid #FAF9F566;border-radius:10px;background:none;color:inherit;font:600 16px system-ui;cursor:pointer}}button[aria-pressed=true]{{background:#9A4527;border-color:#9A4527}}button:disabled{{opacity:.4;cursor:default}}section{{max-width:864px;margin:24px auto}}section button{{width:100%}}#out{{background:#1f1e1c;padding:14px;border-radius:10px}}</style>
<h1>VAgent reels: review</h1><p style=text-align:center>Credits {month['month']}: {month['spent']} used, {month['remaining']} left of the {ledger.CFG['monthly_cap']} cap. Nothing on this page is published.</p><main>{''.join(cards)}</main>
<section><h2>Your decision</h2><p>These buttons only mark your choice in this browser. Nothing changes and nothing is published until you paste the text below into Claude Code.</p><pre id=out>No choice yet.</pre><button id=copy disabled>Copy decision</button></section><script>{REVIEW_JS}</script>""")
    (s_dir / "vercel.json").write_text('{"framework": null, "buildCommand": null, "installCommand": null, "outputDirectory": ".", "cleanUrls": true, "redirects": [{"source": "/", "destination": "/marketing", "permanent": false}]}')
    print(s_dir)

if __name__ == "__main__":
    cmd, *a = sys.argv[1:] or ["status"]
    if cmd == "check":
        rows, bad = fact_check(load(a[0])); print(json.dumps(rows, ensure_ascii=False, indent=1)); sys.exit("\n".join(bad) if bad else 0)
    elif cmd == "build": build(a[0], "--voice" in a, "--next" in a)
    elif cmd == "approve": approve(*a)
    elif cmd == "reject": reject(*a)
    elif cmd == "schedule": schedule()
    elif cmd == "site": site()
    elif cmd == "notify": notify(a[0])
    elif cmd == "status":
        print(ledger.status(json.loads(ledger.PATH.read_text()) if ledger.PATH.exists() else {}, ledger.now()))
        for p in sorted(OUT.glob("*/state.json")):
            s = json.loads(p.read_text()); print(s["id"], s["status"], "voiced" if s["voiced"] else "silent", s.get("slot") or "")
    else: sys.exit(__doc__)
