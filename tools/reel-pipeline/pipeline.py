"""Four-stage Lebanese reel pipeline. Nothing here can post to a social network.
  pipeline.py check <id>            1. script rules + fact check
  pipeline.py build <id> [--voice] [--next]  1-3: voice (--voice spends Hamsa credits; --next records the waiting next_say take),
                                    render in the published Instagram style, frame check, cover, caption -> preview
  pipeline.py approve <id> <id>     4. owner approval (id typed twice; refuses silent drafts)
  pipeline.py reject <id>           4. owner rejection (never scheduled)
  pipeline.py schedule              4. gives approved reels the next post slot (hand-off file only)
  pipeline.py queue <id> | run-queue   wait for the credit guard, then voice, build, stage and alert (daily job)
  pipeline.py stage <id>            put a built reel on city.vagent.online/marketing for approval (never approves)
  pipeline.py batch [--now]           run the batch asked for on /marketing (--now: without being asked)
  pipeline.py watchdog                10:00 check: today's reel staged, else one retry + alert
  pipeline.py status | site | notify "text"
"""
import html, json, math, os, re, shutil, subprocess, sys, urllib.error, urllib.request, wave
import fcntl, http.client, struct, time
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
import align, ledger
from ad import ad

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
OUT = HERE / "out"
CFG = json.loads((HERE / "config.json").read_text())
FPS = 30
MSA = "سوف الذي التي الذين لماذا الآن نحن يمكنك ليس لكي أيضا هل ماذا".split()
# words a viewer who knows nothing about tech should never meet ("V Agent" itself is the only exception)
JARGON = r"(?<![\w])(AI|automation|workflow|agent|API|n8n|chatbot|bot|CRM|ذكاء|اصطناعي|الذكاء|الاصطناعي|ذكاء_اصطناعي|أتمتة|اتمتة|أوتوميشن|بوت|خوارزمي\w*)(?![\w])"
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

FOLLOW = re.compile(r"تابع|فولو")
SHARE = re.compile(r"[مب]?ن?ن(شر|شارك)")

def follow_ask(text):
    """True when the text asks to follow AND says why (we post/share everything here)."""
    t = re.sub(r"[\u064B-\u0652]", "", text)
    return bool(FOLLOW.search(t) and SHARE.search(t))

def fact_check(r):
    """Every line is a hook/cta with no claim, or cites a quote that really is in the repo."""
    rows, bad = [], []
    words = " ".join(l["text"] for l in r["lines"] + [{"text": r["caption"]}])
    bad += [f"formal Arabic word: {w}" for w in MSA if re.search(rf"(?<!\w){w}(?!\w)", words)]
    bad += [f"unprovable claim: {w}" for w in HYPE if w.lower() in words.lower()]
    # the live review queue's content rule (no WhatsApp, no free/price words): caught here, before any credit is spent
    rule = re.search(r"export const BANNED = /(.+)/i;", (ROOT / "functions/_marketing.js").read_text())[1]
    bad += sorted({f"not allowed in a post: {m[0]}" for m in re.finditer(rule, json.dumps(r, ensure_ascii=False), re.I)})
    last = r["lines"][-1]
    if not r.get("preview_only") and (last.get("kind") != "cta" or not (follow_ask(last["text"]) and follow_ask(last.get("say", last["text"])))):
        bad.append("the closing cta line must ask to follow because we post and share everything here (see template.json)")
    if not follow_ask(r["caption"]):
        bad.append("the caption needs the follow line (see template.json)")
    if len(spoken(r).split()) > CFG["credits"]["max_words"]:
        bad.append(f"script is {len(spoken(r).split())} spoken words, limit {CFG['credits']['max_words']} (keeps a take near 1 credit)")
    if not r.get("preview_only"):  # plain everyday words everywhere
        cards = [{**l.get("scene", {}), "chat": (l.get("scene", {}).get("chat") or ["", ""])[1]} for l in r["lines"]]  # chat[0] is who types, not shown
        screen = json.dumps([r.get("ad"), cards], ensure_ascii=False) + " " + words + " " + spoken(r)
        plain = re.sub(r"V ?Agent|ڤي إيجنت", " ", screen).replace("_", " ")
        bad += [f"tech jargon: {w}" for w in sorted(set(re.findall(JARGON, plain, re.I)))]
    if "ad" in r:  # the animated ad: the follow ask on the end card too
        end = r["ad"]["beats"][-1]
        if end["kind"] != "end" or not follow_ask(f"{end.get('follow', '')} {end.get('why', '')}"): bad.append("the ad must close on an end card with the follow ask")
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

