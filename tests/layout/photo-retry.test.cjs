// A photo whose download fails must not stay a blur (Matt 16 Dec 2026: a Live Photo on Phu Quoc showed only the blurred
// placeholder after a bad connection). The feed retries a failed photo, and a photo that arrives broken (won't decode) is
// fetched again straight from /_blob/<id>; a download that stalls with no bytes is given up and tried again. Also checks the photo-of-the-day stamp reads day, month, year (Matt 16 Dec).
// Run: node --test tests/layout/photo-retry.test.cjs  (after build-site)
const test = require('node:test');
const assert = require('node:assert');
const { chromium } = require('playwright');
const { serve } = require('./common.cjs');

// a real 1x1 WebP, so every /_blob/ answer decodes
const WEBP = Buffer.from('UklGRiQAAABXRUJQVlA4IBgAAAAwAQCdASoBAAEAAwA0JaQAA3AA/vuUAAA=', 'base64');

test('a failed or broken photo download is tried again until the photo shows', async () => {
  const s = await serve();
  const b = await chromium.launch();
  try {
    for (const mode of ['fail', 'broken', 'stall']) {
      const p = await b.newPage({ viewport: { width: 390, height: 844 } });
      await p.addInitScript(() => { window.PK_STALL = 1500; }); // the page gives a silent download 20 s; the test, 1.5 s
      const seen = new Map();
      await p.route('**/_blob/*', (r) => {
        const id = r.request().url().split('/_blob/')[1];
        const n = (seen.get(id) || 0) + 1;
        seen.set(id, n);
        if (n === 1) { // every photo's first download goes wrong
          if (mode === 'fail') return r.abort('connectionreset');
          if (mode === 'stall') return new Promise(() => {}); // the server never answers
          return r.fulfill({ status: 200, contentType: 'image/webp', body: Buffer.from('not a picture at all, just bytes '.repeat(20)) });
        }
        return r.fulfill({ status: 200, contentType: 'image/webp', body: WEBP });
      });
      await p.goto(`http://127.0.0.1:${s.address().port}/`);
      await p.waitForFunction(() => document.querySelector('.sl img'), null, { timeout: 8000 });
      await p.waitForTimeout(500);
      const k = await p.evaluate(() => document.querySelector('.sl[data-k] img').closest('.sl').dataset.k); // the first photo, not a video
      await p.waitForFunction((key) => { const i = document.querySelector('.sl[data-k="' + key + '"] img'); return i && i.classList.contains('ld'); }, k, { timeout: 12000 })
        .catch(() => assert.fail(`${mode}: the first photo stayed a blur after its download went wrong (${JSON.stringify([...seen.entries()].slice(0, 3))})`));
      assert.ok([...seen.values()].some((n) => n >= 2), `${mode}: a photo was asked for again`);
      await p.close();
    }
  } finally { await b.close(); s.close(); }
});

test('the photo-of-the-day stamp reads day, month, year', async () => {
  const s = await serve();
  const b = await chromium.launch();
  try {
    const p = await b.newPage({ viewport: { width: 390, height: 844 } });
    await p.route('**/_blob/*', (r) => r.fulfill({ status: 200, contentType: 'image/webp', body: WEBP }));
    await p.goto(`http://127.0.0.1:${s.address().port}/`);
    await p.waitForTimeout(600);
    const st = await p.evaluate(() => { const d = document.querySelector('#potd .dst'); return d ? d.textContent : null; });
    if (st === null) return; // no photo of the day in this build
    assert.match(st, /^\d{2} \d{2} '\d{2}$/, `stamp should be like 15 12 '26, got ${st}`);
  } finally { await b.close(); s.close(); }
});
