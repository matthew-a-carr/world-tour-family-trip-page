// Country films (docs/films.md): a row of circles above the photos, and a link at the end of each country in the timeline, open a
// full-screen player with the country's finished film. Checks both fit with one film and with many, one tap plays it with sound, pause, moving along, the language, a slow
// or failed download, and that closing gives the page back.
// Run: node --test tests/layout/country-film.test.cjs  (after build-site; needs ffmpeg)
const test = require('node:test');
const assert = require('node:assert');
const { execFileSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { chromium } = require('playwright');
const { serve } = require('./common.cjs');

const F = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'film-')), 'f.webm');
execFileSync('ffmpeg', ['-loglevel', 'error', '-f', 'lavfi', '-i', 'testsrc=s=180x320:d=20:r=10', '-f', 'lavfi', '-i', 'sine=d=20', '-c:v', 'libvpx', '-b:v', '100k', '-c:a', 'libopus', F]);
const FILM = fs.readFileSync(F);
const PIC = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==', 'base64');

// slow: ids whose film never arrives; broken: ids that fail
async function page(b, s, w, h, { slow = () => false, broken = () => false, tries = null, before = null, path: at = '' } = {}) {
  const c = await b.newContext({ viewport: { width: w, height: h }, hasTouch: Math.min(w, h) < 500 });
  const p = await c.newPage(), errs = [], asked = [];
  p.on('pageerror', (e) => errs.push(e.message));
  if (before) await p.addInitScript(before);
  await p.goto(`http://127.0.0.1:${s.address().port}/${at}`);
  const { built, out } = await p.evaluate(() => ({ built: Object.keys(JSON.parse(document.getElementById('data').textContent).films || {}).length, out: (Object.values((window.__film || {}).films || {})[0] || {}).out }));
  assert.strictEqual(!!out, built > 0, 'the tests can see the film this build has');
  // a preview may offer songs to try: only the test of the picker has them
  await p.evaluate((t) => { Object.values((window.__film || {}).films || {}).forEach((f) => { delete f.tries; if (t) f.tries = t; }); }, tries);
  const films = [...(out ? [...Object.values(out.en), ...Object.values(out.vi)] : []), ...(tries || []).flatMap((x) => Object.values(x.out))];
  await p.route('**/_blob/*', (r) => {
    const id = r.request().url().split('/').pop();
    if (!films.includes(id)) return r.fulfill({ status: 200, contentType: 'image/png', body: PIC });
    asked.push(id);
    if (broken(id, out)) return r.fulfill({ status: 503, body: '' });
    if (slow(id, out)) return undefined;
    const m = /bytes=(\d+)-(\d*)/.exec(r.request().headers().range || '');
    if (!m) return r.fulfill({ status: 200, contentType: 'video/webm', headers: { 'accept-ranges': 'bytes' }, body: FILM });
    const a = +m[1], z = m[2] ? +m[2] : FILM.length - 1;
    return r.fulfill({ status: 206, contentType: 'video/webm', headers: { 'accept-ranges': 'bytes', 'content-range': `bytes ${a}-${z}/${FILM.length}` }, body: FILM.subarray(a, z + 1) });
  });
  await p.waitForTimeout(300);
  return { p, errs, out, asked };
}
const state = (p) => p.evaluate(() => window.__film.state());
const tapCard = (p) => p.locator('.fmp').first().click();
const plays = (p) => p.waitForFunction(() => window.__film.state().playing && window.__film.state().t > 0.3, null, { timeout: 9000 });

async function withPage(w, h, opt, fn) {
  const s = await serve(), b = await chromium.launch();
  try {
    const x = await page(b, s, w, h, opt);
    if (x.out) { await fn(x); assert.deepStrictEqual(x.errs, []); } // no film in this build: nothing to check
  } finally { await b.close(); s.close(); }
}

