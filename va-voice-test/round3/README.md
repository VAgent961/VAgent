# Round 3 voice tuning (test only; the live reel voice is untouched)
- `config.json` = script, voice, rate/pitch, `say` pronunciation patches, audio filter. Patch it; never start over.
- Build the next clip: `~/vagent-render/venv311/bin/python va-voice-test/round3/build.py v2` → `v2.mp3` + `v2.json` (config used, segment + word timings).
- Send to Telegram: commit and push with `[round3 v2]` in the message. `[round3 pick]` re-compares voices (`score.py`).
- Baseline pick (large-v3-turbo transcript match / longest pause): Andrew multilingual 76% / 0.56 s; Rami 57% / 1.11 s; Layla 58% / 1.03 s; Brian, Emma, Remy, Vivienne, Ava 53–59%.

## Notes per round
- v1: baseline, no pronunciation patches. Waiting for listening notes.
