// The "Generate Today's Reels" button: the owner asks here, the Mac (tools/reel-pipeline `batch`, every 10 minutes) claims
// it, asks the server for the English reel and builds the Lebanese one. Both only wait for approval.
import { sql } from './_lib.js';
import { setting, setSetting } from './_marketing.js';
import { clock, cutoff, generate } from './_autopilot.js';
import { staged, retryEnglish } from './_watchdog.js';
import { AR, SLOT } from './_lang.js';

const STALE = 36e5; // a request or run older than an hour may be started again
export const read = async (env) => JSON.parse((await setting(env, 'batch')) || 'null');
const save = (env, v) => setSetting(env, 'batch', JSON.stringify(v));
export const active = (v, now = Date.now()) => !!v && v.state !== 'done' && now - Date.parse(v.at) < STALE;

export async function request(env, who, now = new Date()) {
  if (active(await read(env), now.getTime())) return 'Already started: wait for it to finish';
  await save(env, { state: 'requested', at: now.toISOString(), by: who });
  return '';
}
export async function claim(env) {
  const v = await read(env);
  if (v?.state !== 'requested' || !active(v)) return false;
  const [row] = await sql(env, "UPDATE marketing_settings SET v = $2 WHERE k = 'batch' AND v = $1 RETURNING k", [JSON.stringify(v), JSON.stringify({ ...v, state: 'running' })]);
  return !!row;
}
export const finish = async (env, result) => save(env, { ...(await read(env)), state: 'done', result: result.slice(0, 700), ended: new Date().toISOString() });

export async function english(env, now = new Date()) {
  const c = clock(now);
  if (await staged(env, c.date, 'en')) return 'already ready or approved for today.';
  if (c.time < cutoff(c.date)) return retryEnglish(env, now, c.date);
  const [open] = await sql(env, "SELECT 1 FROM marketing_posts WHERE coalesce(post->>'lang', 'en') = 'en' AND status IN ('rendering', 'review') AND (created_at AT TIME ZONE 'Asia/Beirut')::date = $1::date", [c.date]);
  if (open) return 'one made today is already waiting.';
  const r = await generate(env, now, null, undefined, true, 'en');
  return r.post ? `a new one (${r.post.id}) is rendering; it takes the next 13:30 slot.` : `skipped: ${r.skipped}.`;
}

export async function arabic(env, now = new Date()) {
  const c = clock(now);
  if (await staged(env, c.date, AR)) return 'already ready or approved for today.';
  if (c.time < SLOT[AR]) return 'before 19:00 cutoff; the Mac will pick it up.';
  return 'past 19:00 cutoff; too late for today.';
}