for (const [w, h] of [[320, 640], [390, 844], [1280, 800]]) {
  test(`the card and the player fit at ${w}px`, () => withPage(w, h, {}, async ({ p }) => {
    const r = await p.evaluate(() => {
      const c = document.querySelector('#story > li.fmc'), box = (q) => { const x = document.querySelector(q).getBoundingClientRect(); return [x.left, x.right]; };
      return { next: c.nextElementSibling && c.nextElementSibling.id, boxes: [box('.fmk'), box('.fmp')], vw: innerWidth, sw: document.documentElement.scrollWidth,
        order: ['mapbox', 'films', 'story'].map((i) => document.getElementById(i).getBoundingClientRect().top), tall: document.getElementById('films').getBoundingClientRect().height };
    });
    assert.match(r.next || '', /^s-/, 'the link in the timeline is followed by a stop');
    for (const [l, x] of r.boxes) assert.ok(l >= 0 && x <= r.vw + 1, 'inside the screen');
    assert.ok(r.sw <= r.vw + 1, 'the page does not pan sideways');
    assert.ok(r.order[0] < r.order[1] && r.order[1] < r.order[2], 'the films are between the map and the photos');
    assert.ok(r.tall < 110, `the films are one slim line: ${r.tall}`);
    assert.strictEqual(await p.evaluate(() => [...document.querySelectorAll('#films *,.fmk')].flatMap((e) => e.getAnimations({ subtree: true })).filter((x) => x.animationName).length), 0, 'nothing in the films row runs while the page rests');
    await tapCard(p);
    await plays(p);
    const b = await p.evaluate(() => ['.fmst', '.fmbar', '.fmui a', '.fmx'].map((q) => { const x = document.querySelector('#fm ' + q).getBoundingClientRect(); return [x.left, x.top, x.right, x.bottom]; }));
    for (const x of b) assert.ok(x[0] >= -1 && x[1] >= -1 && x[2] <= w + 1 && x[3] <= h + 1, `on screen: ${x}`);
    assert.ok(Math.abs((b[0][2] - b[0][0]) / (b[0][3] - b[0][1]) - 9 / 16) < 0.01, 'the film keeps its shape');
    assert.ok(b[0][2] - b[0][0] >= w - 1 || b[0][3] - b[0][1] >= h - 1, 'the film goes from edge to edge');
    const shown = () => p.evaluate(() => ['.fmtop', '.fmui'].map((q) => getComputedStyle(document.querySelector('#fm ' + q)).opacity));
    await p.mouse.move(w / 2, h / 2);
    await p.evaluate(() => document.activeElement.blur());
    const faded = () => p.waitForFunction(() => ['.fmtop', '.fmui'].every((q) => !document.querySelector('#fm ' + q).getAnimations().length), null, { timeout: 3000 });
    await p.waitForTimeout(3400);
    await faded();
    assert.deepStrictEqual(await shown(), ['0', '0'], 'while it plays, nothing lies over the film');
    await p.locator('#fm .fmst').click();
    await p.waitForTimeout(600);
    await faded();
    assert.deepStrictEqual(await shown(), ['1', '1'], 'a tap brings close, share and the time line back');
  }));
}

for (const [w, h] of [[320, 640], [390, 844], [1280, 800]]) {
  test(`23 countries stay on one line at ${w}px, and open to show them all`, async () => {
    const s = await serve(), b = await chromium.launch();
    try {
      const p = await b.newPage({ viewport: { width: w, height: h } });
      const html = fs.readFileSync(path.join(__dirname, '../../site/index.html'), 'utf8');
      let any = true;
      await p.route('**/_blob/*', (r) => r.fulfill({ status: 200, contentType: 'image/png', body: PIC }));
      await p.route(`http://127.0.0.1:${s.address().port}/`, (r) => r.fulfill({ contentType: 'text/html', body: html.replace(/(<script[^>]*id="data"[^>]*>)([\s\S]*?)(<\/script>)/, (m, a, j, z) => {
        const D = JSON.parse(j), one = Object.values(D.films || {})[0];
        if (one) { D.films = {}; Object.keys(D.countries).concat(Array.from({ length: 23 }, (_, i) => 'x' + i)).slice(0, 23).forEach((k) => { D.films[k] = one; }); } else any = false;
        return a + JSON.stringify(D).replace(/</g, '\\u003c') + z;
      }) }));
      await p.goto(`http://127.0.0.1:${s.address().port}/`);
      if (!any) return;
      const look = () => p.evaluate(() => { const r = document.getElementById('films'), li = [...r.children].filter((x) => x.offsetWidth); return { n: li.length, rows: new Set(li.map((x) => x.offsetTop)).size, last: li[li.length - 1].textContent, sw: document.documentElement.scrollWidth }; });
      let r = await look();
      assert.strictEqual(r.rows, 1, 'one line');
      assert.match(r.last, new RegExp(`^\\+${23 - (r.n - 1)}\\D`), 'the last circle counts the rest');
      assert.ok(r.sw <= w + 1, 'the page does not pan sideways');
      await p.locator('.fmmo').click();
      r = await look();
      assert.strictEqual(r.n, 24, 'every film, and the way back');
      assert.ok(r.sw <= w + 1, 'the page does not pan sideways');
      await p.locator('.fmmo').click();
      assert.strictEqual((await look()).rows, 1, 'one line again');
    } finally { await b.close(); s.close(); }
  });
}

