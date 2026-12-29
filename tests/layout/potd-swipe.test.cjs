// Swiping the photo of the day is smooth on an iPhone (Matt, 25 Dec 2026: "jittery and isn't smooth").
//  1. The map does not redraw itself while nothing on it changes, even with its pulsing dot on screen: that loop took the frames
//     the swipe needed. The dot is an element moved by CSS and sits exactly on the place we are.
//  2. Every swipe animation is plain keyframes. WebKit runs a linear() spring on the page's own thread, where it stutters.
//  3. The card that comes to the front already holds its photo, both ways, and a photo is never swapped on a card that shows.
//  4. A new swipe while a card is still flying, or while one is springing back, follows the finger and lands on the right photo.
//  5. Nothing at all may loop on the page's own thread while the page rests, and whatever keeps moving near the photo must be
//     something an iPhone can run on its graphics chip: this is what stops the next new thing from bringing the jitter back.
// Photos are a small test picture made at run time (no media in the repo).
// Run: node --test tests/layout/potd-swipe.test.cjs  (after build-site)
const test = require('node:test');
const assert = require('node:assert');
const { chromium, devices } = require('playwright');
const { serve } = require('./common.cjs');

async function open(b, srv, opts = {}) {
  const ctx = await b.newContext({ ...devices['iPhone 15 Pro'], ...opts });
  const p = await ctx.newPage();
  p.errs = [];
  p.on('pageerror', (e) => p.errs.push(e.message));
  // the smallest picture that decodes: a 1×1 PNG
  const pic = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==', 'base64');
  await p.route('**/_blob/**', (r) => r.fulfill({ status: 200, contentType: 'image/png', body: pic }));
  await p.addInitScript(() => {
    window.__draws = 0;
    const f = CanvasRenderingContext2D.prototype.fillRect;
    CanvasRenderingContext2D.prototype.fillRect = function (...a) { if (this.canvas.id === 'cv') window.__draws++; return f.apply(this, a); };
    window.__loops = {}; // who asked for a frame, by the code that ran in it
    const raf = window.requestAnimationFrame.bind(window);
    window.requestAnimationFrame = (f) => raf((n) => { const k = String(f).slice(0, 120); window.__loops[k] = (window.__loops[k] || 0) + 1; f(n); });
    window.__eases = [];
    const an = Element.prototype.animate;
    Element.prototype.animate = function (k, o) {
      if (this.closest && this.closest('#potd')) window.__eases.push(String((o && o.easing) || 'linear'), ...[].concat(k).map((q) => String(q.easing || 'linear')));
      return an.call(this, k, o);
    };
  });
  await p.goto(`http://localhost:${srv.address().port}/`);
  await p.addStyleTag({ content: '.a2c{display:none!important}html{scroll-behavior:auto!important}' });
  await p.waitForFunction(() => document.querySelectorAll('#potd .pc img.ld').length >= 2);
  // on a first visit the newest country's film card sits above the photo: the phone tests keep it there, laptops close it
  // (there the photo and the map no longer fit on one screen together)
  if (opts.viewport) await p.evaluate(() => { const x = document.querySelector('.fmhi .fmno'); if (x) x.click(); });
  await p.evaluate(() => document.getElementById('potd').scrollIntoView({ block: 'center' }));
  p.cdp = await ctx.newCDPSession(p);
  return p;
}

const picks = (p) => p.evaluate(() => JSON.parse(document.getElementById('data').textContent).potds.map((x) => x.k));
const state = (p) => p.evaluate(() => {
  const tops = [...document.querySelectorAll('#potd .pc:not(.bk)')], c = tops[0];
  const seen = [...document.querySelectorAll('#potd .pc.bk:not(.un):not(.gone)')];
  return { tops: tops.length, k: c.querySelector('.pol').dataset.k, ld: !!c.querySelector('img.ld'), behind: seen.map((q) => q.querySelector('.pol').dataset.k), x: new DOMMatrix(getComputedStyle(c).transform).e, href: document.getElementById('potd').getAttribute('href'), running: document.getElementById('potd').getAnimations({ subtree: true }).filter((a) => !(a instanceof CSSTransition)).length };
});
const mid = (p) => p.evaluate(() => { const r = document.getElementById('potd').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; });
// `at` (seconds) is when the finger was there; without it, the moment the browser gets the event
const touch = (p, type, x, y, at) => p.cdp.send('Input.dispatchTouchEvent', { type, touchPoints: type === 'touchEnd' ? [] : [{ x, y, id: 1 }], ...(at ? { timestamp: at } : {}) });
async function drag(p, from, by, steps = 6) {
  await touch(p, 'touchStart', from[0], from[1]);
  for (let i = 1; i <= steps; i++) { await touch(p, 'touchMove', from[0] + (by * i) / steps, from[1] + i); await p.waitForTimeout(16); }
}