# the English reel's seven scenes (functions/_scenario.js BEATS); marketing-render labels and animates this exact order
BEATS = "hook phone phone list flow approve cta".split()

def shape(r):
    """Content parity with the English reel: what a new Lebanese script needs before it can be queued."""
    scenes = [l.get("scene", {}) for l in r["lines"]]
    if [s.get("shot") for s in scenes] != BEATS: return [f"needs {len(BEATS)} lines with these shots in order: {', '.join(BEATS)}"]
    bad = ["the Lebanese reel uses the English scene style: remove hyperframes"] if r.get("hyperframes") else []
    if [(s.get("chat") or [None])[0] for s in scenes] != [None, "you", "agent", None, None, None, None]: bad.append('scene 2 needs a "you" chat, scene 3 an "agent" chat, no other chats')
    if any(len(s["chat"][1]) > 60 for s in scenes if s.get("chat")): bad.append("a chat bubble is over 60 characters")
    if not all(s.get("items") for s in [scenes[0], *scenes[3:6]]): bad.append("the hook and the three steps need items")
    if "Claude" not in r["lines"][2]["text"]: bad.append("scene 3 is the turning point: its line names Claude")
    if len(r["lines"][0]["text"].split()) > 9: bad.append("the hook is over 9 words")
    if len(spoken(r).split()) < CFG["credits"]["min_words"]: bad.append(f"script is under {CFG['credits']['min_words']} spoken words (too short next to the English reel)")
    return bad

def spoken(r):
    return " ".join(l.get("say", l["text"]) for l in r["lines"])

def api_key():
    f = Path.home() / "agent-tools/.hamsa-key"
    return os.environ.get("HAMSA_API_KEY") or (f.read_text().strip() if f.exists() else "")

def audio_seconds(f):
    """Duration of a file that decodes cleanly from start to end, else raises."""
    if subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(f), "-f", "null", "-"], capture_output=True, text=True).stderr.strip(): raise ValueError("audio does not decode cleanly")
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)], capture_output=True, text=True, check=True).stdout)

def unstream(f):
    """Hamsa sends a streaming WAV (sizes 0xFFFFFFFF), which the strict decode check calls corrupt: write the real sizes."""
    b = bytearray(f.read_bytes()); at = b.find(b"data", 12, 200)
    if b[:4] != b"RIFF" or at < 0 or b[at + 4:at + 8] != b"\xff\xff\xff\xff": return
    b[4:8] = struct.pack("<I", len(b) - 8); b[at + 4:at + 8] = struct.pack("<I", len(b) - at - 8); f.write_bytes(b)

def refresh(job, d):
    """A fresh audio link for a recording already paid for (free read; needs a full-access key of the account). Returns '' or why not."""
    try:
        got = json.load(urllib.request.urlopen(urllib.request.Request(f"{CFG['voice']['url'].rsplit('/', 1)[0]}/{job['id']}", headers={"Authorization": f"Token {api_key()}", "User-Agent": "reel-pipeline"}), timeout=60))["data"]
        link = (got.get("jobResponse") or {}).get("ttsMediaFile") or got.get("mediaUrl")
    except (OSError, ValueError, KeyError) as x:
        return f"Hamsa would not give a new link ({x}): put a full-access API key of {CFG['account']} in ~/agent-tools/.hamsa-key"
    if not link or link == job["link"]: return "Hamsa has no newer link"
    job["link"] = link; (d / "job.json").write_text(json.dumps(job, ensure_ascii=False)); return ""