test('a first visit opens with a big card for the newest film; watched or closed, only the circle stays', async () => {
  for (const [w, h] of [[320, 640], [390, 844], [1280, 800]]) {
    await withPage(w, h, {}, async ({ p }) => {
      const r = await p.evaluate(() => { const b = (q) => { const x = document.querySelector(q).getBoundingClientRect(); return { l: x.left, r: x.right, t: x.top, b: x.bottom }; }; return { hi: b('.fmhi'), bt: b('.fmbt'), sw: document.documentElement.scrollWidth }; });
      assert.ok(r.hi.l >= 0 && r.hi.r <= w + 1 && r.sw <= w + 1, 'inside the screen');
      if (h > 700) assert.ok(r.bt.b < h, `Watch the film shows without scrolling at ${w}px`);
      if (w === 1280) await p.locator('.fmhi .fmno').click();
      else { await p.locator('.fmhi .fmgo').click(); await plays(p); await p.locator('#fm .fmx').click(); }
      assert.strictEqual(await p.locator('.fmhi').count(), 0, 'gone');
      await p.reload();
      assert.strictEqual(await p.locator('.fmhi').count(), 0, 'and still gone on the next visit');
      assert.ok(await p.locator('#films .fmp').first().isVisible(), 'the circle stays');
    });
  }
});

test('the big card is there on three different days, then leaves by itself', () => withPage(390, 844, {}, async ({ p }) => {
  const id = await p.evaluate(() => Object.values(window.__film.films).pop().out.en.big);
  const visit = async (days) => { await p.evaluate(([i, d]) => localStorage.setItem('film-card', JSON.stringify({ id: i, days: d })), [id, days]); await p.reload(); return p.locator('.fmhi').count(); };
  assert.strictEqual(await visit(['a', 'b']), 1);
  assert.strictEqual(await visit(['a', 'b', 'c']), 0);
}));

test('a film has a link to send: it opens at the film, waits for a tap, and closes on the page', () => withPage(390, 844, { path: '?film=vietnam' }, async ({ p }) => {
  assert.ok(await p.locator('#fm .fmbig').isVisible(), 'Play is offered');
  assert.strictEqual((await state(p)).playing, false);
  assert.strictEqual(new URL(p.url()).search, '', 'the address is the page again, so a reload does not bring the film back');
  await p.click('#fm .fmst');
  await plays(p);
  await p.evaluate(() => { Object.defineProperty(navigator, 'share', { value: (x) => { window.__shared = x; return Promise.resolve(); }, configurable: true }); });
  await p.locator('#fm .fmsh2').click();
  assert.match((await p.evaluate(() => window.__shared)).url, /\/vietnam$/);
  await p.locator('#fm .fmx').click();
  assert.strictEqual(await p.evaluate(() => document.getElementById('fm').classList.contains('on')), false);
}));

test('a laptop can fill the screen with the film', () => withPage(1280, 800, {}, async ({ p }) => {
  await tapCard(p);
  await plays(p);
  const full = () => p.evaluate(() => !!document.fullscreenElement);
  await p.locator('.fmfs').click();
  await p.waitForFunction(() => document.fullscreenElement && /Exit/.test(document.querySelector('.fmfs').getAttribute('aria-label')));
  await p.locator('.fmfs').click();
  await p.waitForFunction(() => !document.fullscreenElement);
  await p.locator('.fmfs').click();
  await p.waitForFunction(() => document.fullscreenElement);
  await p.locator('.fmx').click();
  await p.waitForFunction(() => !document.fullscreenElement);
  assert.strictEqual(await full(), false);
  assert.strictEqual((await state(p)).playing, false, 'closing stops the film');
}));

