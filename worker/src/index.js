// Album watcher: every 30 minutes, check the shared iCloud album and tell GitHub when it has changed.
//
// It reads only the album's item count and newest item (no photos are downloaded), keeps its state in the R2
// media bucket under _state/ (the page's /_blob/ function only serves 32-hex ids, so this is never public), and
// sends a repository_dispatch "album-changed" to GitHub, which runs .github/workflows/album-sync.yml.
// Any change is sent at the next check (so new photos are live within about 30-45 minutes). The sync job is safe to
// repeat and GitHub queues runs one at a time, so a batch of uploads spread over two checks just means two short runs.
//
// Secrets (Terraform infra/worker.tf, from GitHub secrets): ALBUM_TOKEN, and optional GITHUB_DISPATCH_TOKEN.
// Never log the token or the album address.

const CK = 'https://ckdatabasews.icloud.com/database/1/com.apple.photos.cloud/production';
const Q = 'remapEnums=true&clientBuildNumber=2642Build18&clientMasteringNumber=2642Build18';
const HEADERS = { 'Content-Type': 'text/plain', Origin: 'https://photos.icloud.com', 'User-Agent': 'family-site-worker/0.1' };
const STATE_KEY = '_state/album-watch.json';

async function post(url, body) {
  const r = await fetch(url, { method: 'POST', headers: HEADERS, body: JSON.stringify(body) });
  if (!r.ok) throw new Error(`iCloud ${r.status}`);
  return r.json();
}

const eq = (fieldName, value, type) => ({ fieldName, comparator: 'EQUALS', fieldValue: { value, type } });

export function signature(count, newest, modified) {
  return `${count}:${newest}:${modified}`;
}

export async function albumStatus(token, ck = CK) {
  const res = (await post(`${ck}/public/records/resolve?${Q}`, { shortGUIDs: [{ value: token }] })).results[0];
  if (!res.anonymousPublicAccess) throw new Error(`album not public: ${res.serverErrorCode}`);
  const apa = res.anonymousPublicAccess;
  const base = apa.databasePartition.replace(/\/$/, '') + '/database/1/com.apple.photos.cloud/production/shared';
  const qs = `${Q}&publicAccessAuthToken=${encodeURIComponent(apa.token)}`;
  const zoneID = res.zoneID;
  const countQ = { recordType: 'HyperionIndexCountLookup', filterBy: [{ fieldName: 'indexCountID', comparator: 'IN',
    fieldValue: { value: ['CPLAssetByAssetDateWithoutHiddenOrDeleted'], type: 'STRING_LIST' } }] };
  const count = Number((await post(`${base}/records/query?${qs}`, { query: countQ, zoneID })).records[0].fields.itemCount.value);
  const newestQ = { recordType: 'CPLAssetAndMasterByAddedDate',
    filterBy: [eq('direction', 'DESCENDING', 'STRING'), eq('startRank', 0, 'INT64')] };
  const recs = (await post(`${base}/records/query?${qs}`, { query: newestQ, zoneID, resultsLimit: 2 })).records;
  const asset = recs.find((r) => r.recordType === 'CPLAsset');
  return { count, signature: signature(count, asset?.recordName ?? '', asset?.modified?.timestamp ?? 0) };
}

// Pure decision, so it can be tested: what to do given the last state and what we see now.
export function decide(state, sig) {
  if (!state) return { action: 'baseline', next: { seen: sig, dispatched: sig } };
  if (sig === state.dispatched) return { action: 'none', next: { ...state, seen: sig } };
  return { action: 'dispatch', next: { seen: sig, dispatched: sig } };
}

async function dispatch(env, payload) {
  const api = env.GITHUB_API || 'https://api.github.com';
  const r = await fetch(`${api}/repos/${env.GITHUB_REPO}/dispatches`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${env.GITHUB_DISPATCH_TOKEN}`, Accept: 'application/vnd.github+json',
      'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'family-site-worker/0.1', 'Content-Type': 'application/json' },
    body: JSON.stringify({ event_type: 'album-changed', client_payload: payload }),
  });
  if (r.status !== 204) throw new Error(`GitHub dispatch ${r.status}`);
}

export async function check(env, now = new Date()) {
  if (!env.ALBUM_TOKEN) throw new Error('missing secret ALBUM_TOKEN');
  const { count, signature: sig } = await albumStatus(env.ALBUM_TOKEN, env.ICLOUD_CK || CK);
  const obj = await env.MEDIA.get(STATE_KEY);
  const state = obj ? await obj.json() : null;
  const { action, next } = decide(state, sig);
  let done = action;
  // Without GITHUB_DISPATCH_TOKEN the change is NOT marked as sent, so it goes out once the token is added.
  if (action === 'dispatch') {
    if (env.GITHUB_DISPATCH_TOKEN) await dispatch(env, { count, detected_at: now.toISOString() });
    else { next.dispatched = state.dispatched; done = 'no-token'; }
  }
  await env.MEDIA.put(STATE_KEY, JSON.stringify({ ...next, count, checked_at: now.toISOString(), last_action: done }),
    { httpMetadata: { contentType: 'application/json' } });
  console.log(JSON.stringify({ action: done, count }));
  return { action: done, count };
}

export default {
  async scheduled(_event, env, ctx) {
    ctx.waitUntil(check(env));
  },
  // No public routes (workers_dev and preview URLs are off); anything that reaches it gets a 404.
  async fetch() {
    return new Response('Not found', { status: 404 });
  },
};