def download(job, wav, tries=5):
    """Fetches the recording Hamsa already made (free) until it is whole; wav appears only after it passed the checks."""
    raw, part = wav.with_name("voice.src"), wav.with_name("voice.part.wav")
    # Hamsa charges per second, so its cost gives the real length; without it, nobody speaks over 5 words a second
    least = job["totalCost"] / CFG["credits"]["per_minute"] * 60 * .97 - .3 if job.get("totalCost") else len(job["text"].split()) / 5
    def keep():
        unstream(raw)
        got = audio_seconds(raw)
        if got < least: raise ValueError(f"audio is cut: {got:.1f}s, expected about {least:.1f}s or more")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-c:a", "pcm_s16le", str(part)], check=True)
        part.replace(wav)
    bad = (OSError, ValueError, http.client.HTTPException, subprocess.CalledProcessError)
    if raw.exists():  # an earlier download of this recording may already be whole: no network needed
        try: return keep()
        except bad: pass
    refreshed = False
    for n in range(tries):
        try:
            raw.write_bytes(urllib.request.urlopen(urllib.request.Request(job["link"], headers={"User-Agent": "reel-pipeline"}), timeout=120).read())  # no key sent to the file host
            return keep()
        except bad as x:
            why = str(x)
            if getattr(x, "code", 0) == 403:  # the signed link expired: asking it again never helps
                why = "the link expired" if refreshed else refresh(job, wav.parent)
                if not refreshed and not why: refreshed = True; continue
            elif n < tries - 1: time.sleep(3 * (n + 1)); continue
            sys.exit(f"download failed ({x}; {why}). Recording {job['id']} is kept: no new credits")
    sys.exit(f"download failed. Recording {job['id']} is kept: no new credits")

def saved(text, d):
    """The recording already synthesized for exactly this script, if any."""
    try: job = json.loads((d / "job.json").read_text())
    except (OSError, ValueError): return None
    return job if job.get("text") == text and job.get("link") else None

def have_voice(text, d):
    return (d / "voice.wav").exists() and (d / "voice.txt").exists() and (d / "voice.txt").read_text() == text

def synthesize(r, d, text):
    """One paid Hamsa request. Its id and audio link are on disk before anything else can fail."""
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
        got = json.load(urllib.request.urlopen(req, timeout=180))["data"]
    except urllib.error.HTTPError as err:
        why = err.read()[:300].decode(errors="replace").replace(key, "***")
        if err.code in (400, 401, 402, 403, 404, 422, 429): ledger.release(entry)  # refused: nothing made
        sys.exit(f"Hamsa answered {err.code}: {why}")
    job = {k: got.get(k) for k in ("id", "status", "totalCost", "ttsVoiceId", "createdAt")}
    job.update(text=text, entry=entry, link=(got.get("jobResponse") or {}).get("ttsMediaFile") or got.get("mediaUrl"))
    (d / "voice.src").unlink(missing_ok=True)  # audio of an older recording
    (d / "job.json").write_text(json.dumps(job, ensure_ascii=False))
    ledger.recorded(entry, job["id"], job["totalCost"])
    if not job["link"]: sys.exit(f"no audio link (job {job['id']}, {job['status']}); the reserved credits stay counted")
    return job

def voice(r, d):
    """One Carla request per reel, reused if the script did not change. Returns (wav, seconds) or None."""
    if r.get("take"): d = OUT / r["take"]  # a preview that replays another reel's recording
    wav, said = d / "voice.wav", d / "voice.txt"
    text = spoken(r)
    if not have_voice(text, d):
        if r.get("preview_only"): sys.exit("preview only: its recording is missing, and a preview never spends credits")
        job = saved(text, d) or synthesize(r, d, text)
        download(job, wav)
        said.write_text(text)
        with wave.open(str(wav)) as w: ledger.settle(job["entry"], w.getnframes() / w.getframerate(), job.get("totalCost"), job["id"])
    with wave.open(str(wav)) as w: return wav, w.getnframes() / w.getframerate()

