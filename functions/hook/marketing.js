import { sendAudition, sendNote, botName } from '../_telegram.js';
import { json, bad, body } from '../_lib.js';
import * as mk from '../_marketing.js';
import { tick } from '../_publish.js';
import { generate, history, sameTopic } from '../_autopilot.js';
import { english } from '../_batch.js';

// POST /hook/marketing
//  - n8n publisher: header X-VAgent-Secret, {action:"tick"}
//  - render job (GitHub Actions OIDC token): ?action=chunk (raw bytes) or {action: seed|queue|complete|fail}
// A tick that writes a reel can pass Cloudflare's 120 s wait (error 524): send a space every 15 s, then the JSON.
// A failed tick breaks the stream, so n8n still sees an error.
function keepAlive(work) {
  const text = new TextEncoder();
  let beat;
  return new Response(new ReadableStream({
    async start(c) {
      c.enqueue(text.encode(' '));
      beat = setInterval(() => c.enqueue(text.encode(' ')), 15000);
      try { c.enqueue(text.encode(JSON.stringify(await work))); c.close(); } catch (e) { c.error(e); } finally { clearInterval(beat); }
    },
    cancel() { clearInterval(beat); },
  }), { headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' } });
}

// GET: {posts: [{id, status}]} and nothing else.
export async function onRequestGet({ env }) {
  await mk.schema(env);
  return json({ posts: await mk.states(env) });
}

export async function onRequestPost({ request, env }) {
  const url = new URL(request.url);
  const secret = request.headers.get('X-VAgent-Secret') || '';
  if (env.WEBHOOK_SECRET && secret === env.WEBHOOK_SECRET) {
    const b = await body(request);
    if (!['tick', 'generate', 'check', 'daily'].includes(b.action)) return bad('Unknown action');
    await mk.schema(env);
    if (b.action === 'tick') return keepAlive(tick(env));
    if (b.action === 'daily') return keepAlive(english(env).then((result) => ({ result }), (e) => ({ result: `failed: ${e.message.slice(0, 200)}` })));
    try {
      // manual: one new idea in today's language into the render queue (never approves or publishes)
      if (b.action === 'generate') { const r = await generate(env, new Date(), null, undefined, b.pageOptional === true, ['en', 'ar-LB'].includes(b.lang) ? b.lang : ''); return r.post ? json({ id: r.post.id, title: r.post.info.title, first: r.post.scenes[0].say, keyword: r.post.keyword }) : bad(r.skipped, 409); }
      // is this draft new? checked against the whole queue and the Instagram page
      const err = mk.lint(b.post); if (err) return bad(err);
      const used = await history(env);
      return json({ duplicate: mk.repeats(b.post, used) || await sameTopic(env, b.post, used) });
    } catch (e) { return bad(e.message, 502); }
  }
  if (url.searchParams.get('action') === 'audition') { // the voice test workflow only: one clip to the owner's Telegram
    if (!(await mk.isRenderer(request, 'silma-test'))) return bad('Not allowed', 401);
    const bytes = await request.arrayBuffer();
    if (!bytes.byteLength || bytes.byteLength > 5e6) return bad('Bad clip');
    const why = await sendAudition(env, bytes, String(url.searchParams.get('note') || '').slice(0, 800));
    return why ? bad(why, 502) : json({ ok: true, bot: await botName(env) });
  }
  if (url.searchParams.get('action') === 'note') { // same workflow: one text message to the owner's Telegram
    if (!(await mk.isRenderer(request, 'silma-test'))) return bad('Not allowed', 401);
    const text = (await request.text()).trim();
    if (!text || text.length > 4000) return bad('Bad note');
    const why = await sendNote(env, text);
    return why ? bad(why, 502) : json({ ok: true, bot: await botName(env) });
  }
  if (!(await mk.isRenderer(request))) return bad('Not allowed', 401);
  await mk.schema(env);
  const q = url.searchParams;
  if (q.get('action') === 'chunk') {
    const err = await mk.putChunk(env, q.get('id'), Number(q.get('version')), Number(q.get('n')), new Uint8Array(await request.arrayBuffer()));
    return err ? bad(err, 409) : json({ ok: true });
  }
  const b = await body(request);
  if (b.action === 'seed') { const posts = Array.isArray(b.posts) ? b.posts.slice(0, 1000) : [];
    await mk.retire(env, b.retire); await mk.seed(env, posts); await mk.relook(env, b.look, posts); return json({ ok: true, sync: 3 }); }
  if (b.action === 'queue') return json({ posts: await mk.queue(env), chunk: mk.CHUNK });
  if (b.action === 'complete') { const err = await mk.complete(env, b.id, b.version, String(b.sha), b.size); return err ? bad(err, 409) : json({ ok: true }); }
  if (b.action === 'fail') { await mk.renderFailed(env, b.id, b.version, b.why); return json({ ok: true }); }
  return bad('Unknown action');
}
