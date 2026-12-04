// Morning check of today's two reels: English from 10:00 Beirut (13:30 slot), Lebanese from 10:30 (19:00 slot; the Mac
// retries it at 10:00, this is the backstop when the Mac is off). One check per language per day, one English retry.
// Alerts go through the outbox, so a failed Telegram send is tried again on the next tick.
import { sql } from './_lib.js';
import { log } from './_marketing.js';
import { clock, generate } from './_autopilot.js';
import { AR, SLOT, TWO_A_DAY, LANG_NAME } from './_lang.js';
import { queueNote, flushOutbox } from './_telegram.js';

export const FROM = { en: '10:00', [AR]: '10:30' };
// staged for `date`: waiting for approval with a video (written or uploaded that day), or approved/published in its slot
export const staged = async (env, date, lang) => (await sql(env, `SELECT EXISTS (SELECT 1 FROM marketing_posts WHERE coalesce(post->>'lang', 'en') = $2 AND (
  ((slot AT TIME ZONE 'Asia/Beirut')::date = $1::date AND status IN ('scheduled', 'publishing', 'published'))
  OR (status = 'review' AND video_sha IS NOT NULL AND (auto_day = $1::date
    OR (post->'direction'->>'world' LIKE 'local-%' AND post->'direction'->>'world' NOT LIKE 'local-preview-%' AND (updated_at AT TIME ZONE 'Asia/Beirut')::date = $1::date))))) AS ok`, [date, lang]))[0]?.ok === true;

export async function retryEnglish(env, now, date) {
  const [busy] = await sql(env, "SELECT 1 FROM marketing_posts WHERE auto_day = $1::date AND coalesce(post->>'lang', 'en') = 'en' AND status = 'rendering'", [date]);
  if (busy) return 'It is written but still rendering; the render job keeps trying.';
  // a failed writer keeps its lock for 15 minutes: free only that one, never a writer still at work
  await sql(env, "DELETE FROM marketing_settings s WHERE s.k = 'autopilot_lock' AND EXISTS (SELECT 1 FROM marketing_events e WHERE e.event = 'autopilot_failed' AND e.at >= s.v::timestamptz)");
  try {
    const r = await generate(env, now, date);
    return r.post ? `Retried: a new one (${r.post.id}) is rendering now.` : `Retry skipped: ${r.skipped}.`;
  } catch (e) { return `Retry failed: ${e.message.slice(0, 200)}`; }
}

export async function watchdog(env, now = new Date()) {
  try {
    const c = clock(now);
    for (const lang of c.date >= TWO_A_DAY ? ['en', AR] : []) {
      if (c.time < FROM[lang] || c.time >= SLOT[lang] || await staged(env, c.date, lang)) continue;
      if (!(await sql(env, 'INSERT INTO marketing_settings (k, v) VALUES ($1, $2) ON CONFLICT (k) DO NOTHING RETURNING k', [`watchdog:${lang}:${c.date}`, c.time])).length) continue;
      const what = lang === AR ? 'The Mac has not staged it: check that the Mac is awake and ~/Library/Logs/vagent/reel-queue.log.' : await retryEnglish(env, now, c.date);
      await queueNote(env, `⚠️ ${LANG_NAME[lang]} reel for ${SLOT[lang]} today is not ready (checked ${c.time} Beirut).\n${what}\nhttps://city.vagent.online/marketing`);
      await log(env, '-', 'watchdog_missing', `${lang} ${what}`);
    }
  } catch (e) { await log(env, '-', 'watchdog_failed', e.message).catch(() => {}); }
  await flushOutbox(env);
}