def timings(r, seconds=None):
    """Silent drafts only (estimated): each line gets time by its length. Voiced reels use align.py."""
    sizes = [len(l.get("say", l["text"])) for l in r["lines"]]
    total = seconds or len(spoken(r).split()) / 2.1
    at, out = 0.0, []
    for s in sizes:
        out.append([round(at, 2), round(at + total * s / sum(sizes), 2)]); at = out[-1][1]
    return out, round(total + 1.2, 2)

PROBE = """() => { const bad=[];
 for (const id of ['title','cap','kw']) { const e=document.getElementById(id); if(!e) continue; const c=getComputedStyle(e), b=e.getBoundingClientRect();
  if (c.display==='none'||c.visibility==='hidden'||+c.opacity<.99||!e.textContent.trim()||!b.width) continue;
  const r=document.createRange(); r.selectNodeContents(e);  // title words slide inside clipping boxes: measure the boxes
  for (const q of id==='title' ? [...e.querySelectorAll('b')].map(x=>x.getBoundingClientRect()) : r.getClientRects()) if (q.left<0||q.right>1081||q.top<0||q.bottom>1921) { bad.push('text off screen: '+id); break; }
  if (id!=='title' && e.scrollWidth>e.clientWidth+4) bad.push('text overflows: '+id); }
 const box=id=>{const e=document.getElementById(id);if(!e)return null;const c=getComputedStyle(e);if(c.display==='none'||+c.opacity<.99)return null;
   const q=[...e.querySelectorAll(id==='cap'?'span':'strong')].map(x=>x.getBoundingClientRect()).filter(x=>x.width);
   return q.length?[Math.min(...q.map(x=>x.left)),Math.min(...q.map(x=>x.top)),Math.max(...q.map(x=>x.right)),Math.max(...q.map(x=>x.bottom))]:null};
 const a=box('cap'),z=box('kw');
 if(a&&(a[0]<0||a[2]>1080||a[3]>1920))bad.push('caption clipped');
 if(a&&z&&a[0]<z[2]&&z[0]<a[2]&&a[1]<z[3]&&z[1]<a[3])bad.push('caption overlaps keyword card');
 return bad;}"""

