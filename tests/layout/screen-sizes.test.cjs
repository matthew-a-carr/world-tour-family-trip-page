// Everything that must hold at every screen size, measured in one pass over the built site/ (loading the page about 100
// times is the slow part, so each size is loaded once and several pages are open at a time):
//  1. No doodle sits on text (docs/doodles.md): the drawn part of any doodle (.dd and the hero sun) must not overlap the
//     glyph boxes of visible text. Layout is the same in dark mode, so only light is loaded.
//  2. The picture beside each hero stat sits in the middle of its number. Syne has old-style figures (0, 1 and 2 are short;
//     3, 5, 7 and 9 drop below the line), so "the middle" is the middle of a short figure: halfway between the baseline and
//     the top of "0". Fails if an icon's centre is more than MAX px off that, touches its number, or a stat spills out of
//     its column.
//  3. Feed doodles that cross the timeline line draw above it, and the page is never wider than the screen (a wider page
//     pans sideways under a swipe that misses the photos, most of all in the home-screen app).
//  4. The camera doodle stays clear of the newest stop's place line and name, for names of any length in both languages.
// Run: node --test tests/layout/screen-sizes.test.cjs  (after build-site)
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');
const { ROOT, SIZES, TOL, PAD, serve } = require('./common.cjs');

const MAX = 1.5; // px a stat picture may be off centre
const PAGES = 4; // open at a time

