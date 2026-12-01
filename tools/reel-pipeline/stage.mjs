// Puts a Mac-rendered reel on city.vagent.online/marketing as "waiting for approval". It never approves or publishes,
// and never touches a post that is approved, publishing, published or declined.
// usage: node stage.mjs <reel-id>      (database address: ~/agent-tools/.neon-vagent-url, never committed)
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { homedir } from 'node:os';
import { sql } from '../../functions/_lib.js';
import { lint, log, CHUNK } from '../../functions/_marketing.js';

const id = process.argv[2], here = new URL('.', import.meta.url).pathname;
if (!/^[a-z0-9-]+$/.test(id || '')) throw new Error('usage: node stage.mjs <reel-id>');
const read = (p) => JSON.parse(readFileSync(here + p, 'utf8'));
const reel = read(`reels/${id}.json`), state = read(`out/${id}/state.json`);
if (state.status !== 'preview' || state.issues.length) throw new Error(`not staged: build is ${state.status}`);
const video = readFileSync(`${here}out/${id}/reel.mp4`);
const final = state.voiced && !reel.preview_only;
const why = reel.preview_only || 'silent draft of the new script: Carla has not recorded it yet.';
const captionLines = reel.caption.split('\n');
const post = {
  id, lang: 'ar-LB', keyword: reel.keyword,
  topic: { key: id, summary: reel.topic.replace(/[^\x20-\x7e]/g, '') },
  info: { title: reel.title, summary: 'V Agent بيردّ على زباينك وبياخد الطلب أو الحجز.' },
  direction: { world: `local-${final ? '' : 'preview-'}${id}`.slice(0, 41), concept: (final ? `Claude Pet animated ad: ${reel.topic}` : why).slice(0, 200) },
  scenes: reel.lines.map((l, i) => ({ say: l.text, title: (reel.ad?.beats[i]?.title || l.scene?.title || (l.who === 'owner' ? 'صاحب المحل' : 'كارلا')).replaceAll('|', ' '), shot: l.scene?.shot || ({ ui: 'phone', end: 'cta' })[reel.ad?.beats[i]?.kind] || 'hook' })),  // dialogue shots in the queue's own words
  caption: captionLines.filter((l) => !l.startsWith('#')).join('\n').trim(),
  hashtags: captionLines.filter((l) => l.startsWith('#')).join(' ').split(/\s+/).filter(Boolean),
};
const bad = lint(post); if (bad) throw new Error('not staged: ' + bad);
if (video.length > CHUNK * 40) throw new Error('video too big');
const env = { DATABASE_URL: readFileSync(homedir() + '/agent-tools/.neon-vagent-url', 'utf8').trim() };
const [old] = await sql(env, 'SELECT status, version, post FROM marketing_posts WHERE id = $1', [id]);
if (old && !(['review', 'failed'].includes(old.status) && old.post.direction?.world.startsWith('local-'))) throw new Error(`not staged: ${id} is already ${old.status}`);
// "failed" while the video uploads: the server renderer and the Approve button both leave it alone
const [row] = old
  ? await sql(env, "UPDATE marketing_posts SET post = $2, version = version + 1, status = 'failed', video_sha = NULL, error = 'Uploading', updated_at = now() WHERE id = $1 AND version = $3 AND status = $4 RETURNING version", [id, JSON.stringify(post), old.version, old.status])
  : await sql(env, "INSERT INTO marketing_posts (id, post, status, error) VALUES ($1, $2, 'failed', 'Uploading') RETURNING version", [id, JSON.stringify(post)]);
if (!row) throw new Error('the post changed meanwhile: run again');
await sql(env, 'DELETE FROM marketing_media WHERE post_id = $1', [id]);
for (let n = 0; n * CHUNK < video.length; n++) await sql(env, 'INSERT INTO marketing_media (post_id, version, n, data) VALUES ($1, $2, $3, $4)', [id, row.version, n, video.subarray(n * CHUNK, (n + 1) * CHUNK).toString('base64')]);
const sha = createHash('sha256').update(video).digest('hex');
const [m] = await sql(env, "SELECT coalesce(sum(length(decode(data, 'base64'))), 0)::int AS b FROM marketing_media WHERE post_id = $1 AND version = $2", [id, row.version]);
if (m.b !== video.length) throw new Error('upload incomplete: run again');
await sql(env, "UPDATE marketing_posts SET status = 'review', video_sha = $3, video_size = $4, error = NULL, updated_at = now() WHERE id = $1 AND version = $2 AND status = 'failed'", [id, row.version, sha, video.length]);
await log(env, id, 'rendered', `${final ? 'voiced' : 'preview'} Mac render, staged`);
console.log(`${id} v${row.version} waiting for approval${final ? '' : ' (preview only)'}: https://city.vagent.online/marketing`);
