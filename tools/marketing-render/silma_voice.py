"""SILMA TTS v1 (open weights Apache 2.0, code MIT) with the one reference voice its authors allow for commercial use.
Never use the library's default reference (ar.ref.24k.wav): its authors say it is for demonstration only.
Another clip you hold the rights to: SILMA_REF_LOCAL=clip.wav (6-8 s) and SILMA_REF_TEXT="its exact words".
  python3 silma_voice.py bench post.json outdir   speak a post's lines in each variant, report speed and transcriber score"""
import json, os, re, sys, time, types
from importlib.resources import files
from pathlib import Path
import numpy as np
import voice_ar

REF = "infer/ref_audio_samples/silma-ref-voice-commercial.wav"
SEED = 7
# name -> (diffusion steps, speed, cut lines into phrases): fewer steps is faster
VARIANTS = {"A_lines": (16, 1.05, False), "B_phrases": (10, 1.1, True)}
SHORT = 25  # SILMA slows any text shorter than this by 1.3x, which sounds like lag: say() cancels that
MIN = 10    # a shorter phrase is joined to its neighbour
PAUSE = {".": .34, "؟": .34, "?": .34, "!": .34, "،": .17, ":": .17, ",": .17}

def load():
    try:
        import nemo_text_processing  # noqa: F401  (needs OpenFst: not installable on a plain Mac)
    except ImportError:  # only used to spell out numbers, which is off below
        for name in ("nemo_text_processing", "nemo_text_processing.text_normalization", "nemo_text_processing.text_normalization.normalize"):
            sys.modules[name] = types.ModuleType(name)
        sys.modules[name].Normalizer = None
    import silma_tts.api as api
    local = os.environ.get("SILMA_MODEL_DIR")  # weights already on disk (the library always asks its cache otherwise)
    if local:
        api.cached_path = lambda url, **kw: Path(local) / url.rsplit("/", 1)[1]
    ref = os.environ.get("SILMA_REF_LOCAL") or str(files("silma_tts").joinpath(REF))
    if not Path(ref).is_file():  # older package builds ship without it
        ref = os.environ["SILMA_REF"]
    # auto-diacritics are formal Arabic and would undo the dialect
    return api.SilmaTTS(enable_normalizer=False, force_tashkeel=False), ref

def phrases(text):
    """Short spoken chunks cut at punctuation, never shorter than SHORT unless the line itself is."""
    out = []
    for part in (p.strip() for p in re.findall(r"[^.!?؟،:,]+[.!?؟،:,]*", text)):
        if out and (len(out[-1]) < MIN or len(part) < MIN):
            out[-1] += " " + part
        elif part:
            out.append(part)
    return out

def trim(a, sr):
    loud = np.flatnonzero(np.abs(a) > .004)
    if not len(loud):
        return a
    a = np.array(a[max(0, loud[0] - sr // 50):loud[-1] + sr // 12])
    edge = min(len(a) // 2, sr // 100); ramp = np.linspace(0, 1, edge, dtype=a.dtype)
    a[:edge] *= ramp; a[len(a) - edge:] *= ramp[::-1]
    return a

def say(tts, ref, ref_text, text, steps, speed, split):
    """One script line, whole or as phrases joined with breath-length pauses. Returns (audio, rate)."""
    parts = []
    text = voice_ar.shown(text)  # Latin tech words stay Latin: the model reads both languages
    chunks = phrases(text) if split else [text]
    for i, chunk in enumerate(chunks):
        wav, sr, _ = tts.infer(ref_file=ref, ref_text=ref_text, gen_text=chunk, seed=SEED, speed=speed * (1.3 if len(chunk) < SHORT else 1), nfe_step=steps, normalize_numbers=False, force_tashkeel=False)
        parts.append(trim(np.asarray(wav, np.float32), sr))
        if i < len(chunks) - 1:
            parts.append(np.zeros(int(sr * PAUSE.get(chunk[-1], .12)), np.float32))
    return np.concatenate(parts), sr

def bench(post, out):
    import soundfile as sf
    import audio_qa
    out.mkdir(parents=True, exist_ok=True)
    t = time.time(); tts, ref = load(); print(f"::notice title=SILMA load::{time.time() - t:.0f}s on {tts.device}", flush=True)
    # a wrong transcript of the reference makes the model misjudge the pace, so its language is detected, not assumed
    ref_text = os.environ.get("SILMA_REF_TEXT") or tts.transcribe(ref)
    print(f"::notice title=SILMA reference::{ref_text}", flush=True)
    summary = []
    for name, (steps, speed, split) in VARIANTS.items():
        parts, total, seconds, scores = [], 0.0, 0.0, []
        for n, s in enumerate(post["scenes"]):
            t = time.time(); a, sr = say(tts, ref, ref_text, s["say"], steps, speed, split); total += time.time() - t
            score = float(audio_qa.compare(s["say"], audio_qa.hear(a, sr))[0])
            seconds += len(a) / sr; scores.append(score); parts += [a, np.zeros(int(sr * .4), np.float32)]
        sf.write(out / f"silma_{name}.wav", np.concatenate(parts), sr)
        line = f"{name}: {seconds:.1f}s speech in {total:.0f}s ({total / seconds:.1f}x realtime), match {np.mean(scores):.0%}, worst {min(scores):.0%}"
        summary.append(line); print(f"::notice title=SILMA {name}::{line}", flush=True)
    (out / "note.txt").write_text(f"SILMA voice test (script of {post['id']}; audio only, not a reel), free cloud runner.\n" + "\n".join(summary))

if __name__ == "__main__":
    if sys.argv[1:2] != ["bench"]:
        sys.exit(__doc__)
    try:
        bench(json.loads(Path(sys.argv[2]).read_text()), Path(sys.argv[3]))
    except Exception as e:  # readable on the run page without opening the log
        import traceback
        where = " < ".join(f"{Path(f.filename).name}:{f.lineno}" for f in reversed(traceback.extract_tb(e.__traceback__)[-5:]))
        print(f"::error title=SILMA::{type(e).__name__}: {str(e)[:500]} [{where}]".replace("\n", " "), flush=True)
        raise