test('one tap plays with sound; pause, move along, close, open again', () => withPage(390, 844, {}, async ({ p, out }) => {
  await tapCard(p);
  await plays(p);
  assert.strictEqual(await p.evaluate(() => { const v = document.querySelector('#fm video'); return v.muted || v.volume === 0; }), false, 'with sound');
  assert.match((await state(p)).src, new RegExp(out.en.small), 'a phone starts with the smaller film');
  await p.click('#fm .fmst');
  assert.strictEqual((await state(p)).playing, false, 'a tap pauses');
  assert.ok(await p.locator('#fm .fmbig').isVisible(), 'and offers Play');
  await p.locator('#fm .fmbar').fill('600');
  await p.waitForFunction(() => window.__film.state().t > 10);
  await p.click('#fm .fmst');
  await p.waitForFunction(() => window.__film.state().playing);
  await p.click('#fm .fmx');
  await p.waitForTimeout(300);
  const after = await p.evaluate(() => ({ on: document.getElementById('fm').classList.contains('on'), ov: document.documentElement.style.overflow, src: window.__film.state().src }));
  assert.deepStrictEqual(after, { on: false, ov: '', src: '' }, 'closing gives the page back and stops the download');
  await tapCard(p);
  await plays(p);
  await p.goBack();
  assert.strictEqual(await p.evaluate(() => document.getElementById('fm').classList.contains('on')), false, 'Back closes it');
}));

for (const [w, h] of [[390, 844], [844, 390]]) {
  test(`a tap where Close was, or beside the film, brings the icons back at ${w}x${h}`, () => withPage(w, h, {}, async ({ p }) => {
    await tapCard(p);
    await plays(p);
    const x = await p.locator('#fm .fmx').boundingBox();
    for (const at of [[x.x + x.width / 2, x.y + x.height / 2], [4, 4]]) {
      await p.waitForFunction(() => getComputedStyle(document.querySelector('#fm .fmtop')).opacity === '0', null, { timeout: 6000 });
      await p.touchscreen.tap(...at);
      await p.waitForFunction(() => getComputedStyle(document.querySelector('#fm .fmtop')).opacity === '1', null, { timeout: 2000 });
      assert.ok((await state(p)).playing, 'the film plays on');
    }
    await p.touchscreen.tap(x.x + x.width / 2, x.y + x.height / 2);
    await p.waitForFunction(() => !document.getElementById('fm').classList.contains('on'));
  }));
}

test('the icons stay while a keyboard is on one of them', () => withPage(1280, 800, {}, async ({ p }) => {
  await tapCard(p);
  await plays(p);
  const faded = () => p.evaluate(() => getComputedStyle(document.querySelector('#fm .fmtop')).opacity === '0');
  await p.waitForFunction(() => getComputedStyle(document.querySelector('#fm .fmtop')).opacity === '0', null, { timeout: 6000 });
  await p.keyboard.press('Tab');
  await p.waitForTimeout(3500);
  assert.strictEqual(await faded(), false);
  assert.ok((await state(p)).playing);
  for (let i = 0; i < 8 && await p.evaluate(() => !!document.activeElement.closest('#fm')); i++) await p.keyboard.press('Tab');
  assert.ok(await p.evaluate(() => !document.activeElement.closest('#fm')), 'the keyboard has left the player');
  await p.waitForFunction(() => getComputedStyle(document.querySelector('#fm .fmtop')).opacity === '0', null, { timeout: 6000 });
}));

test('a tap while the film loads stops it: the dots go and Play is back', () => withPage(390, 844, { slow: () => true }, async ({ p }) => {
  await tapCard(p);
  await p.waitForSelector('#fm.wt.ld');
  await p.click('#fm .fmst', { position: { x: 60, y: 200 } });
  await p.waitForSelector('#fm .fmbig', { state: 'visible', timeout: 2000 });
  assert.strictEqual(await p.locator('#fm .fmdt').isVisible(), false);
  await p.waitForTimeout(3500);
  assert.strictEqual(await p.locator('#fm .fmdt').isVisible(), false, 'and it does not start again by itself');
  await p.click('#fm .fmst', { position: { x: 60, y: 200 } });
  await p.waitForSelector('#fm.wt.ld');
}));

test('a slow signal steps down to the light film by itself', () => withPage(390, 844, { slow: (id, o) => id !== o.en.lite }, async ({ p, out }) => {
  await tapCard(p);
  await p.waitForSelector('#fm.wt');
  assert.ok((await p.textContent('#fm .fmwt')).length > 5, 'a screen reader hears it is loading');
  assert.ok(await p.locator('#fm .fmdt i').first().isVisible(), 'and three dots show it');
  await plays(p);
  assert.match((await state(p)).src, new RegExp(out.en.lite));
  assert.strictEqual(await p.locator('#fm .fmwt').isVisible(), false);
}));

