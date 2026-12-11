// The hero stats show a picture beside each number (backpack, flag, compass, transport doodles; Matt, 11 Dec 2026). Matt asked
// for each picture to sit in the middle of its number at every screen size. Syne has old-style figures (0, 1 and 2 are short;
// 3, 5, 7 and 9 drop below the line), so "the middle" is the middle of a short figure: halfway between the baseline and the top
// of "0". Fails if any icon's centre is more than MAX px off that, touches its number, or a stat spills out of its column.
// Run: node --test tests/layout/stats-align.test.cjs  (after build-site)
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');
const { ROOT, SIZES, serve } = require('./common.cjs');

const MAX = 1.5; // px

function measure() {
  const out = [];
  const st = document.getElementById('stats');
  if (!st) return { err: 'no #stats' };
  for (const n of st.querySelectorAll('.n')) {
    const ic = n.previousElementSibling;
    if (!ic || !ic.matches('.si,.fl')) { out.push({ err: 'no icon before "' + n.textContent + '"' }); continue; }
    const cs = getComputedStyle(n);
    const c = document.createElement('canvas').getContext('2d');
    c.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
    const xh = c.measureText('0').actualBoundingBoxAscent;
    const z = document.createElement('i');
    z.style.cssText = 'display:inline-block;width:0;height:0;vertical-align:baseline';
    n.appendChild(z);
    const base = z.getBoundingClientRect().top;
    z.remove();
    const r = ic.getBoundingClientRect(), nr = n.getBoundingClientRect();
    const box = n.closest('.stat'), b = box.querySelector('b');
    out.push({
      s: n.textContent, off: r.top + r.height / 2 - (base - xh / 2), gap: nr.left - r.right,
      spill: b.scrollWidth - b.clientWidth, w: box.getBoundingClientRect().width,
    });
  }
  return { out, count: st.querySelectorAll('.si,.fl').length };
}

test('stat pictures sit in the middle of their numbers', { timeout: 900000 }, async () => {
  assert.ok(fs.existsSync(path.join(ROOT, 'index.html')), 'run uv run build-site first');
  const srv = await serve();
  const base = `http://127.0.0.1:${srv.address().port}/`;
  const b = await chromium.launch(process.env.PW_CHROMIUM ? { executablePath: process.env.PW_CHROMIUM } : {});
  const bad = [];
  try {
    for (const [W, H] of SIZES) {
      const p = await b.newPage({ viewport: { width: W, height: H }, reducedMotion: 'reduce', isMobile: W < 900, hasTouch: W < 900 });
      await p.route('**/_blob/**', (r) => r.fulfill({ status: 404, body: '' }));
      await p.goto(base, { waitUntil: 'load' });
      await p.evaluate(() => document.fonts.ready);
      await p.waitForTimeout(200);
      const m = await p.evaluate(measure);
      if (m.err) { bad.push(`${W}x${H}: ${m.err}`); await p.close(); continue; }
      if (m.count < 4) bad.push(`${W}x${H}: only ${m.count} stat pictures`);
      for (const x of m.out) {
        if (x.err) { bad.push(`${W}x${H}: ${x.err}`); continue; }
        if (Math.abs(x.off) > MAX) bad.push(`${W}x${H}: icon by "${x.s}" is ${x.off.toFixed(1)}px off centre`);
        if (x.gap < 2) bad.push(`${W}x${H}: icon touches "${x.s}" (gap ${x.gap.toFixed(1)}px)`);
        if (x.spill > 1) bad.push(`${W}x${H}: "${x.s}" spills ${x.spill}px out of its column`);
      }
      await p.close();
    }
  } finally { await b.close(); srv.close(); }
  assert.deepStrictEqual(bad, [], bad.length + ' problems');
});
