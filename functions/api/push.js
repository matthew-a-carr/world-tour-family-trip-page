// New-photo notifications: the page's side of Web Push (docs/notifications.md).
//   GET    /api/push  → { key }  the public VAPID key the browser subscribes with
//   POST   /api/push  { sub, lang }   remember this browser's push subscription
//   DELETE /api/push  { endpoint }    forget it
// State lives in the private media bucket under _state/push/ (the /_blob/ function only serves 32-hex ids, so it is
// never public): vapid.json (key pair, made here on first use), subs.json (subscriptions: push address, two keys,
// language, date; no names, no IP addresses), gone.json (ids the sender found dead; removed here on the next write).
// Never log a subscription: its address is what lets someone send to that phone.
const VAPID = '_state/push/vapid.json';
const SUBS = '_state/push/subs.json';
const GONE = '_state/push/gone.json';
const MAX = 300; // a family page: anything past this is abuse
const HOSTS = /(^|\.)(fcm\.googleapis\.com|push\.apple\.com|push\.services\.mozilla\.com|notify\.windows\.com)$/;

const b64u = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const json = (body, status = 200) => new Response(JSON.stringify(body), { status,
  headers: { 'content-type': 'application/json', 'cache-control': 'no-store', 'x-robots-tag': 'noindex' } });

export async function subId(endpoint) {
  const h = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(endpoint));
  return [...new Uint8Array(h)].slice(0, 16).map((b) => b.toString(16).padStart(2, '0')).join('');
}

export function clean(body) {
  const s = body && body.sub;
  if (!s || typeof s.endpoint !== 'string' || s.endpoint.length > 600) return null;
  let u;
  try { u = new URL(s.endpoint); } catch (e) { return null; }
  if (u.protocol !== 'https:' || !HOSTS.test(u.hostname)) return null;
  const k = s.keys || {};
  if (!/^[A-Za-z0-9_-]{80,100}$/.test(k.p256dh || '') || !/^[A-Za-z0-9_-]{16,32}$/.test(k.auth || '')) return null;
  return { endpoint: s.endpoint, keys: { p256dh: k.p256dh, auth: k.auth }, lang: body.lang === 'vi' ? 'vi' : 'en' };
}

async function publicKey(env) {
  let o = await env.MEDIA.get(VAPID);
  if (!o) {
    const k = await crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, true, ['sign']);
    const pub = b64u(await crypto.subtle.exportKey('raw', k.publicKey));
    const d = (await crypto.subtle.exportKey('jwk', k.privateKey)).d;
    await env.MEDIA.put(VAPID, JSON.stringify({ public: pub, private: d }));
    o = await env.MEDIA.get(VAPID); // read back, so two first visitors end up with the same key
  }
  return (await o.json()).public;
}

// Read-change-write subs.json; R2 refuses the write if someone else changed it meanwhile, then we try again.
async function update(env, change) {
  for (let i = 0; i < 5; i++) {
    const o = await env.MEDIA.get(SUBS);
    const d = o ? await o.json() : { subs: {} };
    const before = JSON.stringify(d);
    const g = await env.MEDIA.get(GONE);
    for (const id of g ? (await g.json()).ids || [] : []) delete d.subs[id];
    const status = await change(d.subs);
    if (JSON.stringify(d) === before) return status;
    const ok = await env.MEDIA.put(SUBS, JSON.stringify(d), o ? { onlyIf: { etagMatches: o.etag } } : undefined);
    if (ok) { if (g) await env.MEDIA.delete(GONE); return status; }
  }
  return 503;
}

async function body(request) {
  const o = request.headers.get('origin');
  if (o && new URL(o).host !== new URL(request.url).host) return null; // only our own page may call this
  const t = await request.text();
  if (t.length > 2000) return null;
  try { return JSON.parse(t); } catch (e) { return null; }
}

export async function onRequestGet({ env }) {
  return json({ key: await publicKey(env) });
}

export async function onRequestPost({ request, env }) {
  const sub = clean(await body(request));
  if (!sub) return json({ ok: false }, 400);
  const id = await subId(sub.endpoint);
  const status = await update(env, (subs) => {
    const old = subs[id];
    if (old && old.lang === sub.lang && old.keys.auth === sub.keys.auth && old.keys.p256dh === sub.keys.p256dh) return 200;
    if (!old && Object.keys(subs).length >= MAX) return 429;
    subs[id] = { ...sub, at: (old && old.at) || new Date().toISOString().slice(0, 10) };
    return 200;
  });
  return json({ ok: status === 200 }, status);
}

export async function onRequestDelete({ request, env }) {
  const b = await body(request);
  if (!b || typeof b.endpoint !== 'string' || b.endpoint.length > 600) return json({ ok: false }, 400);
  const id = await subId(b.endpoint);
  const status = await update(env, (subs) => { delete subs[id]; return 200; });
  return json({ ok: status === 200 }, status);
}
