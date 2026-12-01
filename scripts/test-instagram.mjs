// Mocked Meta + Neon: which host each token kind uses, account resolution, Reel publishing, error wording.
import assert from 'node:assert';
const R = new URL('../functions/', import.meta.url).href;
const ig = await import(R + '_instagram.js'), pub = await import(R + '_publish.js'), { digest } = await import(R + '_marketing.js');
const env = { SESSION_SECRET: 's', DATABASE_URL: 'postgres://u:p@h.example/db', ENC_KEY: Buffer.alloc(32, 1).toString('base64') };
const settings = {}, calls = [], sent = []; let notDue = false, row, pages, telegramDown = false;
const ID = '17841460984287876', reply = (j, status = 200) => new Response(JSON.stringify(j), { status });
const queries = [], metaLog = [];
globalThis.fetch = async (url, o = {}) => {
  const u = new URL(url);
  if (u.host === 'api.example') {
    const { query: q, params: p = [] } = JSON.parse(o.body); let rows = []; queries.push(q);
    if (/NOT EXISTS \(SELECT 1 FROM marketing_settings/.test(q)) rows = row?.status === 'review' && row.video_sha && !(`tg_review:${row.id}` in settings) ? [row] : [];
    else if (/ON CONFLICT \(k\) DO NOTHING/.test(q)) { if (!(p[0] in settings)) { settings[p[0]] = p[1]; rows = [{}]; } }
    else if (/DELETE FROM marketing_settings WHERE k = \$1/.test(q)) delete settings[p[0]];
    else if (/FROM marketing_settings/.test(q)) rows = p[0] in settings ? [{ v: settings[p[0]] }] : [];
    else if (/INTO marketing_settings/.test(q) && !/ WHERE /.test(q)) settings[p[0]] = p[1];
    else if (/jsonb_set\(pub, ARRAY/.test(q)) row.pub[p[1]] = JSON.parse(p[2]);
    else if (/'\{instagram,state\}'/.test(q)) { row.pub.instagram.state = 'publishing'; rows = [row]; }
    else if (/SET status = 'failed'/.test(q)) row.status = 'failed';
    else if (/INTO marketing_events/.test(q) && p[1] === 'instagram_meta_error') metaLog.push(p[2]);
    else if (/SET status = 'publishing'/.test(q)) { row.status = 'publishing'; rows = [row]; }
    else if (/SET status = 'published'/.test(q)) { if (row.status === 'publishing') rows = [row]; row.status = 'published'; row.video_sha = null; }
    else if (/ON CONFLICT \(k\) DO UPDATE SET v = \$2 WHERE/.test(q)) { if (settings[p[0]] !== p[1]) { settings[p[0]] = p[1]; rows = [{}]; } }
    else if (/video_sha IS NOT NULL AND \(\(status = 'scheduled'/.test(q)) rows = row.video_sha && ['scheduled', 'review'].includes(row.status) ? [row] : [];
    else if (/SET dry_run_at/.test(q)) rows = [row];
    else if (/WHERE id = \$1 AND version = \$2 AND status = 'scheduled'$/.test(q)) rows = row.status === 'scheduled' ? [row] : [];
    else if (/status = 'publishing'/.test(q)) rows = row?.status === 'publishing' ? [row] : [];
    else if (/slot <= now/.test(q)) rows = row?.status === 'scheduled' && !notDue ? [row] : [];
    return reply({ rows });
  }
  if (u.host === 'api.telegram.org') { if (telegramDown) throw new TypeError('down ' + url); sent.push(JSON.parse(o.body).text); return reply({ ok: true }); }
  const q = o.body || u.searchParams, path = u.pathname.replace('/v23.0/', ''), fields = q.get('fields') || '';
  calls.push({ host: u.host, path, method: o.method || 'GET', type: q.get('media_type') });
  const fb = u.host === 'graph.facebook.com';
  if (q.get('access_token').startsWith('EAA') !== fb) return reply({ error: { code: 190, message: 'Invalid OAuth access token - Cannot parse access token' } }, 400);
  if (path === 'me') return reply(fb ? { id: '1' } : { user_id: '555', username: 'iguser', account_type: 'BUSINESS' });
  if (path === 'me/accounts') return reply({ data: pages });
  if (path === 'debug_token') return reply({ data: { expires_at: 0 } });
  if (path === ID) return reply({ id: ID, username: 'v_agent961' });
  if (path.endsWith('content_publishing_limit')) return reply({ data: [{ quota_usage: 0 }] });
  if (path.endsWith('/media')) return reply({ id: 'C1' });
  if (path === 'C1') return reply({ status_code: 'FINISHED' });
  if (path.endsWith('/media_publish')) return publishDown ? reply({ error: { code: 1, error_subcode: 2207085, fbtrace_id: 'TRACE1', message: 'An internal server error occurred.' } }, 400) : reply({ id: 'M1' });
  return reply({ error: { code: 100, message: 'unknown ' + path } }, 400);
};
let publishDown = false;
const TUE = new Date('2026-12-01T03:00:00Z'); // 05:00 Beirut: an active day, before the autopilot starts
const post = { caption: 'Hi', hashtags: [] };
const fresh = async () => { row = { id: 'p', post, version: 1, status: 'scheduled', slot: new Date().toISOString(), pub: {}, video_sha: 'x' }; row.approved_hash = await digest(row); };
for (const [tok, host, id] of [['EAAtest', 'graph.facebook.com', ID], ['IGtest', 'graph.instagram.com', '555']]) {
  pages = [{ instagram_business_account: { id: '9', username: 'other' } }, { instagram_business_account: { id: ID, username: 'v_agent961' } }];
  calls.length = 0; await pub.connectInstagram(env, tok, '', 'o');
  assert.equal((await ig.user(env)).id, id); assert.equal((await ig.check(env)).ok, true);
  // Dry Run is on after connecting: nothing is sent
  await fresh(); const n = calls.length; assert.equal((await pub.tick(env, TUE)).posts[0].result, 'dry_run'); assert.equal(calls.length, n); assert.equal(row.video_sha, 'x');
  await pub.setDryRun(env, false, 'PUBLISH', 'o'); await fresh(); await pub.tick(env, TUE); await pub.tick(env, TUE);
  assert.equal(row.status, 'published'); assert.equal(row.video_sha, null);
  assert.ok(calls.every((c) => c.host === host)); assert.ok(calls.some((c) => c.path === `${id}/media` && c.type === 'REELS')); assert.ok(calls.some((c) => c.path === `${id}/media_publish`));
}
// Publish now: Dry Run only simulates; live needs the confirmation and publishes exactly once
await pub.setDryRun(env, true, '', 'o'); await fresh(); const before = calls.length, slot = row.slot;
assert.match((await pub.publishNow(env, 'p', 1, 'PUBLISH', 'o')).notice, /Dry run/);
assert.equal(calls.length, before); assert.equal(row.status, 'scheduled'); assert.equal(row.slot, slot); assert.equal(row.video_sha, 'x'); assert.equal(row.pub.instagram.state, 'dry_run');
await pub.setDryRun(env, false, 'PUBLISH', 'o');
assert.match((await pub.publishNow(env, 'p', 1, '', 'o')).error, /confirm/); assert.equal(calls.length, before);
assert.match((await pub.publishNow(env, 'p', 1, 'PUBLISH', 'o')).notice, /started/); await pub.tick(env, TUE);
assert.equal(row.status, 'published'); assert.equal(row.video_sha, null); assert.ok((await pub.publishNow(env, 'p', 1, 'PUBLISH', 'o')).error);
assert.equal(calls.slice(before).filter((c) => c.path.endsWith('/media_publish')).length, 1);
// a refused media_publish keeps Meta's ids, and the next try creates a new container
publishDown = true; await fresh(); const f0 = calls.length;
await pub.publishNow(env, 'p', 1, 'PUBLISH', 'o'); await pub.tick(env, TUE); assert.equal(row.status, 'failed'); assert.match(metaLog[0], /"error_subcode":2207085,"fbtrace_id":"TRACE1"/);
await assert.rejects(ig.graph('EAAx', ID + '/media_publish', {}, 'POST'), (e) => /not a video problem/.test(e.message) && e.meta.code === 1 && /"fbtrace_id":"TRACE1"/.test(e.meta.raw) && e.meta.error_subcode === 2207085 && e.meta.fbtrace_id === 'TRACE1');
assert.equal(calls.slice(f0).filter((c) => c.path === 'C1').length, 2); // the FINISHED poll, then the re-check after the refusal
publishDown = false; Object.assign(row, { status: 'scheduled', pub: {} });
await pub.publishNow(env, 'p', 1, 'PUBLISH', 'o'); assert.equal(calls.slice(f0).filter((c) => c.path.endsWith('/media')).length, 2);
await pub.tick(env, TUE); assert.equal(row.status, 'published');
pages = []; await ig.connect(env, ' EAAdirect\n', '', 'o'); assert.equal((await ig.user(env)).id, ID); assert.equal(settings.ig_expires, 'never');
await assert.rejects(ig.connect(env, 'abc', '', 'o'), /EAA/);
await assert.rejects(ig.graph('IGx', 'me', {}, 'GET', 'https://graph.facebook.com/v23.0'), /graph\.facebook\.com could not read/);
// Telegram reminder: 16:00-19:00 Beirut before publishing, once per video, retried after a failure, nothing after publishing
const at = (h) => new Date(`2026-12-01T${h}:00+02:00`);
const today = async (extra) => { await fresh(); notDue = true; Object.assign(row, { slot: at('19:00').toISOString() }, extra); delete settings.tg_reminded; settings['tg_review:p'] = settings['tg_review:r2'] = 'sent'; sent.length = 0; };
await today(); await pub.tick(env, at('16:00')); assert.equal(sent.length, 0); // not configured
Object.assign(env, { TELEGRAM_BOT_TOKEN: 't', TELEGRAM_CHAT_ID: '1' });
await pub.setDryRun(env, true, '', 'o'); await today(); await pub.tick(env, at('16:00')); assert.equal(sent.length, 0);
// only the exact value "on" enables Dry Run messages, and a silent tick does not use up the day's reminder
for (const v of ['', 'off', 'false', '0']) { env.TELEGRAM_NOTIFY_DRY_RUN = v; await pub.tick(env, at('16:00')); }
assert.equal(sent.length, 0); assert.equal(settings.tg_reminded, undefined);
delete env.TELEGRAM_NOTIFY_DRY_RUN; await pub.setDryRun(env, false, 'PUBLISH', 'o'); await pub.tick(env, at('16:05')); assert.equal(sent.length, 1); assert.match(sent[0], /LIVE/);
await pub.setDryRun(env, true, '', 'o'); await today();
env.TELEGRAM_NOTIFY_DRY_RUN = 'on'; await pub.tick(env, at('15:55')); await pub.tick(env, at('19:00')); assert.equal(sent.length, 0);
await pub.tick(env, at('16:00')); await pub.tick(env, at('16:05')); assert.equal(sent.length, 1); assert.match(sent[0], /DRY RUN/);
await pub.setDryRun(env, false, 'PUBLISH', 'o'); await today(); telegramDown = true; await pub.tick(env, at('16:00')); assert.equal(sent.length, 0); assert.equal(row.status, 'scheduled');
telegramDown = false; await pub.tick(env, at('16:05')); await pub.tick(env, at('16:10')); assert.equal(sent.length, 1);
assert.match(sent[0], /LIVE[\s\S]*TikTok before 19:00[\s\S]*Hi[\s\S]*\/marketing$/);
await today({ status: 'review', slot: null }); await pub.tick(env, at('16:00')); assert.match(sent[0], /not approved yet/);
await today(); notDue = false; await pub.publishNow(env, 'p', 1, 'PUBLISH', 'o'); await pub.tick(env, TUE); assert.equal(row.status, 'published'); assert.equal(row.video_sha, null); assert.equal(sent.length, 1); assert.match(sent[0], /Published/);
// the confirmation after a real publish: once, with the language; none in Dry Run
await pub.setDryRun(env, false, 'PUBLISH', 'o'); await today({ post: { ...post, lang: 'ar-LB' } }); row.approved_hash = await digest(row); notDue = false;
await pub.tick(env, at('19:00')); await pub.tick(env, at('19:05')); await pub.tick(env, at('19:10'));
assert.equal(row.status, 'published'); assert.equal(sent.length, 1); assert.match(sent[0], /Published on Instagram[\s\S]*Lebanese Arabic/);
assert.ok(!queries.some((q) => q.includes('${')), 'a query still holds an unfilled template');
// waiting-for-approval alert: live only, once per post id, retried after a failure, again for a replacement
const waiting = async (id) => { await today({ id, status: 'review', slot: null, post: { ...post, lang: 'ar-LB', keyword: 'KEY', info: { title: 'Night replies' } } }); delete settings[`tg_review:${id}`]; };
await pub.setDryRun(env, true, '', 'o'); await waiting('p'); await pub.tick(env, at('08:00')); assert.equal(sent.length, 0); assert.equal(settings['tg_review:p'], undefined);
env.TELEGRAM_NOTIFY_DRY_RUN = 'on'; await pub.tick(env, at('08:00')); assert.equal(sent.length, 0); delete env.TELEGRAM_NOTIFY_DRY_RUN;
await pub.setDryRun(env, false, 'PUBLISH', 'o'); telegramDown = true; await pub.tick(env, at('08:00')); assert.equal(settings['tg_review:p'], undefined);
telegramDown = false; for (const t of ['08:05', '08:10', '08:15']) await pub.tick(env, at(t));
assert.equal(sent.length, 1); assert.match(sent[0], /waiting for your approval[\s\S]*Night replies \(p\)[\s\S]*Lebanese Arabic[\s\S]*KEY[\s\S]*https:\/\/city\.vagent\.online\/marketing$/);
row.video_sha = 'rendered-again'; await pub.tick(env, at('08:20')); assert.equal(sent.length, 1);
await waiting('r2'); await pub.tick(env, at('11:00')); await pub.tick(env, at('11:05')); assert.equal(sent.length, 1); assert.match(sent[0], /\(r2\)/);
console.log('instagram ok');
