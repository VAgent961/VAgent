"""Hamsa (tryhamsa.com) Lebanese text-to-speech, for auditions only: reels still use voice_ar.py.
The key is read from HAMSA_API_KEY and is never printed or stored.
  python3 tts_hamsa.py voices                      list the account's Lebanese voices
  python3 tts_hamsa.py clip [Voice ...]            one short test clip per voice (default: HAMSA_VOICE, else Carla and Majd)
Clips go to ~/vagent-render/hamsa (HAMSA_OUT changes it). Each clip spends account credits."""
import json, os, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path

API = "https://api.tryhamsa.com"
TEXT = "هَلّق شو رأيك نعمل brainstorming session صغيرة قبل الـ meeting؟ Claude بيحضّرلك الـ agenda، وإنت بس بتوافق."

def request(path, body=None):
    key = os.environ.get("HAMSA_API_KEY", "").strip()
    if not key:
        sys.exit("HAMSA_API_KEY is not set. Create a key at tryhamsa.com, then run with HAMSA_API_KEY in the environment.")
    req = urllib.request.Request(API + path, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": "Token " + key, "Content-Type": "application/json", "User-Agent": "vagent-render"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        sys.exit(f"Hamsa answered {e.code}: {e.read()[:300].decode(errors='replace').replace(key, '***')}")

def voices():
    return json.loads(request("/v2/tts/voices/catalog?" + urllib.parse.urlencode({"language": "leb"}))).get("voices", [])

def synth(text, speaker):
    wav = request("/v1/realtime/tts", {"text": text, "speaker": speaker, "dialect": "leb", "sampleRate": "16k"})
    if wav[:4] != b"RIFF":
        sys.exit(f"Hamsa did not return a WAV file for {speaker}: {wav[:200]!r}")
    return wav

def main(args):
    if args[:1] == ["voices"]:
        for v in voices():
            print(v.get("name"), v.get("gender"), v.get("language"), v.get("id"))
    elif args[:1] == ["clip"]:
        out = Path(os.environ.get("HAMSA_OUT", Path.home() / "vagent-render" / "hamsa"))
        out.mkdir(parents=True, exist_ok=True)
        for name in args[1:] or [x for x in [os.environ.get("HAMSA_VOICE")] if x] or ["Carla", "Majd"]:
            f = out / f"hamsa_{''.join(c for c in name if c.isalnum() or c in '-_')}.wav"
            f.write_bytes(synth(TEXT, name))
            print(f)
    else:
        sys.exit(__doc__)

if __name__ == "__main__":
    main(sys.argv[1:])
