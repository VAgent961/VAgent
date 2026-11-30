# Lebanese reel pipeline (local, preview only: it cannot post anywhere)
Run with `~/vagent-render/venv311/bin/python -B pipeline.py ...` (Chrome + ffmpeg).
1. **Script agent** (Claude writes `reels/<id>.json`): conversational Lebanese, English/French tech words where people say them, no MSA, about 40 words (<= 25 s). `lines[].text` = caption, optional `say` = voice spelling; every factual line needs `evidence: [repo file, exact quote]`, others `kind: hook|cta`. `check <id>` runs the fact check (quote must exist; formal-Arabic and hype words rejected). It proves the source says it, a person still judges the wording.
2. **Video** (the published Instagram style): `build <id> --voice` imports `tools/marketing-render` read-only (its `scene.html`, a `worlds/` look, presenter, sound, timeline check); each line has a `scene` (title, shot, items). `say` = what the take says, `next_say` + `next_text` = a take waiting for the guard: record it with `--voice --next`.
Caption timing (`align.py`): word times come from the voice file itself (local faster-whisper small + pauses; the take is never cut), and the render checks the highlighted word on screen against each one.
3. **Checks**: safe area, overflow, contrast, missing files, frame count, black frames; writes reel.mp4, cover.png, sheet.jpg, caption.txt to `out/<id>/`. `site` builds the review page (`/marketing` on the preview; its Approve/Reject buttons only produce text to paste back, then run `approve` / `reject`).
4. **Approval**: `approve <id> <id>` (voiced previews only), then `schedule` gives a Tue/Fri 19:00 slot. Hand-off only: not connected to the live marketing queue or Instagram.

## Credits (ledger.py, `credits_ledger.json`, test: `python3 test_ledger.py`)
Cap 35 of 50 per calendar month, daily pace = remaining / days left, 2 voiced reels per week with at most one redo each, 2 per run; reserved before each call, no auto-retry; a block sends a Telegram note. Hamsa's own renewal date and balance are not read: check the dashboard.
Key: `HAMSA_API_KEY` or `~/agent-tools/.hamsa-key` (never commit). The job's `totalCost` is recorded; first two calls matched 2 credits/min. The current key cannot read balance, projects or job lists (403).

## Preview deploy
Copy `out/site` to a temp folder named `hassan-mezher-portfolio`, `vercel link --yes --project hassan-mezher-portfolio`, `vercel deploy` (never `--prod`).