def render(r, d, made):
    """The published Instagram style: tools/marketing-render's own scene, world, presenter, sound and timeline check
    (imported read-only), fed with our voice take instead of its voice: same look and encode as the English reels.
    Only reels with "hyperframes": true use the HyperFrames ad (ad/ad.py)."""
    if r.get("hyperframes"): return ad.render(r, d, made)
    sys.path.insert(0, str(ROOT / "tools/marketing-render"))
    import numpy as np, render as mk
    from playwright.sync_api import sync_playwright
    rate, video = 24000, d / "reel.mp4"
    r["world"] = r.get("world") or f"auto-{r['id']}"  # like the English reels: a world of its own, generated from the name
    if not (mk.ROOT / "worlds" / f"{r['world']}.json").exists():
        import newworld; newworld.write(r["world"])
    look = json.loads((mk.ROOT / "worlds" / f"{r['world']}.json").read_text())
    if made:
        pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(made[0]), "-f", "f32le", "-ac", "1", "-ar", str(rate), "-"], capture_output=True, check=True).stdout
        take = np.frombuffer(pcm, np.float32)
    scenes, issues, errors, sync = [], {}, [], {}
    tail = 1.4
    if made:  # the take plays untouched; every caption word gets the time it is really spoken
        spoken_words, shown = [], []
        for n, line in enumerate(r["lines"]):
            said = re.sub(r"(ڤي|V) (إيجنت|Agent)|Comment DEMO", lambda m: m[0].replace(" ", "_"), line.get("say", line["text"])).split()
            text = re.sub(r"(ڤي|V) (إيجنت|Agent)|Comment DEMO", lambda m: m[0].replace(" ", "_"), line["text"]).split()
            if len(said) != len(text): sys.exit(f"line {n + 1}: caption and spoken text have different word counts")
            spoken_words += said; shown += [(n, w.replace("_", " ")) for w in text]
        aligned = align.words(made[0], spoken_words)
        sync = {"heard": aligned["heard"], "pauses_pinned": aligned["pauses_pinned"]}
        timed = [(n, {**a, "w": w}) for a, (n, w) in zip(aligned["words"], shown)]
        lines = [[w for k, w in timed if k == n] for n in range(len(r["lines"]))]
        # a scene changes in the pause before its first word
        starts = [0.0] + [max(lines[n - 1][-1]["t"] + .1, lines[n][0]["t"] - .15) for n in range(1, len(lines))]
        total = made[1] + tail
        for n, (line, ws) in enumerate(zip(r["lines"], lines)):
            end = starts[n + 1] if n + 1 < len(lines) else total
            groups, first = [], 0  # short caption groups, same rule as the published reels
            for k, w in enumerate(ws):
                full = k + 1 < len(ws) and len(" ".join(x["w"] for x in ws[first:k + 2])) > 22
                if w["w"][-1] in ".?!,،؟" or k - first == 3 or full or k == len(ws) - 1: groups.append([first, k]); first = k + 1
            scenes.append({**line["scene"], "mood": "think" if n == 0 else "talk", "say": line["text"], "start": starts[n], "voice": ws[-1]["end"] - starts[n], "dur": end - starts[n], "words": ws, "groups": groups})
        voice = np.concatenate([take, np.zeros(int(rate * tail), np.float32)])
    else:
        times, total = timings(r, None)
        for n, (line, (a, b)) in enumerate(zip(r["lines"], times)):
            dur = b - a + (tail if n == len(times) - 1 else 0)
            ws, groups = mk.captions(line["text"], a, np.full(int(rate * dur), .03, np.float32), rate)
            scenes.append({**line["scene"], "mood": "talk", "say": line["text"], "start": a, "voice": b - a, "dur": dur, "words": ws, "groups": groups})
        total = times[-1][1] + tail
        voice = np.zeros(int(rate * total), np.float32)
    t = total
    hop = rate / FPS
    level = [float(np.sqrt(np.mean(voice[int(i * hop):int((i + 1) * hop)] ** 2))) for i in range(int(len(voice) / hop))]
    peak = float(np.percentile(level, 95)) or 1
    level = [min(1.0, v / peak) for v in level]
    level = [.2 * level[max(0, i - 1)] + .6 * v + .2 * level[min(len(level) - 1, i + 1)] for i, v in enumerate(level)]
    data = {"lang": "ar-LB", "fps": FPS, "total": t, "scenes": scenes, "level": level, "world": r["world"], "keyword": r["keyword"],
            "logos": {f: mk.uri(mk.ASSETS / "brand" / f) for f in ("lockup.svg", "lockup-dark.svg")}}
    post = {"id": r["id"], "keyword": r["keyword"], "direction": {"concept": r["title"]}}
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
        sound = ["-i", str(wav), "-af", mk.master(wav), "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2", "-shortest"] if made else [
                 "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2", "-shortest"]  # a silent draft still gets an audio track
        cap = min(3600, int(14e6 * 8 / t / 1000) - 224)  # the English encode (render.py), same upload limit
        enc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(FPS), "-i", "-", *sound,
                                "-vf", "scale=1080:1920:in_range=pc:out_range=tv:out_color_matrix=bt709:flags=lanczos+accurate_rnd+full_chroma_int,format=yuv420p",
                                "-c:v", "libx264", "-preset", "slow", "-tune", "animation", "-crf", "18", "-profile:v", "high", "-level:v", "4.0", "-refs", "4", "-g", str(FPS * 2), "-maxrate", f"{cap}k", "-bufsize", f"{cap * 2}k",
                                "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
                                "-movflags", "+faststart", "-r", str(FPS), str(video)], stdin=subprocess.PIPE)
        frames = len(level)
        for i in range(frames):
            page.evaluate("i => seek(i)", i)
            if i % 10 == 0:
                for x in page.evaluate(PROBE): issues.setdefault(x, f"{x} @{i / FPS:.1f}s")
            enc.stdin.write(page.screenshot(type="jpeg", quality=100))
        enc.stdin.close()
        if enc.wait(): sys.exit("ffmpeg failed")
        page.evaluate("i => seek(i)", int((scenes[0]["start"] + scenes[0]["voice"] * .85) * FPS))  # cover: the hook
        page.screenshot(path=str(d / "cover.png"))
        for sc in scenes if made else []:
            for k, w in enumerate(sc["words"]):
                nxt = sc["words"][k + 1]["t"] if k + 1 < len(sc["words"]) else sc["start"] + sc["dur"]
                frame = math.ceil(w["t"] * FPS - 1e-6)  # the first frame at or after the word starts
                if frame / FPS >= nxt: continue
                page.evaluate("i => seek(i)", frame)
                shown_now = page.evaluate("() => document.querySelector('#cap span.cur')?.textContent")
                sync["checked"] = sync.get("checked", 0) + 1
                if shown_now != w["w"]: errors.append(f"caption out of step at {w['t']}s: shows {shown_now!r}, voice says {w['w']!r}")
        browser.close()
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries", "stream=width,height,nb_read_frames", "-of", "json", str(video)], capture_output=True, text=True, check=True).stdout)["streams"][0]
    if (info["width"], info["height"]) != (1080, 1920) or abs(int(info["nb_read_frames"]) - frames) > 1: errors.append(f"broken video: {info}")
    if "black_start" in subprocess.run(["ffmpeg", "-i", str(video), "-vf", "blackdetect=d=0.2:pix_th=0.03", "-an", "-f", "null", "-"], capture_output=True, text=True).stderr: errors.append("black frames")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-vf", f"fps=8/{frames / FPS},scale=360:-1,tile=8x1", "-frames:v", "1", str(d / "sheet.jpg")], check=True)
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
    state(rid, id=rid, title=r["title"], status="failed_checks" if issues else "preview", voiced=bool(made), style="HyperFrames ad" if r.get("hyperframes") else "Instagram (" + r["world"] + ")", pending=[l["next_say"] for l in r["lines"] if "next_say" in l], seconds=round(frames / FPS, 1),
          facts=facts, issues=issues, sync=sync, estimated_credits=ledger.estimate(spoken(r)), built=ledger.now().isoformat(timespec="seconds"), approved=None, slot=None)
    print(rid, state(rid)["style"], f"{frames / FPS:.1f}s", "voiced" if made else "SILENT DRAFT", "issues:", issues or "none")

