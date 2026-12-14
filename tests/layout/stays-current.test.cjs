// The page keeps itself current (Matt, 14 Dec 2026: the installed Chrome app didn't always show new photos).
// An installed app resumes the page it already had instead of reloading it, so the page checks v.json when it comes
// back into view and reloads when a newer build is live.
//  1. v.json is built and matches the version inside the page.
//  2. Same version: no reload. Newer version: reloads when the app comes back (focus, or back from the bfcache).
//  3. Never while the full-screen viewer is open: it waits, then reloads once the viewer closes.
// Run: node --test tests/layout/stays-current.test.cjs  (after build-site)
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');
const { ROOT, serve } = require('./common.cjs');

const V = JSON.parse(fs.readFileSync(path.join(ROOT, 'v.json'), 'utf8')).v;

async function open(b, srv, live) {
  const ctx = await b.newContext({ viewport: { width: 390, height: 844 } });
  const p = await ctx.newPage();
  p.errs = [];
  p.on('pageerror', (e) => p.errs.push(e.message));
  p.hits = 0;
  await p.route('**/v.json*', (r) => { p.hits++; r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ v: live() }) }); });
  await p.route('**/_blob/**', (r) => r.fulfill({ status: 404 }));
  await p.goto(`http://localhost:${srv.address().port}/`, { waitUntil: 'load' });
  await p.evaluate(() => { window.__same = 1; });
  return p;
}
const same = (p) => p.evaluate(() => window.__same === 1);

test('v.json matches the page', () => {
  const html = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');
  assert.match(V, /^[0-9a-f]{12}$/);
  assert.ok(html.includes(`"ver":"${V}"`), 'page carries the same version as v.json');
});

test('reloads only when a newer build is live, never under the viewer', async () => {
  const srv = await serve();
  const b = await chromium.launch();
  try {
    // same build: checked, no reload
    let p = await open(b, srv, () => V);
    await p.evaluate(() => dispatchEvent(new Event('focus')));
    await p.waitForTimeout(500);
    assert.ok(p.hits >= 1, 'checked v.json on focus');
    assert.ok(await same(p), 'no reload when nothing changed');
    assert.deepStrictEqual(p.errs, []);

    // newer build: comes back from the bfcache -> reloads
    let live = V;
    p = await open(b, srv, () => live);
    live = 'ffffffffffff';
    await Promise.all([
      p.waitForEvent('load', { timeout: 5000 }),
      p.evaluate(() => dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }))),
    ]);
    assert.ok(!(await same(p)), 'reloaded for a newer build');

    // left open in the background, then switched back to (Matt 14 Dec: "even if the app hasn't been closed?")
    live = V;
    p = await open(b, srv, () => live);
    await p.evaluate(() => {
      window.__vs = 'hidden';
      Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => window.__vs });
      document.dispatchEvent(new Event('visibilitychange'));
    });
    live = 'dddddddddddd'; // a new build goes live while the app sits in the background
    await p.waitForTimeout(300);
    assert.ok(await same(p), 'no reload while hidden');
    await Promise.all([
      p.waitForEvent('load', { timeout: 5000 }),
      p.evaluate(() => { window.__vs = 'visible'; document.dispatchEvent(new Event('visibilitychange')); }),
    ]);
    assert.ok(!(await same(p)), 'reloaded when switched back to');

    // viewer open: waits, then reloads once it closes
    live = V;
    p = await open(b, srv, () => live);
    live = 'eeeeeeeeeeee';
    await p.evaluate(() => document.getElementById('vw').classList.add('on'));
    await p.evaluate(() => dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true })));
    await p.waitForTimeout(1500);
    assert.ok(await same(p), 'no reload while the viewer is open');
    await Promise.all([
      p.waitForEvent('load', { timeout: 9000 }),
      p.evaluate(() => document.getElementById('vw').classList.remove('on')),
    ]);
    assert.ok(!(await same(p)), 'reloaded after the viewer closed');
  } finally {
    await b.close();
    srv.close();
  }
});
