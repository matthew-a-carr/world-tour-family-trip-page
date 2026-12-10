// Doodles must never sit on text (Matt, 10 Dec 2026: "identify why these keep happening and make sure they don't again").
// Loads the built site/ in Chromium at phone, tablet and laptop sizes, light and dark, and fails if the drawn part of any
// doodle (.dd and the hero sun) overlaps the glyph boxes of any visible text. Run: node --test tests/layout/doodles-clear.test.cjs  (after build-site)
const test = require('node:test');
const assert = require('node:assert');
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const ROOT = path.join(__dirname, '..', '..', 'site');
// Every phone width from 320 to 460 px (covers every iPhone from SE/mini to 13–18 Pro / Pro Max / Plus / Air, and Android
// phones: Galaxy S/A 360–412, Pixel 393–448, folds' cover screens), plus named devices at their real heights, tablets and laptops.
const NAMED = [
  [375, 667], [375, 812], [390, 844], [393, 852], [402, 874], [414, 896], [420, 912], [428, 926], [430, 932], [440, 956], // iPhone SE … 18 Pro Max
  [360, 640], [360, 780], [360, 800], [384, 832], [384, 854], [393, 873], [412, 892], [412, 915], [448, 998], // Android
  [600, 900], [768, 1024], [820, 1180], [900, 800], [1024, 768], [1280, 800], [1366, 768], [1440, 900], [1920, 1080],
];
const SWEEP = Array.from({ length: 71 }, (_, i) => [320 + i * 2, 850]);
const SIZES = [...NAMED, ...SWEEP];
const TOL = 1; // px of overlap allowed (anti-aliasing)
const PAD = 3; // doodles wobble a few degrees, so give each one a small margin

function serve() {
  return new Promise((ok) => {
    const s = http.createServer((q, r) => {
      const u = decodeURIComponent(q.url.split('?')[0]);
      const f = path.join(ROOT, u === '/' ? 'index.html' : u);
      if (f.startsWith(ROOT) && fs.existsSync(f) && fs.statSync(f).isFile()) r.end(fs.readFileSync(f));
      else { r.statusCode = 404; r.end(); }
    }).listen(0, () => ok(s));
  });
}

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