test('the photo of the day swipes smoothly', async () => {
  const srv = await serve();
  const b = await chromium.launch();
  try {
    const p = await open(b, srv);
    const ks = await picks(p);
    assert.ok(ks.length > 4, 'enough photos of the day to flip through');
    const [x, y] = await mid(p);

    // back and forth, one at a time
    await drag(p, [x + 40, y], -110);
    let s = await state(p);
    assert.deepStrictEqual([s.k, s.behind], [ks[0], [ks[1]]], 'the older photo waits behind while dragging left');
    await touch(p, 'touchEnd');
    s = await state(p);
    assert.ok(s.k === ks[1] && s.ld && s.tops === 1, 'the older photo comes to the front already loaded');
    assert.deepStrictEqual(s.behind, [ks[0]], 'the card being filled stays out of sight while the other one flies');
    await p.waitForTimeout(950);
    s = await state(p);
    assert.strictEqual(s.running, 0, 'nothing is left running');
    assert.deepStrictEqual(s.behind, [ks[2]], 'the next one waits behind');
    await p.waitForFunction(() => document.querySelectorAll('#potd .pc img.ld').length >= 3);
    const imgs = () => p.evaluate(() => { window.__im = [...document.querySelectorAll('#potd .pc:not(.gone) img')]; });
    const same = () => p.evaluate(() => window.__im.every((i) => i.isConnected && i.classList.contains('ld')));
    await imgs();
    await drag(p, [x - 40, y], 110);
    s = await state(p);
    assert.deepStrictEqual(s.behind, [ks[0]], 'the newer photo waits behind while dragging right');
    assert.ok(await same(), 'no photo is swapped while the finger is down');
    await touch(p, 'touchEnd');
    s = await state(p);
    assert.ok(s.k === ks[0] && s.ld, 'going back lands on the newer photo, already loaded');

    // quick flicks, each while the card before is still flying
    for (let i = 1; i <= 4; i++) {
      await drag(p, [x + 40, y], -110, 4);
      s = await state(p);
      assert.ok(s.x < -60, `flick ${i}: the card follows the finger (${s.x})`);
      await touch(p, 'touchEnd');
      await p.waitForTimeout(120);
    }
    await p.waitForTimeout(1000);
    s = await state(p);
    assert.deepStrictEqual([s.k, s.behind, s.running], [ks[4], [ks[5]].filter(Boolean), 0], 'four quick flicks turn four pages');
    assert.ok(s.href.endsWith(await p.evaluate(() => JSON.parse(document.getElementById('data').textContent).potds[4].date)), 'a tap opens the day of the photo on top');

    // let go early, then catch the card while it springs back
    await drag(p, [x, y], -50, 8);
    await p.waitForTimeout(150); // held still, so not a throw
    await touch(p, 'touchMove', x - 50, y + 8);
    await touch(p, 'touchEnd');
    await p.waitForTimeout(40);
    await drag(p, [x, y], -90, 5);
    s = await state(p);
    assert.ok(s.x < -80, `a card caught while springing back follows the finger (${s.x})`);
    assert.strictEqual(s.k, ks[4]);
    await touch(p, 'touchEnd');
    await p.waitForTimeout(900);

    // a small drag back that springs home leaves the older photo behind, as before it
    const nudge = async (by) => { await drag(p, [x, y], by); await p.waitForTimeout(150); await touch(p, 'touchMove', x + by, y + 6); await touch(p, 'touchEnd'); };
    s = await state(p);
    const [at, was] = [s.k, s.behind];
    await nudge(40);
    await p.waitForTimeout(800);
    s = await state(p);
    assert.deepStrictEqual([s.k, s.behind], [at, was], 'the older photo is behind again after a small drag back');

    // buttons, and the ends of the album
    await p.evaluate(() => { for (let i = 0; i < 40; i++) document.querySelector('#potd .pn.p').click(); });
    await p.waitForTimeout(950);
    s = await state(p);
    assert.deepStrictEqual([s.k, s.running], [ks[0], 0], 'the newest photo is the first page');
    // pulled right on the first page, let go, and thrown left at once: the throw counts, wherever the card is by then
    await drag(p, [x - 40, y], 150);
    await touch(p, 'touchEnd');
    // the page tells a throw by its speed, so the finger keeps its own time: a busy machine must not turn it into a slow drag
    const t0 = Date.now() / 1000;
    await touch(p, 'touchStart', x, y, t0);
    for (const [i, d] of [30, 60, 100].entries()) await touch(p, 'touchMove', x - d, y, t0 + 0.016 * (i + 1));
    await touch(p, 'touchEnd', 0, 0, t0 + 0.064);
    s = await state(p);
    assert.strictEqual(s.k, ks[1], 'a throw goes the way the finger went');
    await p.waitForTimeout(950);
    await p.evaluate((n) => { for (let i = 0; i < n + 5; i++) document.querySelector('#potd .pn.n').click(); }, ks.length);
    await p.waitForTimeout(950);
    s = await state(p);
    assert.deepStrictEqual([s.k, s.behind], [ks[ks.length - 1], []], 'the oldest photo is the last page, nothing behind it');
    await nudge(40);
    await p.waitForTimeout(800);
    assert.deepStrictEqual((await state(p)).behind, [], 'still nothing behind it after a small drag back');

    const eases = await p.evaluate(() => [...new Set(window.__eases)]);
    assert.deepStrictEqual(eases, ['linear'], 'every swipe animation is plain keyframes');
    assert.deepStrictEqual(p.errs, []);
  } finally {
    await b.close();
    srv.close();
  }
});

