// node scripts/test-watchdog.mjs: morning check alerts once per language, sends through the outbox, quiet outside its hours.
import assert from 'node:assert';
const settings = new Map(), sent = [];
let ready = false;
globalThis.fetch = async (url, o) => {
  if (String(url).includes('api.telegram.org')) { sent.push(JSON.parse(o.body).text); return { ok: true }; }
  const { query: q, params: p } = JSON.parse(o.body); let rows = [];
  if (q.includes('AS ok')) rows = [{ ok: ready }];
  else if (q.includes("status = 'rendering'") && q.startsWith('SELECT 1')) rows = [{}]; // English still rendering: nothing is written
  else if (q.startsWith('INSERT INTO marketing_settings')) { if (!settings.has(p[0])) { settings.set(p[0], p[1]); rows = [{ k: p[0] }]; } }
  else if (q.startsWith('SELECT k FROM')) rows = [...settings.keys()].filter((k) => k.startsWith('outbox:')).map((k) => ({ k }));
  else if (q.startsWith('DELETE FROM marketing_settings WHERE k = $1')) { rows = [{ v: settings.get(p[0]) }]; settings.delete(p[0]); }
  return { ok: true, json: async () => ({ rows }) };
};
const { watchdog } = await import('../functions/_watchdog.js');
const env = { DATABASE_URL: 'postgres://u:p@ep.x.neon.tech/db', TELEGRAM_BOT_TOKEN: 't', TELEGRAM_CHAT_ID: '1' };
const at = (t) => watchdog(env, new Date(`2026-12-03T${t}:00+02:00`));
await at('09:55'); assert.equal(sent.length, 0);
await at('10:05'); assert.equal(sent.length, 1); assert.match(sent[0], /English reel for 13:30.*\n.*still rendering/);
await at('10:35'); await at('10:40'); assert.equal(sent.length, 2); assert.match(sent[1], /Lebanese Arabic reel for 19:00/);
settings.clear(); ready = true; await at('11:00'); ready = false; await at('19:30'); assert.equal(sent.length, 2);
console.log('watchdog ok');
