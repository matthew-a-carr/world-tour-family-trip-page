// Feed doodles that cross the timeline line must draw above it, and the page must never be wider than the screen (a wider
// page pans sideways under a swipe that misses the photos, most of all in the home-screen app).
// Run: node --test tests/layout/feed-layers.test.cjs  (after build-site)
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const { ROOT, NAMED, serve } = require('./common.cjs');

function measure() {
  const out = [];
  for (const d of document.querySelectorAll('#story .dd')) {
    const cs = getComputedStyle(d);
    if (cs.display === 'none') continue;
    const li = d.closest('#story>li');
    const lc = getComputedStyle(li);
    if (lc.borderLeftStyle === 'none' || lc.borderLeftColor === 'rgba(0, 0, 0, 0)') continue;
    const lr = li.getBoundingClientRect(), r = d.getBoundingClientRect();
    const x0 = lr.left, x1 = x0 + parseFloat(lc.borderLeftWidth);
    const crosses = r.left < x1 && r.right > x0 && r.bottom > lr.top && r.top < lr.bottom;
    if (crosses && (cs.zIndex === 'auto' || +cs.zIndex < 0)) out.push(`${d.dataset.k} (${d.className}) z ${cs.zIndex}`);
  }
  const H = document.documentElement;
  return { under: out, sw: H.scrollWidth, cw: H.clientWidth };
}

test('feed doodles draw over the timeline line and the page never pans sideways', { timeout: 600000 }, async () => {
  assert.ok(fs.existsSync(path.join(ROOT, 'index.html')), 'run uv run build-site first');
  const srv = await serve();
  const base = `http://127.0.0.1:${srv.address().port}/`;
  const b = await chromium.launch(process.env.PW_CHROMIUM ? { executablePath: process.env.PW_CHROMIUM } : {});
  const bad = [];
  try {
    for (const [W, H] of [...NAMED, [320, 700]]) {
      const p = await b.newPage({ viewport: { width: W, height: H }, reducedMotion: 'reduce', isMobile: W < 900, hasTouch: W < 900 });
      await p.route('**/_blob/**', (r) => r.fulfill({ status: 404, body: '' }));
      await p.goto(base, { waitUntil: 'load' });
      await p.waitForTimeout(200);
      const m = await p.evaluate(measure);
      for (const u of m.under) bad.push(`${W}x${H}: under the line: ${u}`);
      if (m.sw > m.cw) bad.push(`${W}x${H}: page is ${m.sw - m.cw}px wider than the screen`);
      await p.close();
    }
  } finally { await b.close(); srv.close(); }
  assert.deepStrictEqual(bad, [], bad.length + ' problems');
});