test('with less motion the pages still turn', async () => {
  const srv = await serve();
  const b = await chromium.launch();
  try {
    const p = await open(b, srv, { reducedMotion: 'reduce' });
    const ks = await picks(p);
    await p.evaluate(() => document.querySelector('#potd .pn.n').click());
    const s = await state(p);
    assert.deepStrictEqual([s.k, s.behind, s.running], [ks[1], [ks[2]], 0]);
    await p.evaluate(() => document.getElementById('mapbox').scrollIntoView({ block: 'center' }));
    await p.waitForFunction(() => !document.getElementById('load') && !document.getElementById('hdot').hidden && !document.getElementById('hdot').classList.contains('off'));
    const on = await p.evaluate(() => document.getAnimations().filter((a) => !(a instanceof CSSTransition)).map((a) => a.animationName));
    assert.deepStrictEqual(on, [], 'nothing on the map or beside it keeps moving');
    assert.deepStrictEqual(p.errs, []);
  } finally {
    await b.close();
    srv.close();
  }
});

test('the map rests while it is on screen', async () => {
  const srv = await serve();
  const b = await chromium.launch();
  try {
    const p = await open(b, srv);
    await p.evaluate(() => document.getElementById('mapbox').scrollIntoView({ block: 'center' }));
    await p.waitForFunction(() => !document.getElementById('load'));
    await p.waitForTimeout(5000); // the opening run along the route
    const n = await p.evaluate(async () => { const a = window.__draws; await new Promise((r) => setTimeout(r, 1000)); return window.__draws - a; });
    assert.ok(n <= 1, `the map is not redrawn while nothing changes (${n} times in a second)`);
    const at = () => p.evaluate(() => {
      const d = document.getElementById('hdot').getBoundingClientRect(), r = document.getElementById('cv').getBoundingClientRect();
      return { off: Math.hypot(d.left - r.left - __mapIcons.here[0], d.top - r.top - __mapIcons.here[1]), hidden: document.getElementById('hdot').hidden };
    });
    let d = await at();
    assert.ok(!d.hidden && d.off < 1, `the dot sits on the place we are (${d.off})`);
    await p.evaluate(() => document.getElementById('zin').click());
    d = await at();
    assert.ok(d.off < 1, `and stays there when the map zooms (${d.off})`);
    assert.deepStrictEqual(p.errs, []);
  } finally {
    await b.close();
    srv.close();
  }
});

