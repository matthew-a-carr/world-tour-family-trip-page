// The phone's bottom bar gets a little smaller as you scroll down and comes back as you scroll up, like Instagram
// (Matt, 30 Dec 2026). Small moves do nothing, the bar keeps its place above the bottom edge and every button stays easy to hit,
// and only a transform moves (the photo of the day needs the page's own thread). Laptops keep their sidebar as it is.
// Run: node --test tests/layout/bar-shrink.test.cjs  (after build-site)
const test = require('node:test');
const assert = require('node:assert');
const { chromium, devices } = require('playwright');
const { serve } = require('./common.cjs');

async function open(b, srv, opts) {
  const ctx = await b.newContext(opts);
  const p = await ctx.newPage();
  p.errs = [];
  p.on('pageerror', (e) => p.errs.push(e.message));
  await p.route('**/_blob/**', (r) => r.abort());
  await p.goto(`http://localhost:${srv.address().port}/`);
  await p.addStyleTag({ content: 'html{scroll-behavior:auto!important}' });
  await p.waitForTimeout(500);
  return p;
}
const by = async (p, d) => { await p.evaluate((q) => scrollBy(0, q), d); await p.waitForTimeout(700); };
const bar = (p) => p.evaluate(() => {
  const r = document.getElementById('jump').getBoundingClientRect();
  return { h: r.height, w: r.width, x: r.left + r.width / 2, gap: innerHeight - r.bottom, small: document.getElementById('jump').classList.contains('small') };
});
const own = (p) => p.evaluate(() => { dispatchEvent(new PointerEvent('pointerdown')); }); // a finger on the page

test('the phone bar shrinks on the way down and comes back on the way up', async () => {
  const srv = await serve(), b = await chromium.launch();
  try {
    for (const d of ['iPhone SE', 'iPhone 15 Pro', 'Galaxy S24']) {
      const p = await open(b, srv, devices[d]), full = await bar(p);
      await by(p, 300);
      assert.equal((await bar(p)).small, false, `${d}: a scroll the page made itself should leave the bar alone`);
      await own(p);
      await by(p, 6);
      assert.equal((await bar(p)).small, false, `${d}: a 6 px wobble should not shrink it`);
      await by(p, 300);
      const s = await bar(p);
      assert.ok(Math.abs(s.h / full.h - 0.86) < 0.01, `${d}: ${s.h} of ${full.h} px high after scrolling down`);
      assert.ok(Math.abs(s.gap - full.gap) < 0.6 && Math.abs(s.x - full.x) < 0.6, `${d}: the bar should shrink where it stands`);
      const hits = await p.evaluate(() => [...document.querySelectorAll('#jump a:not(.brand)')].map((a) => {
        const r = a.getBoundingClientRect(), x = r.left + r.width / 2, on = (y) => a.contains(document.elementFromPoint(x, y));
        let n = 0; for (let y = r.top - 12; y < r.bottom + 12; y++) if (on(y)) n++;
        return Math.min(n, r.width);
      }));
      assert.ok(hits.length === 4 && Math.min(...hits) >= 44, `${d}: small bar's buttons are ${hits.map(Math.round)} px to a finger`);
      await by(p, -6);
      assert.equal((await bar(p)).small, true, `${d}: a 6 px wobble should not grow it`);
      await by(p, -40);
      assert.ok(Math.abs((await bar(p)).h - full.h) < 0.6, `${d}: scrolling up should bring back the full size`);
      await by(p, 300);
      await p.evaluate(() => scrollTo(0, 0)); await p.waitForTimeout(700);
      assert.equal((await bar(p)).small, false, `${d}: full size at the top`);
      await by(p, 300);
      await p.locator('#jump a[href="#stampsec"]').click(); await p.waitForTimeout(600);
      assert.ok(await p.evaluate(() => scrollY > 600), `${d}: the tab did not move the page`);
      assert.equal((await bar(p)).small, false, `${d}: tapping a tab brings the bar back and the ride down keeps it`);
      assert.deepEqual(p.errs, []);
      await p.context().close();
    }
  } finally { await b.close(); srv.close(); }
});

test('only a transform moves, and never for reduced motion or on a laptop', async () => {
  const srv = await serve(), b = await chromium.launch();
  try {
    const p = await open(b, srv, devices['iPhone 15 Pro']);
    await own(p);
    const moved = await p.evaluate(() => new Promise((ok) => {
      const j = document.getElementById('jump'), seen = [];
      j.addEventListener('transitionrun', (e) => { if (e.target === j) seen.push(e.propertyName); });
      scrollBy(0, 300); setTimeout(() => ok(seen), 700);
    }));
    assert.deepEqual(moved, ['transform']);
    for (const o of [{ ...devices['iPhone 15 Pro'], reducedMotion: 'reduce' }, { viewport: { width: 1280, height: 800 } }]) {
      const q = await open(b, srv, o), was = await bar(q);
      await own(q); await by(q, 400);
      const now = await bar(q);
      assert.ok(now.h === was.h && now.w === was.w, `the bar changed size: ${JSON.stringify(now)}`);
    }
  } finally { await b.close(); srv.close(); }
});

test('the change of size starts and stops gently (Matt, 30 Dec: "smoother")', async () => {
  const srv = await serve(), b = await chromium.launch();
  try {
    const p = await open(b, srv, devices['iPhone 15 Pro']);
    await own(p);
    // the transition is stepped through exact 60 Hz times, so a slow runner does not change the numbers
    const w = await p.evaluate(async () => {
      const j = document.getElementById('jump'), out = [];
      const ran = new Promise((ok) => { j.addEventListener('transitionrun', ok, { once: true }); });
      scrollBy(0, 300); await ran;
      const a = j.getAnimations().find((x) => x.transitionProperty === 'transform'), end = a.effect.getTiming().duration;
      a.pause();
      for (let t = 0; t < end; t += 1000 / 60) { a.currentTime = t; out.push(j.getBoundingClientRect().width); }
      return out;
    });
    const step = w.slice(1).map((x, i) => w[i] - x);
    assert.ok(Math.max(...step) < 5, `the bar jumps ${Math.max(...step).toFixed(1)} px in one frame`);
    assert.ok(step[0] < 1 && step.at(-1) < 1, `it starts with ${step[0].toFixed(1)} px and ends with ${step.at(-1).toFixed(1)} px`);
  } finally { await b.close(); srv.close(); }
});
