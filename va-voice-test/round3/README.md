# Round 3 voice tuning (test only; the live reel voice is untouched)
- `config.json` = script, voice, rate/pitch, `say` pronunciation patches, audio filter. Patch it; never start over.
- Build the next clip: `~/vagent-render/venv311/bin/python va-voice-test/round3/build.py v2` → `v2.mp3` + `v2.json` (config used, spoken text, segment + word timings; `max_pause` caps breaks; every `[round3 vN]` send also transcript-checks vN against v1 (`check.py`)).
- Send to Telegram: commit and push with `[round3 v2]` in the message. `[round3 pick]` re-compares voices (`score.py`).
- Baseline pick (large-v3-turbo transcript match / longest pause): Andrew multilingual 76% / 0.56 s; Rami 57% / 1.11 s; Layla 58% / 1.03 s; Brian, Emma, Remy, Vivienne, Ava 53–59%.

## Notes per round
- v1: baseline, no pronunciation patches. Waiting for listening notes.
- v2: notes on v1 = bad language switches, bad Arabic. Voice → ar-LB-RamiNeural, rate +6%; `say` rewrites each line in vocalised Lebanese with English terms in Arabic letters (no Latin, no detached الـ/بـ, no commas at switches); breaks capped at 0.3 s. Waiting for listening notes.
- v3: notes on v2 = still a bit robotic, some words unclear/merged, silent tail. Light harakat only, commas/exclamations for phrasing, `prosody` (rate/pitch per line, one request each, `line_gap`), `gaps` (tiny breath after a word), `tail` (end trim), new spellings for appointment/update/approve/order. Waiting for listening notes.
- v4: notes on v3 = still sounds AI, rough word-to-word flow. One take (single request; no per-line prosody, inserted gaps; only sentence-end silence capped at `max_pause` 0.45 s), no pitch shift, rate +4%, plain spellings, fewer commas, constant gain + limiter instead of dynamic loudnorm, end trim kept. Waiting for listening notes.
- v5: notes on v4 = the Arabic must be 100% Lebanese. Script rewritten in everyday Lebanese (new `lines`, no `say` patches, English only for the brand and ديمو); delivery settings unchanged. Waiting for listening notes.
- v6: notes on v5 = words still said wrong. Spellings picked with `probe.py` (candidates in `probe.json`, commit "[round3 probe]"): drop عم in the hook, brand starts its own sentence, بيجاوب الزباين, إذا بدّك. Waiting for listening notes.
- v7: exact wording and phrasing supplied by the owner (5 lines, no `say` patches); delivery settings unchanged. Waiting for listening notes.
- v8: Rami tuning stopped. Voiceover = owner's recording (`source`, local only, gitignored): trimmed, high-pass + light noise reduction, light compression, constant gain to -16 LUFS + limiter. Remove `source` from config to build TTS again.
- v9: new script test, exact owner wording. No recording of it yet, so Rami TTS with the v7 delivery settings (no tuning). v8 (own recording) config is in `v8.json`; add its `source`/`cleanup`/`trim` back to clean a new take.
- v10: Rami/TTS dropped for good (owner: output not acceptable). Voiceover = the v8 cleaned recording (`track`), identical audio; lines and timings are v8's, not the v9 script. A new script needs a new recording.
- v11 (pending): owner picks a Hamsa AI Lebanese voice from the list in `note.txt`.