// Plain English for whoever sees this fail: something new on the page redraws itself all the time, or moves in a way an iPhone
// has to work out on the page's own thread. Either makes the photo of the day stutter. Draw only when something changes, and
// animate only transform and opacity (in CSS or element.animate), with no linear() or steps().
test('nothing on the page takes frames from the swipe', async () => {
  const srv = await serve();
  const b = await chromium.launch();
  try {
    for (const [name, opts] of [['phone', {}], ['laptop', { ...devices['Desktop Chrome'], viewport: { width: 1366, height: 768 } }]]) {
      const p = await open(b, srv, opts);
      await p.waitForFunction(() => !document.getElementById('load'));
      // the photo of the day and the top of the map on screen together, where it used to stutter
      await p.evaluate(() => { const m = document.getElementById('mapbox').getBoundingClientRect().top + scrollY; scrollTo(0, Math.max(0, m - innerHeight + 60)); });
      const seen = await p.evaluate(() => [document.getElementById('potd').getBoundingClientRect().bottom > 100, document.getElementById('mapbox').getBoundingClientRect().top < innerHeight]);
      assert.deepStrictEqual(seen, [true, true], `${name}: the photo and the map are both on screen`);
      await p.waitForTimeout(1500);
      const rest = await p.evaluate(async () => { window.__loops = {}; const a = window.__draws; await new Promise((r) => setTimeout(r, 1500)); return { loops: window.__loops, draws: window.__draws - a }; });
      const busy = Object.entries(rest.loops).filter(([, n]) => n > 3);
      assert.deepStrictEqual(busy, [], `${name}: no code runs every frame while the page rests`);
      assert.ok(rest.draws <= 1, `${name}: the map is not redrawn (${rest.draws})`);
      const [x, y] = await mid(p);
      const moving = () => p.evaluate(() => document.getAnimations().filter((a) => a.playState === 'running' && a.effect && a.effect.target).map((a) => {
        const ks = a.effect.getKeyframes(), t = a.effect.target, what = new Set(), not = ['offset', 'computedOffset', 'easing', 'composite'];
        ks.forEach((k) => Object.keys(k).forEach((q) => { if (!not.includes(q)) what.add(q); }));
        return { on: (t.id || t.getAttribute('class') || t.tagName) + (a.effect.pseudoElement || ''), what: [...what], eases: [...new Set([a.effect.getTiming().easing, ...ks.map((k) => k.easing)])], forever: a.effect.getTiming().iterations === Infinity };
      }));
      const check = (list, when) => list.forEach((m) => {
        assert.ok(!m.eases.some((e) => /linear\(|steps\(/.test(e)), `${name}, ${when}: ${m.on} moves with ${m.eases}`);
        if (m.forever) assert.ok(m.what.every((q) => ['transform', 'opacity', 'transformOrigin'].includes(q)), `${name}, ${when}: ${m.on} keeps changing ${m.what}`);
      });
      const rested = await moving();
      assert.ok(rested.some((m) => m.on.startsWith('hdot')), `${name}: the dot on the map pulses`);
      check(rested, 'at rest');
      if (name === 'phone') {
        const d0 = await p.evaluate(() => window.__draws);
        await drag(p, [x + 40, y], -110);
        await touch(p, 'touchEnd');
        const flying = await moving();
        assert.ok(flying.length > rested.length, 'the cards are flying');
        check(flying, 'mid-swipe');
        await p.waitForTimeout(900);
        assert.strictEqual(await p.evaluate(() => window.__draws), d0, 'the map is not redrawn during a swipe');
      }
      assert.deepStrictEqual(p.errs, []);
      await p.context().close();
    }
  } finally {
    await b.close();
    srv.close();
  }
});

test('the map is up to date after a tap or a spell in the background', async () => {
  const srv = await serve();
  const b = await chromium.launch();
  try {
    const p = await open(b, srv);
    const same = () => p.evaluate(() => { const c = document.getElementById('cv'), a = c.toDataURL(); window.dispatchEvent(new Event('pageshow')); return a === c.toDataURL(); });
    await p.evaluate(() => document.getElementById('mapbox').scrollIntoView({ block: 'center' }));
    await p.waitForFunction(() => !document.getElementById('load'));
    await p.waitForTimeout(700); // part of the way along the opening run
    const r = await p.evaluate(() => { const q = document.getElementById('cv').getBoundingClientRect(); return [q.left + q.width / 2, q.top + q.height * 0.8]; });
    await p.touchscreen.tap(...r);
    await p.waitForTimeout(300);
    assert.ok(await same(), 'a tap during the opening run shows every stop we have been to');
    const back = await p.evaluate(() => { const c = document.getElementById('cv'), after = (go) => { c.getContext('2d').clearRect(0, 0, 1e4, 1e4); go(); return c.toDataURL(); }, blank = after(() => {}), a = after(() => window.dispatchEvent(new Event('pageshow'))), v = after(() => document.dispatchEvent(new Event('visibilitychange'))); return a === v && a !== blank; });
    assert.ok(back, 'an emptied map is drawn again when the app comes back');
    assert.deepStrictEqual(p.errs, []);
  } finally {
    await b.close();
    srv.close();
  }
});
