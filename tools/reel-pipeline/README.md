# Lebanese reel pipeline (local; it can stage for approval, it cannot approve or post)
Run with `~/vagent-render/venv311/bin/python -B pipeline.py ...` (Chrome + ffmpeg).
1. **Script** (Claude writes `reels/<id>.json`, start from `template.json`). Write for someone who has never heard of AI:
   - Everyday Lebanese, short sentences, one real problem a shop owner knows (unanswered message, lost customer, messy orders and bookings) and what changes. Talk to one person.
   - No tech words at all (AI, automation, bot, workflow, ذكاء اصطناعي, أتمتة...). `V Agent` and `Comment DEMO` stay as they are. No MSA, no hype, no numbers you cannot prove.
   - 4 lines, at most 34 spoken words (about 15-18 s): hook, answer, result, closing.
   - **Every reel** closes with `Comment DEMO، وتابعونا لأنو مننشر ومنشارك كل شي هون.` in the voice, on the end card and in the caption.
   - Each factual line needs `evidence: [repo file, exact quote]`; others `kind: hook|cta`. `check <id>` enforces all of this; a person still judges the wording.
2. **Video**: by default the same engine, look and encode as the English reels (`tools/marketing-render`, a world of its own `auto-<id>` like the English ones; fill each line's `scene.items`/`scene.chat` or the cards stay empty), only the voice is Carla's. Optional, only with `"hyperframes": true`: (`ad/ad.py` + `ad/scene.html`, HyperFrames 9:16): Claude Pet (the desktop pet's pixel body) talks to the viewer; mouth follows Carla's loudness, one story beat per line (`ad.beats`: `inbox`, `reply`, `organize`, `end`), small synthesised sounds. Caption word times come from the voice file (`align.py`). Setup once: `cd ~/vagent-render/hf && npm i hyperframes@0.10.2` (telemetry off). Reels without an `ad` block still use the older `marketing-render` style.
3. **Checks**: `hyperframes check` (Reels safe area, layout, contrast), then our probe (every word highlighted in step, nothing clipped or overlapping), frame count, audio, black frames. Output in `out/<id>/`: reel.mp4, cover.png, sheet.jpg (look at it), caption.txt.
4. **Approval**: `approve <id> <id>` (voiced previews only), `stage <id>` puts a built reel on city.vagent.online/marketing as waiting for approval (`stage.mjs`). The owner approves there: it takes the next free **19:00 Beirut** slot, one Arabic post a day (the English one is written by the server and posts at 13:30). Nothing publishes without that click. Silent drafts and `preview_only` reels are staged as previews that cannot be approved.

## Daily run
`queue <id>` lines a script up (it must have `hyperframes` + `ad` beats); `scripts/install-reel-queue.sh` installs two LaunchAgents: 09:00 `run-queue` (at most one reel: voice, build, stage, note) and 10:00 `watchdog` (today's Lebanese reel not on /marketing: one retry + alert). The server also checks (`functions/_watchdog.js`: English 10:00 with one rewrite, Lebanese 10:30 alert, works with the Mac off). Alerts go through a database outbox (`hq.mjs`), never git. A cut Hamsa download is fetched again from the saved link (`out/<id>/job.json`), checked with ffprobe, never re-synthesized or charged twice (`test_voice.py`). macOS asks once to let these jobs' Python read the Desktop folder. The repo is in the iCloud-synced Desktop: git there can fail now and then.

## Credits (ledger.py, `credits_ledger.json`, test: `python3 test_ledger.py`)
Cap 35 of 50 per calendar month, daily pace = remaining / days left, 1 new voiced reel per day with at most one redo per reel per week, 1.0 per run; a reel is about 0.4-0.6, so about 12-18 a month (about 22 at the highest estimate), 15 of the plan stay in reserve; reserved before each call, no auto-retry; a block sends a Telegram note. Hamsa's own renewal date and balance are not read: check the dashboard.
Key: `HAMSA_API_KEY` or `~/agent-tools/.hamsa-key` (never commit). The job's `totalCost` is recorded; first two calls matched 2 credits/min. The current key cannot read balance, projects or job lists (403).

## Preview deploy
Copy `out/site` to a temp folder named `hassan-mezher-portfolio`, `vercel link --yes --project hassan-mezher-portfolio`, `vercel deploy` (never `--prod`).