def approve(rid, again):
    s = state(rid)
    if rid != again: sys.exit("type the id twice to confirm")
    if s.get("status") != "preview": sys.exit(f"not in preview (status: {s.get('status')})")
    if not s.get("voiced"): sys.exit("silent draft: build with --voice first")
    if load(rid).get("preview_only"): sys.exit("preview only: " + load(rid)["preview_only"])
    bad = fact_check(load(rid))[1]
    if bad: sys.exit("not approvable:\n" + "\n".join(bad))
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
        while True:  # one reel a day, today included if the slot is still ahead
            slot = f"{day.date()} {CFG['post_time']}"
            if slot > ledger.now().strftime("%Y-%m-%d %H:%M") and slot not in taken: break
            day += timedelta(days=1)
        taken.add(slot); state(s["id"], status="scheduled", slot=slot); print(s["id"], "->", slot, "(hand-off only, not posted)")

def hq(*args):
    return subprocess.run(["node", str(HERE / "hq.mjs"), *args], capture_output=True, text=True, check=True, timeout=60).stdout.strip()

def notify(text):
    """Telegram alert to the owner through the database outbox (no git). A failure is only logged: it never stops a build."""
    try: hq("note", text.strip())
    except Exception as x: print("telegram note not sent:", x, getattr(x, "stderr", ""), "|", text)

# choices are keyed by build, so a re-rendered reel starts undecided
REVIEW_JS = """
const rows=[...document.querySelectorAll('.choose')], out=document.getElementById('out'), copy=document.getElementById('copy'), key=r=>'reel:'+r.dataset.id+':'+r.dataset.built;
function show(){const lines=[];rows.forEach(r=>{const v=localStorage.getItem(key(r));r.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.v===v));if(v)lines.push(v+' '+r.dataset.id)});
 out.textContent=lines.join('\\n')||'No choice yet.';copy.disabled=!lines.length;copy.textContent='Copy decision'}
rows.forEach(r=>r.addEventListener('click',e=>{const v=e.target.dataset.v;if(!v||e.target.disabled)return;localStorage.getItem(key(r))===v?localStorage.removeItem(key(r)):localStorage.setItem(key(r),v);show()}));
copy.onclick=()=>navigator.clipboard.writeText(out.textContent).then(()=>copy.textContent='Copied');show();
"""

