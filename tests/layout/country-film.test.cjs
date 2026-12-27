// Country films (docs/films.md): a card at the end of each country in the timeline opens a full-screen player with the
// country's finished film. Checks the card fits, one tap plays it with sound, pause, moving along, the language, a slow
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
async function page(b, s, w, h, { slow = () => false, broken = () => false, tries = null } = {}) {
  const c = await b.newContext({ viewport: { width: w, height: h }, hasTouch: w < 800 });
  const p = await c.newPage(), errs = [], asked = [];
  p.on('pageerror', (e) => errs.push(e.message));
  await p.goto(`http://127.0.0.1:${s.address().port}/`);
  const out = await p.evaluate(() => (typeof D !== 'undefined' && D.films && Object.values(D.films)[0] || {}).out);
  // a preview may offer songs to try: only the test of the picker has them
  await p.evaluate((t) => { if (typeof D !== 'undefined') Object.values(D.films || {}).forEach((f) => { delete f.tries; if (t) f.tries = t; }); }, tries);
  const films = [...(out ? [out.en.big, out.en.small, out.vi.big, out.vi.small] : []), ...(tries || []).flatMap((x) => Object.values(x.out))];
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
const tapCard = (p) => p.locator('.fmcard').first().click();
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
      const c = document.querySelector('#story > li.fmc'), k = c.querySelector('.fmcard').getBoundingClientRect();
      return { next: c.nextElementSibling && c.nextElementSibling.id, l: k.left, r: k.right, vw: innerWidth, sw: document.documentElement.scrollWidth };
    });
    assert.match(r.next || '', /^s-/, 'the card is followed by a stop');
    assert.ok(r.l >= 0 && r.r <= r.vw + 1 && r.sw <= r.vw + 1, 'inside the screen');
    // the card's wobbling line runs only while the card is on screen, so it never takes frames from the photo of the day
    const wobble = () => p.evaluate(() => document.querySelector('.fmcard').getAnimations({ subtree: true }).filter((a) => a.animationName === 'fmboil').map((a) => a.playState));
    await p.evaluate(() => scrollTo(0, 0));
    await p.waitForFunction(() => !document.querySelector('.fmc').classList.contains('on'));
    assert.deepStrictEqual(await wobble(), ['paused', 'paused', 'paused'], 'the line rests off screen');
    await p.locator('.fmcard').first().scrollIntoViewIfNeeded();
    await p.waitForFunction(() => document.querySelector('.fmc').classList.contains('on'));
    assert.deepStrictEqual(await wobble(), ['running', 'running', 'running'], 'and wobbles on screen');
    await tapCard(p);
    await plays(p);
    const b = await p.evaluate(() => ['.fmst', '.fmbar', '.fmui a', '.fmx'].map((q) => { const x = document.querySelector('#fm ' + q).getBoundingClientRect(); return [x.left, x.top, x.right, x.bottom]; }));
    for (const x of b) assert.ok(x[0] >= -1 && x[1] >= -1 && x[2] <= w + 1 && x[3] <= h + 1, `on screen: ${x}`);
    assert.ok(Math.abs((b[0][2] - b[0][0]) / (b[0][3] - b[0][1]) - 9 / 16) < 0.01, 'the film keeps its shape');
    if (w < 900) assert.ok(b[1][1] >= b[0][3] - 1, 'the controls are under the film, not over it');
    else {
      assert.ok(b[1][0] >= b[0][2] - 1 && b[2][0] >= b[0][2] - 1, 'the controls are beside the film, not over it');
      assert.ok(b[0][3] - b[0][1] >= h - 20, 'the film takes the whole height');
    }
  }));
}

test('a laptop can fill the screen with the film', () => withPage(1280, 800, {}, async ({ p }) => {
  await tapCard(p);
  await plays(p);
  const full = () => p.evaluate(() => !!document.fullscreenElement);
  await p.locator('.fmfs').click();
  await p.waitForFunction(() => document.fullscreenElement && /Exit/.test(document.querySelector('.fmfs').textContent));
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
  assert.match((await state(p)).src, new RegExp(out.en.big));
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

test('a slow signal moves to the smaller film by itself', () => withPage(390, 844, { slow: (id, o) => id === o.en.big }, async ({ p, out }) => {
  await tapCard(p);
  await p.waitForSelector('#fm.wt');
  assert.ok((await p.textContent('#fm .fmwt')).length > 5, 'says it is loading');
  await plays(p);
  assert.match((await state(p)).src, new RegExp(out.en.small));
  assert.strictEqual(await p.locator('#fm .fmwt').isVisible(), false);
}));

test('a film that will not load says so', () => withPage(390, 844, { broken: () => true }, async ({ p, asked, out }) => {
  await tapCard(p);
  await p.waitForFunction(() => /did not load/.test(document.querySelector('#fm .fmwt').textContent), null, { timeout: 9000 });
  assert.ok(asked.includes(out.en.small), 'after trying the smaller one');
  await p.click('#fm .fmx');
}));

test('Vietnamese readers get the Vietnamese film', () => withPage(390, 844, {}, async ({ p, out }) => {
  await p.evaluate(() => { LG = 'vi'; });
  await tapCard(p);
  await plays(p);
  assert.match((await state(p)).src, new RegExp(out.vi.big));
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
    assert.ok(r.sw <= w + 1 && r.ui <= h + 1 && r.bar >= r.st.bottom - 1, 'everything fits under the film');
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
