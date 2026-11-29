"""SILMA TTS v1 (open weights Apache 2.0, code MIT) with the one reference voice its authors allow for commercial use.
Never use the library's default reference (ar.ref.24k.wav): its authors say it is for demonstration only.
  python3 silma_voice.py bench post.json outdir   speak a post's lines, report speed and transcriber score"""
import json, os, sys, time
from importlib.resources import files
from pathlib import Path
import numpy as np
import voice_ar

REF = "infer/ref_audio_samples/silma-ref-voice-commercial.wav"
SEED = 7

def load():
    from silma_tts.api import SilmaTTS
    ref = str(files("silma_tts").joinpath(REF))
    if not Path(ref).is_file():  # older package builds ship without it
        ref = os.environ["SILMA_REF"]
    return SilmaTTS(force_tashkeel=False), ref  # auto-diacritics are formal Arabic and would undo the dialect

def bench(post, out):
    import soundfile as sf
    import audio_qa
    out.mkdir(parents=True, exist_ok=True)
    t = time.time(); tts, ref = load(); print(f"::notice title=SILMA load::{time.time() - t:.0f}s on {tts.device}", flush=True)
    ref_text = audio_qa.hear(*_mono(ref))
    parts, total, seconds, scores = [], 0.0, 0.0, []
    for n, s in enumerate(post["scenes"]):
        text = voice_ar.shown(s["say"])  # Latin tech words stay Latin: the model reads both languages
        t = time.time()
        wav, sr, _ = tts.infer(ref_file=ref, ref_text=ref_text, gen_text=text, seed=SEED, speed=1.0, force_tashkeel=False)
        took = time.time() - t
        a = np.asarray(wav, np.float32); sf.write(out / f"line{n + 1}.wav", a, sr)
        score = float(audio_qa.compare(s["say"], audio_qa.hear(a, sr))[0])
        gap = max([e - b for b, e in audio_qa.gaps(a, sr) if b > .15 and e < len(a) / sr - .25] or [0])
        total += took; seconds += len(a) / sr; scores.append(score); parts += [a, np.zeros(int(sr * .3), np.float32)]
        print(f"::notice title=SILMA line {n + 1}::{len(a) / sr:.1f}s audio in {took:.1f}s; heard {score:.0%}; longest pause {gap:.2f}s", flush=True)
    sf.write(out / "silma_full.wav", np.concatenate(parts), sr)
    (out / "note.txt").write_text(f"SILMA TTS test (script of {post['id']}; audio only, not a reel). {seconds:.1f}s of speech generated in {total:.0f}s on the free cloud runner. "
                                  f"Transcriber match {np.mean(scores):.0%} (worst line {min(scores):.0%}). Voice: SILMA's commercial reference.")
    print(f"::notice title=SILMA total::{seconds:.1f}s audio in {total:.0f}s ({total / seconds:.1f}x realtime); mean heard {np.mean(scores):.0%}, worst {min(scores):.0%}", flush=True)

def _mono(path):
    import soundfile as sf
    a, sr = sf.read(path, dtype="float32")
    return (a.mean(axis=1) if a.ndim > 1 else a), sr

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