def sync_text(x):
    return f"{x['checked']} words timed from the audio and checked on screen ({x['heard']:.0%} of the letters recognised)" if x else "not measured (silent)"

QUEUE = OUT / "queue.json"

def queued():
    return json.loads(QUEUE.read_text()) if QUEUE.exists() else []

def save_queue(items):
    OUT.mkdir(exist_ok=True); QUEUE.write_text(json.dumps(items, indent=1))

def queue(rid):
    r = load(rid)
    bad = fact_check(r)[1] + shape(r)
    if bad or r.get("preview_only"): sys.exit("not queued:\n" + "\n".join(bad or ["preview only"]))
    if rid not in queued(): save_queue(queued() + [rid])
    print("queued:", ", ".join(queued()))

def stage(rid):
    """Puts the video on city.vagent.online/marketing as waiting for approval (never approves, never publishes)."""
    subprocess.run(["node", str(HERE / "stage.mjs"), rid], check=True)

def run_queue():
    """Daily job: voices at most ONE waiting script when the credit guard allows, builds it and stages it for approval."""
    if not queued(): return print("queue empty")
    rid = queued()[0]
    r = load(rid)
    if bad := fact_check(r)[1] + shape(r):  # never voice a script that would be refused later
        notify(f"VAgent reels: {rid} script rejected, 0 credits used: " + "; ".join(bad)[:500]); return print("rejected:", bad)
    if not (have_voice(spoken(r), OUT / rid) or saved(spoken(r), OUT / rid)):  # a saved recording costs nothing
        try: ledger.check(json.loads(ledger.PATH.read_text()) if ledger.PATH.exists() else {}, rid, ledger.estimate(spoken(r)), ledger.now())
        except ledger.Blocked as e:
            told = OUT / "blocked.txt"; line = f"{ledger.now().date()} {rid}"
            if not told.exists() or told.read_text() != line:  # one alert per reel per day
                notify(f"VAgent reels: {rid} is waiting, voice not recorded. Credit guard: {e}. 0 credits used."); told.write_text(line)
            return print("blocked:", e)
    try: build(rid, True)
    except (Exception, SystemExit) as x:  # stays queued: tomorrow's run reuses the recording if one was made
        notify(f"VAgent reels: {rid} did not finish today: {str(x)[:500]}"); raise
    s = state(rid)
    if s["status"] != "preview":
        notify(f"VAgent reels: {rid} was voiced but failed the checks, not staged: " + "; ".join(s["issues"])[:600]); save_queue(queued()[1:]); return
    stage(rid); save_queue(queued()[1:])
    m = ledger.status(json.loads(ledger.PATH.read_text()), ledger.now())
    notify(f"VAgent reel {rid} is ready to review with Carla's voice: https://city.vagent.online/marketing\nApprove before 19:00 Beirut to post at 19:00 (later = next free day). Nothing publishes without your approval.\nCredits {m['month']}: {m['spent']} used, {m['remaining']} of the {ledger.CFG['monthly_cap']} cap left.")

def watchdog():
    """10:00 Beirut: today's Lebanese reel must be on /marketing; if not, one retry and an alert (hours before 19:00)."""
    now = ledger.now()
    if not "10:00" <= now.strftime("%H:%M") < CFG["post_time"]: return print("watchdog: outside 10:00-19:00")
    day = str(now.date())
    if hq("staged", day) == "yes": return print("watchdog:", day, "Lebanese reel is staged")
    why = ""
    try: run_queue()
    except (Exception, SystemExit) as x: why = str(x)[:400]
    ok = hq("staged", day) == "yes"
    notify(f"VAgent watchdog: today's Lebanese reel was missing at {now:%H:%M}. " + ("The retry worked: approve it on https://city.vagent.online/marketing before 19:00." if ok else
           f"The retry did NOT fix it, 19:00 is at risk. {why or 'See ~/Library/Logs/vagent/reel-queue.log (empty queue or credit guard).'}"))