test('a laptop starts with the big film and steps down through every size', () => withPage(1280, 800, { slow: (id, o) => id !== o.en.lite }, async ({ p, asked, out }) => {
  await tapCard(p);
  await p.waitForFunction(() => window.__film.state().playing && window.__film.state().t > 0.3, null, { timeout: 14000 });
  assert.deepStrictEqual([...new Set(asked)], [out.en.big, out.en.small, out.en.lite]);
}));

test('photos wait while a film is open, then load', () => withPage(390, 844, {}, async ({ p }) => {
  const seen = [];
  p.on('request', (r) => { if (/_blob/.test(r.url()) && r.resourceType() === 'fetch') seen.push(r.url()); });
  await tapCard(p);
  await plays(p);
  seen.length = 0;
  const got = p.evaluate(() => { const x = [...document.querySelectorAll('.sl[data-k]')].slice(-1)[0]; window.__got = 0; window.__film.photo(x.dataset.k, 'test', 720).then((u) => { window.__got = u ? 1 : -1; }); });
  await got;
  await p.waitForTimeout(700);
  assert.deepStrictEqual([seen.length, await p.evaluate(() => window.__got)], [0, 0], 'nothing asked for while the film plays');
  await p.click('#fm .fmx');
  await p.waitForFunction(() => window.__got === 1);
}));

test('a film that will not load says so', () => withPage(390, 844, { broken: () => true }, async ({ p, asked, out }) => {
  await tapCard(p);
  await p.waitForFunction(() => /did not load/.test(document.querySelector('#fm .fmwt').textContent), null, { timeout: 9000 });
  assert.ok(asked.includes(out.en.lite), 'after trying the light one');
  await p.click('#fm .fmx');
}));

test('Vietnamese readers get the Vietnamese film', () => withPage(390, 844, { before: () => localStorage.setItem('lwr-lang', 'vi') }, async ({ p, out }) => {
  await tapCard(p);
  await plays(p);
  assert.match((await state(p)).src, new RegExp(out.vi.small));
}));

const TRIES = ['Cowboy', 'Brilliant Colors Of The Night', 'I Call This Neverland', 'Instant 0 in the Universe'].map((name, i) => ({ name, by: 'Band ' + i, link: 'https://example.org/' + i, licence: 'CC BY 4.0', out: { start: `${i}a`.repeat(16), midway: `${i}b`.repeat(16) } }));
for (const [w, h] of [[320, 640], [390, 844], [1280, 800]]) {
  test(`songs being tried can be changed while the film plays at ${w}px`, () => withPage(w, h, { tries: TRIES }, async ({ p }) => {
    await tapCard(p);
    await plays(p);
    assert.match((await state(p)).src, /0a0a/);
    await p.locator('#fm .fmbar').fill('500');
    await p.waitForFunction(() => window.__film.state().t > 9);
    await p.locator('#fm .fmso button').nth(3).click();
    await p.waitForFunction(() => /3a3a/.test(window.__film.state().src) && window.__film.state().playing && window.__film.state().t > 9, null, { timeout: 9000 });
    assert.match(await p.textContent('#fm .fmui a'), /Instant 0.*Band 3/, 'the credit follows the song');
    await p.locator('#fm .fmat button').nth(1).click();
    await p.waitForFunction(() => /3b3b/.test(window.__film.state().src) && window.__film.state().playing && window.__film.state().t > 9, null, { timeout: 9000 });
    const r = await p.evaluate(() => ({ sw: document.documentElement.scrollWidth, ui: document.querySelector('#fm .fmui').getBoundingClientRect().bottom, bar: document.querySelector('#fm .fmbar').getBoundingClientRect().top, st: document.querySelector('#fm .fmst').getBoundingClientRect() }));
    assert.ok(r.sw <= w + 1 && r.ui <= h + 1, 'everything fits on the screen');
    assert.ok(Math.abs(r.st.width / r.st.height - 9 / 16) < 0.01, 'the film keeps its shape');
  }));
}

test('a song too short to start midway only plays from its start', () => withPage(390, 844, { tries: [TRIES[0], { ...TRIES[1], out: { start: TRIES[1].out.start } }] }, async ({ p }) => {
  await tapCard(p);
  await plays(p);
  await p.locator('#fm .fmat button').nth(1).click();
  await p.waitForFunction(() => /0b0b/.test(window.__film.state().src) && window.__film.state().playing, null, { timeout: 9000 });
  await p.locator('#fm .fmso button').nth(1).click();
  await p.waitForFunction(() => /1a1a/.test(window.__film.state().src) && window.__film.state().playing, null, { timeout: 9000 });
  assert.equal(await p.locator('#fm .fmat button').count(), 0);
}));