function measureDoodles(PAD) {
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
function measureStats() {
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
function measureFeed() {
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
async function measureSize(b, url, [W, H]) {
  const p = await b.newPage({ viewport: { width: W, height: H }, colorScheme: 'light', reducedMotion: 'reduce', isMobile: W < 900, hasTouch: W < 900 });
  try {
    await p.route('**/_blob/**', (r) => r.fulfill({ status: 404, body: '' }));
    await p.goto(url, { waitUntil: 'load' });
    await p.evaluate(() => document.fonts.ready);
    await p.waitForTimeout(200);
    const stats = await p.evaluate(measureStats);
    const feed = await p.evaluate(measureFeed);
    // doodles wobble: hold them still before comparing them with the text
    await p.addStyleTag({ content: '*,*::before,*::after{animation:none!important;transition:none!important}' });
    await p.waitForTimeout(300);
    return { size: `${W}x${H}`, stats, feed, doodles: await p.evaluate(measureDoodles, PAD) };
  } finally { await p.close(); }
}

async function sweep() {
  assert.ok(fs.existsSync(path.join(ROOT, 'index.html')), 'run uv run build-site first');
  const sizes = [...SIZES, [320, 700]], out = [];
  const srv = await serve();
  const url = `http://127.0.0.1:${srv.address().port}/${process.env.LAYOUT_QUERY || ''}`; // e.g. LAYOUT_QUERY='?a2hs=safari27' shows the home-screen block
  const b = await chromium.launch(process.env.PW_CHROMIUM ? { executablePath: process.env.PW_CHROMIUM } : {});
  try {
    let next = 0;
    await Promise.all(Array.from({ length: PAGES }, async () => {
      while (next < sizes.length) { const i = next++; out[i] = await measureSize(b, url, sizes[i]); }
    }));
  } finally { await b.close(); srv.close(); }
  assert.ok(sizes.every((_, i) => out[i]), 'a screen size was not measured');
  return out;
}
let pass;
const measured = () => (pass ??= sweep()); // the first test loads the pages, the others use its results

test('no doodle overlaps text', { timeout: 900000 }, async () => {
  const bad = [];
  for (const { size, doodles: { texts, dds } } of await measured()) {
    assert.ok(texts.length && dds.length, `${size}: no text or no doodles on the page`);
    for (const d of dds) for (const t of texts) {
      const ox = Math.min(d.r, t.r) - Math.max(d.l, t.l), oy = Math.min(d.b, t.b) - Math.max(d.t, t.t);
      if (ox > TOL && oy > TOL) { bad.push(`${size}: doodle "${d.k}" overlaps "${t.s}" (${Math.round(ox)}x${Math.round(oy)}px at y=${Math.round(t.t)})`); break; }
    }
  }
  assert.deepStrictEqual([...new Set(bad)], [], bad.length + ' overlaps');
});

test('stat pictures sit in the middle of their numbers', { timeout: 900000 }, async () => {
  const bad = [];
  for (const { size, stats: m } of await measured()) {
    if (m.err) { bad.push(`${size}: ${m.err}`); continue; }
    if (m.count < 4) bad.push(`${size}: only ${m.count} stat pictures`);
    for (const x of m.out) {
      if (x.err) { bad.push(`${size}: ${x.err}`); continue; }
      if (Math.abs(x.off) > MAX) bad.push(`${size}: icon by "${x.s}" is ${x.off.toFixed(1)}px off centre`);
      if (x.gap < 2) bad.push(`${size}: icon touches "${x.s}" (gap ${x.gap.toFixed(1)}px)`);
      if (x.spill > 1) bad.push(`${size}: "${x.s}" spills ${x.spill}px out of its column`);
    }
  }
  assert.deepStrictEqual(bad, [], bad.length + ' problems');
});

test('feed doodles draw over the timeline line and the page never pans sideways', { timeout: 900000 }, async () => {
  const bad = [];
  for (const { size, feed: m } of await measured()) {
    for (const u of m.under) bad.push(`${size}: under the line: ${u}`);
    if (m.sw > m.cw) bad.push(`${size}: page is ${m.sw - m.cw}px wider than the screen`);
  }
  assert.deepStrictEqual(bad, [], bad.length + ' problems');
});

// The newest stop changes whenever we move on, with no change to the page's code, and its place line and name sit beside the
// camera doodle. So try names of every length there, not only today's: a design that fits one town and not the next fails
// here, before it is merged, and not on the night we arrive.
function tryNames(PAD) {
  const li = document.querySelector('#story>li'), h3 = li.querySelector('h3'), when = li.querySelector('.when');
  const dd = document.querySelector('#photos .dd[data-k="camera"]');
  if (!h3 || !when || !dd) return { err: 'no first stop, place line or camera doodle' };
  const vi = document.documentElement.lang === 'vi' && JSON.parse(document.getElementById('data').textContent).tr.vi, U = (s) => (vi ? vi[s] || s : s);
  for (const [cls, text] of [['tag', 'we’re here'], ['nb', 'NEW']]) {
    if (!h3.querySelector('.' + cls)) h3.append(Object.assign(document.createElement('span'), { className: cls, textContent: U(text) }));
  }
  const nb = h3.querySelector('.nb'), name = h3.firstChild, line = (when.dataset.line ??= when.textContent), bad = [];
  const word = (n) => 'n'.repeat(n), names = [];
  for (let n = 2; n <= 14; n++) names.push(word(n), `${word(5)} ${word(n)}`, `${word(4)} ${word(3)} ${word(n)}`, `${word(9)} (${word(2)} ${word(n)})`);
  let tried = 0;
  for (const badge of ['none', '']) for (const w of [line, `${line} ${word(5)} ${word(6)}`, `${line} ${word(9)} ${word(9)} ${word(9)}`]) for (const s of names) {
    nb.style.display = badge; when.textContent = w; name.data = s + ' 🇰🇭 '; tried++;
    const g = (dd.querySelector('svg g') || dd).getBoundingClientRect(), rg = document.createRange();
    for (const el of [when, h3]) {
      rg.selectNodeContents(el);
      for (const r of rg.getClientRects()) {
        const ox = Math.min(g.right + PAD, r.right) - Math.max(g.left - PAD, r.left), oy = Math.min(g.bottom + PAD, r.bottom) - Math.max(g.top - PAD, r.top);
        if (r.width > 1 && ox > 1 && oy > 1) { bad.push(`${el === when ? 'place line' : 'name'} "${el.textContent}" (${Math.round(ox)}x${Math.round(oy)}px)`); break; }
      }
    }
  }
  return { bad, tried };
}
test('the camera doodle stays clear of the newest stop, whatever its name', { timeout: 300000 }, async () => {
  const srv = await serve(), bad = [];
  const b = await chromium.launch(process.env.PW_CHROMIUM ? { executablePath: process.env.PW_CHROMIUM } : {});
  try {
    await Promise.all(['en-GB', 'vi-VN'].map(async (locale) => {
      const p = await b.newPage({ locale, viewport: { width: 390, height: 844 }, reducedMotion: 'reduce' });
      await p.route('**/_blob/**', (r) => r.fulfill({ status: 404, body: '' }));
      await p.goto(`http://127.0.0.1:${srv.address().port}/`, { waitUntil: 'load' });
      await p.evaluate(() => document.fonts.ready);
      await p.addStyleTag({ content: '*,*::before,*::after{animation:none!important;transition:none!important}' });
      for (const width of [...new Set(SIZES.map(([w]) => w))]) {
        await p.setViewportSize({ width, height: 850 });
        const r = await p.evaluate(tryNames, PAD);
        assert.ok(!r.err && r.tried > 100, `${locale} ${width}px: ${r.err || 'too few names tried'}`);
        if (r.bad.length) bad.push(`${locale} ${width}px: ${r.bad.length} of ${r.tried}, e.g. ${r.bad[0]}`);
      }
    }));
  } finally { await b.close(); srv.close(); }
  assert.deepStrictEqual(bad, [], `${bad.length} sizes where a name can reach the camera`);
});

test('a tap on the flags shows every country, and both fit at any number of countries', { timeout: 300000 }, async () => {
  const srv = await serve(), bad = [];
  const b = await chromium.launch(process.env.PW_CHROMIUM ? { executablePath: process.env.PW_CHROMIUM } : {});
  try {
    for (const locale of ['en-GB', 'vi-VN']) {
      const p = await b.newPage({ locale, viewport: { width: 390, height: 844 }, reducedMotion: 'reduce', isMobile: true, hasTouch: true });
      await p.route('**/_blob/**', (r) => r.fulfill({ status: 404, body: '' }));
      await p.goto(`http://127.0.0.1:${srv.address().port}/`, { waitUntil: 'load' });
      await p.evaluate(() => document.fonts.ready);
      const shown = () => p.evaluate(() => getComputedStyle(document.querySelector('.allc')).visibility === 'visible' && document.querySelector('.allb').getAttribute('aria-expanded') === 'true');
      assert.ok(!await shown(), 'the list starts closed');
      await p.tap('.allb');
      assert.ok(await shown(), 'a tap opens it');
      await p.tap('#stats .stat:first-child');
      await p.waitForTimeout(200);
      assert.ok(!await shown(), 'a tap elsewhere closes it');
      // the whole trip: every country the page knows, and a two-figure total
      await p.evaluate(() => {
        const D = JSON.parse(document.getElementById('data').textContent), tr = (D.tr && D.tr[document.documentElement.lang]) || {};
        const all = Object.values(D.countries).filter((c) => c[1]);
        document.querySelector('.allc').replaceChildren(...all.map((c) => Object.assign(document.createElement('li'), { textContent: `${c[1]} ${tr[c[0]] || c[0]}` })));
        const row = document.querySelector('.allw b');
        row.querySelector('.fl').textContent = all.slice(-3).map((c) => c[1]).join(' ');
        row.querySelector('.n').textContent = '23';
      });
      for (const width of [...new Set(SIZES.map(([w]) => w))]) {
        await p.setViewportSize({ width, height: 850 });
        const r = await p.evaluate(() => {
          const l = document.querySelector('.allc').getBoundingClientRect(), row = document.querySelector('.allw b');
          return { spill: row.scrollWidth - row.clientWidth, left: l.left, right: innerWidth - l.right };
        });
        if (r.spill > 1 || r.left < 0 || r.right < 0) bad.push(`${locale} ${width}px: ${JSON.stringify(r)}`);
      }
      await p.close();
    }
  } finally { await b.close(); srv.close(); }
  assert.deepStrictEqual(bad, [], `${bad.length} sizes where the flags or the list do not fit`);
});