def batch(forced=False):
    """The Start button on /marketing (polled every 10 minutes): today's English reel (server) and Lebanese reel (here),
    both staged for approval. Never approves or publishes."""
    if not forced and hq("claim") != "yes": return
    done = []
    try:
        req = urllib.request.Request(CFG["site"] + "/hook/marketing", json.dumps({"action": "daily"}).encode(),
                                     {"X-VAgent-Secret": (Path.home() / "agent-tools/.vagent-webhook-secret").read_text().strip(), "Content-Type": "application/json", "User-Agent": "reel-pipeline"})
        done.append("English: " + json.load(urllib.request.urlopen(req, timeout=400))["result"])
    except Exception as x: done.append(f"English failed: {str(x)[:200]}")
    try:
        with one_run():
            day = str(ledger.now().date())
            if hq("staged", day) != "yes": run_queue()
            done.append("Lebanese: ready for approval." if hq("staged", day) == "yes" else "Lebanese: not staged (empty queue or credit guard).")
    except (Exception, SystemExit) as x: done.append(f"Lebanese failed: {str(x)[:300]}")
    text = " ".join(done); print("batch:", text)
    hq("done", text); notify("VAgent batch: " + text + "\nhttps://city.vagent.online/marketing")

@contextmanager
def one_run():
    """The 09:00 job and the watchdog never run together (both start on wake), so nothing is voiced twice."""
    lock = Path.home() / "vagent-render/reel-queue.lock"  # outside the iCloud-synced Desktop
    lock.parent.mkdir(exist_ok=True)
    with open(lock, "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX); yield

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
        waiting = f"<p class=warn>Pronunciation fix not recorded yet (waiting for the voice credit guard). This audio still says the old wording for:</p><ul dir=rtl lang=ar>{''.join(f'<li>{e(x)}</li>' for x in s['pending'])}</ul>" if s.get("pending") else ""
        sound = "Voice: Carla (Hamsa, Lebanese)" if s["voiced"] else "NO VOICEOVER YET (silent draft, estimated timing). Cannot be approved."
        cards.append(f"""<article><h2>{e(s['title'])}</h2><p class=tag>{e(s['status'])} · not published · {s['seconds']}s · {e(s['style'])} style</p><p class=warn>{e(sound)}</p>
{waiting}<video controls playsinline preload=metadata poster="/media/{rid}-cover.png" src="/media/{rid}-reel.mp4"></video><h3>Script</h3><div dir=rtl lang=ar>{''.join(f'<p>{e(l["text"])}</p>' for l in r['lines'])}</div>
<h3>Caption</h3><pre dir=rtl lang=ar>{e(r['caption'])}</pre><h3>Cover</h3><img src="/media/{rid}-cover.png" alt="Cover frame"><h3>Fact check</h3><ul>{facts}</ul><p>Frame check: {e('; '.join(s['issues']) or 'passed')}</p><p>Caption sync: {e(sync_text(s.get('sync')))}</p><div class=choose data-id="{rid}" data-built="{s['built']}"><button data-v=approve{'' if s['voiced'] and s['status'] == 'preview' else ' disabled'}>Approve</button><button data-v=reject>Reject</button></div></article>""")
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
    elif cmd == "queue": queue(a[0])
    elif cmd == "run-queue":
        with one_run(): run_queue()
    elif cmd == "batch": batch("--now" in a)
    elif cmd == "watchdog":
        with one_run(): watchdog()
    elif cmd == "stage": stage(a[0])
    elif cmd == "notify": notify(a[0])
    elif cmd == "status":
        print(ledger.status(json.loads(ledger.PATH.read_text()) if ledger.PATH.exists() else {}, ledger.now()))
        for p in sorted(OUT.glob("*/state.json")):
            s = json.loads(p.read_text()); print(s["id"], s["status"], "voiced" if s["voiced"] else "silent", s.get("slot") or "")
    else: sys.exit(__doc__)
