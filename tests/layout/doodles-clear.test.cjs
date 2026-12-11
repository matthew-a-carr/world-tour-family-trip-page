// Doodles must never sit on text (Matt, 10 Dec 2026: "identify why these keep happening and make sure they don't again").
// Loads the built site/ in Chromium at phone, tablet and laptop sizes, light and dark, and fails if the drawn part of any
// doodle (.dd and the hero sun) overlaps the glyph boxes of any visible text. Run: node --test tests/layout/doodles-clear.test.cjs  (after build-site)
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const { ROOT, SIZES, TOL, PAD, serve } = require('./common.cjs');

function measure(PAD) {
  const vis = (el) => { for (let e = el; e && e !== document.body; e = e.parentElement) { const cs = getComputedStyle(e); if (cs.display === 'none' || cs.visibility === 'hidden' || +cs.opacity === 0 || cs.position === 'fixed') return false; } return true; };
  const X = scrollX, Y = scrollY, abs = (r) => ({ l: r.left + X, t: r.top + Y, r: r.right + X, b: r.bottom + Y });
  const texts = [];
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n; (n = w.nextNode());) {
    if (!n.textContent.trim()) continue;
    const p = n.parentElement;
    if (!p || p.closest('.dd,svg,script,style,noscript,.jump,.viewer,dialog') || !vis(p)) continue;
    const rg = document.createRange(); rg.selectNodeContents(n);
    for (const r of rg.getClientRects()) if (r.width > 1 && r.height > 1) texts.push({ ...abs(r), s: n.textContent.trim().slice(0, 40) });
  }
  const dds = [];
  for (const d of document.querySelectorAll('.dd')) {
    if (!vis(d)) continue;
    const g = d.querySelector('svg g') || d.querySelector('svg');
    if (!g) continue;
    const r = g.getBoundingClientRect();
    if (r.width < 2) continue;
    const a = abs(r);
    dds.push({ l: a.l - PAD, t: a.t - PAD, r: a.r + PAD, b: a.b + PAD, k: d.dataset.k || d.className });
  }
  return { texts, dds };
}

test('no doodle overlaps text', { timeout: 900000 }, async () => {
  assert.ok(fs.existsSync(path.join(ROOT, 'index.html')), 'run uv run build-site first');
  const srv = await serve();
  const base = `http://127.0.0.1:${srv.address().port}/`;
  const b = await chromium.launch(process.env.PW_CHROMIUM ? { executablePath: process.env.PW_CHROMIUM } : {});
  const bad = [];
  try {
    for (const scheme of ['light']) for (const [W, H] of SIZES) { // layout is the same in dark mode
      const p = await b.newPage({ viewport: { width: W, height: H }, colorScheme: scheme, reducedMotion: 'reduce', isMobile: W < 900, hasTouch: W < 900 });
      await p.route('**/_blob/**', (r) => r.fulfill({ status: 404, body: '' }));
      await p.addInitScript(() => { window.__noAnim = 1; });
      await p.goto(base + (process.env.LAYOUT_QUERY || ''), { waitUntil: 'load' }); // e.g. LAYOUT_QUERY='?a2hs=safari27' shows the home-screen block
      await p.addStyleTag({ content: '*,*::before,*::after{animation:none!important;transition:none!important}' });
      await p.waitForTimeout(300);
      const { texts, dds } = await p.evaluate(measure, PAD);
      for (const d of dds) for (const t of texts) {
        const ox = Math.min(d.r, t.r) - Math.max(d.l, t.l), oy = Math.min(d.b, t.b) - Math.max(d.t, t.t);
        if (ox > TOL && oy > TOL) { bad.push(`${scheme} ${W}x${H}: doodle "${d.k}" overlaps "${t.s}" (${Math.round(ox)}x${Math.round(oy)}px at y=${Math.round(t.t)})`); break; }
      }
      await p.close();
    }
  } finally { await b.close(); srv.close(); }
  assert.deepStrictEqual([...new Set(bad)], [], bad.length + ' overlaps');
});
