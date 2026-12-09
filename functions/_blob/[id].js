// Serves one photo/video from R2 at /_blob/<id>, the same URL the artifact uses,
// so the page built by family-map/build.py runs here unchanged.
// Objects are immutable (a new photo gets a new id), so they cache for a year.
// Supports Range requests, so iOS can stream videos instead of downloading them whole.
const ID = /^[0-9a-f]{32}$/;

export async function onRequestGet({ params, request, env }) {
  const id = String(params.id || '');
  if (!ID.test(id)) return new Response('Not found', { status: 404 });

  const obj = await env.MEDIA.get(id, { range: request.headers, onlyIf: request.headers });
  if (obj === null) return new Response('Not found', { status: 404 });

  const headers = new Headers();
  obj.writeHttpMetadata(headers);
  headers.set('etag', obj.httpEtag);
  headers.set('accept-ranges', 'bytes');
  headers.set('cache-control', 'public, max-age=31536000, immutable');
  headers.set('x-robots-tag', 'noindex');

  if (!('body' in obj)) return new Response(null, { status: 304, headers }); // onlyIf matched (If-None-Match)

  const range = obj.range;
  if (range && request.headers.has('range')) {
    const start = range.offset ?? (obj.size - range.suffix);
    const len = range.length ?? (obj.size - start);
    headers.set('content-range', `bytes ${start}-${start + len - 1}/${obj.size}`);
    headers.set('content-length', String(len));
    return new Response(obj.body, { status: 206, headers });
  }
  headers.set('content-length', String(obj.size));
  return new Response(obj.body, { headers });
}

export const onRequestHead = onRequestGet;
