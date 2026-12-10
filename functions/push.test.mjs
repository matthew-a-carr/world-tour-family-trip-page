// node --test functions/push.test.mjs : the subscription endpoint against a pretend R2 bucket.
import test from 'node:test';
import assert from 'node:assert';
import { onRequestGet, onRequestPost, onRequestDelete, clean } from './api/push.js';

function bucket() {
  const m = new Map(); let n = 0;
  return { m,
    async get(k) { const v = m.get(k); return v ? { etag: v.etag, json: async () => JSON.parse(v.body) } : null; },
    async put(k, body, o) { const v = m.get(k); if (o && o.onlyIf && (!v || v.etag !== o.onlyIf.etagMatches)) return null; m.set(k, { body, etag: 'e' + ++n }); return {}; },
    async delete(k) { m.delete(k); } };
}
const sub = (host = 'fcm.googleapis.com', n = 1) => ({ endpoint: `https://${host}/fcm/send/abc${n}`, keys: { p256dh: 'B'.repeat(87), auth: 'a'.repeat(22) } });
const req = (method, body, origin = 'https://x.example') => new Request('https://x.example/api/push', { method, headers: { origin }, body: JSON.stringify(body) });
const subs = (env) => JSON.parse(env.MEDIA.m.get('_state/push/subs.json').body).subs;

test('key is made once and stays the same', async () => {
  const env = { MEDIA: bucket() };
  const a = (await (await onRequestGet({ env })).json()).key;
  const b = (await (await onRequestGet({ env })).json()).key;
  assert.equal(a, b);
  assert.match(a, /^[A-Za-z0-9_-]{87}$/); // 65-byte P-256 point
  assert.match(JSON.parse(env.MEDIA.m.get('_state/push/vapid.json').body).private, /^[A-Za-z0-9_-]{43}$/);
});

test('subscribe, change language, unsubscribe', async () => {
  const env = { MEDIA: bucket() };
  assert.equal((await onRequestPost({ env, request: req('POST', { sub: sub(), lang: 'vi' }) })).status, 200);
  assert.equal(Object.values(subs(env))[0].lang, 'vi');
  await onRequestPost({ env, request: req('POST', { sub: sub(), lang: 'en' }) });
  assert.deepEqual(Object.values(subs(env)).map((s) => s.lang), ['en']);
  await onRequestDelete({ env, request: req('DELETE', { endpoint: sub().endpoint }) });
  assert.deepEqual(subs(env), {});
});

test('only real push services, only from our own page', async () => {
  const env = { MEDIA: bucket() };
  assert.equal(clean({ sub: sub('evil.example') }), null);
  assert.equal(clean({ sub: { ...sub(), endpoint: 'http://fcm.googleapis.com/x' } }), null);
  assert.ok(clean({ sub: sub('web.push.apple.com') }));
  assert.equal((await onRequestPost({ env, request: req('POST', { sub: sub() }, 'https://other.example') })).status, 400);
  assert.equal(env.MEDIA.m.has('_state/push/subs.json'), false);
});

test('subscriptions the sender found dead are dropped on the next write', async () => {
  const env = { MEDIA: bucket() };
  await onRequestPost({ env, request: req('POST', { sub: sub('fcm.googleapis.com', 1) }) });
  const dead = Object.keys(subs(env))[0];
  await env.MEDIA.put('_state/push/gone.json', JSON.stringify({ ids: [dead] }));
  await onRequestPost({ env, request: req('POST', { sub: sub('fcm.googleapis.com', 2) }) });
  assert.equal(Object.keys(subs(env)).length, 1);
  assert.equal(subs(env)[dead], undefined);
  assert.equal(env.MEDIA.m.has('_state/push/gone.json'), false);
});
