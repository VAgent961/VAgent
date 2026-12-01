"""Real word times for a voice take: local faster-whisper (free) + the file's own pauses. No network voice calls."""
import difflib, hashlib, json, re, subprocess
from pathlib import Path
import numpy as np

# local model folder if present (faster-whisper "small", ~480 MB), else fetched by name
LOCAL = Path.home() / "vagent-render/models/faster-whisper-small"
MODEL = str(LOCAL) if (LOCAL / "model.bin").exists() else "small"
key = lambda s: re.sub(r"[\W_ً-ْ]", "", s.lower().translate(str.maketrans("أإآةىڤ", "اااهيف")))

def speech(wav):
    """[start, end] of every stretch of sound between pauses of 0.12 s or more."""
    pcm = np.frombuffer(subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(wav), "-f", "f32le", "-ac", "1", "-ar", "16000", "-"], capture_output=True, check=True).stdout, np.float32)
    loud = np.flatnonzero(np.abs(pcm) > .012)
    cuts = np.flatnonzero(np.diff(loud) > 1920)
    runs = [[float(loud[a] / 16000), float(loud[b] / 16000)] for a, b in zip([0, *(cuts + 1)], [*cuts, len(loud) - 1])]
    return pcm, [r for r in runs if r[1] - r[0] >= .04] or runs  # a lone click is not speech

def words(wav, tokens):
    """[{w, t, end}] for the spoken tokens (a token may hold several words joined by "_"), and the share of letters heard."""
    pcm, runs = speech(wav)
    stamp = hashlib.sha1(wav.read_bytes() + " ".join(tokens).encode() + Path(__file__).read_bytes()).hexdigest()
    cache = wav.parent / "words.json"
    if cache.exists() and (saved := json.loads(cache.read_text()))["stamp"] == stamp: return saved
    from faster_whisper import WhisperModel
    segments, _ = WhisperModel(MODEL, device="cpu", compute_type="int8").transcribe(pcm, language="ar", word_timestamps=True, beam_size=5, temperature=0, condition_on_previous_text=False)  # no prompt: it makes the model skip the opening
    heard, times = "", []  # every heard letter with its own start time
    for w in (w for s in segments for w in s.words):
        k = key(w.word)
        heard += k; times += [w.start + (w.end - w.start) * i / len(k) for i in range(len(k))]
    script = "".join(map(key, tokens))
    at = {}
    for a, b, n in difflib.SequenceMatcher(None, script, heard, autojunk=False).get_matching_blocks():
        for i in range(n): at[a + i] = times[b + i]
    if len(at) < .6 * len(script): raise RuntimeError(f"alignment heard only {len(at) / len(script):.0%} of the script")
    known = sorted(at)
    starts = np.interp(np.cumsum([0] + [len(key(t)) for t in tokens[:-1]]), known, [at[i] for i in known]).tolist()
    # the file knows best where sound starts again: after a pause, the sentence break (else the nearest word) begins exactly there
    pinned = {0: runs[0][0]}
    for onset, _ in runs[1:]:
        later = range(max(pinned) + 1, len(tokens))
        breaks = [i for i in later if tokens[i - 1][-1] in ".?!,;:،؛؟" and abs(starts[i] - onset) <= .9]
        near = breaks or [i for i in later if abs(starts[i] - onset) <= .45]
        if near: pinned[min(near, key=lambda i: abs(starts[i] - onset))] = onset
    out = []
    for i, s in enumerate(starts):
        if i in pinned: s = pinned[i]
        else:  # between the pinned words around it, and never inside a pause
            for onset, end in runs:
                if s < onset: s = onset; break
                if s <= end - .08: break
            after = min((k for k in pinned if k > i), default=None)
            if after is not None:
                stop = max((e for _, e in runs if e <= pinned[after]), default=pinned[after])
                s = min(s, stop - .14 * (after - i))
            s = max(s, out[-1] + .12)
        out.append(s)
    inside = lambda a, b: sum(max(0, min(b, e) - max(a, o)) for o, e in runs)  # seconds of sound between two moments
    for i in range(len(out) - 2):  # a mis-heard stretch shows as words piled up, or one word holding seconds of speech
        if out[i + 2] - out[i] < .24 or inside(out[i], out[i + 1]) > 1.6:
            raise RuntimeError(f"alignment not trustworthy near {out[i]:.2f}s ('{tokens[i]}')")
    result = {"stamp": stamp, "heard": round(len(at) / len(script), 3), "pauses_pinned": len(pinned),
              "words": [{"w": w, "t": round(t, 3), "end": round(min([e for _, e in runs if e > t][:1] + (out[i + 1:i + 2]), default=t + .3), 3)} for i, (w, t) in enumerate(zip(tokens, out))]}
    cache.write_text(json.dumps(result, ensure_ascii=False, indent=1))
    return result
