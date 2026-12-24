// Live Photos and the phone tab bar (Matt, 11 Dec 2026: "add tests for this to not regress").
//  1. LIVE badge: top left of the photo, level with the "1/43" counter (same middle, ±1.5 px), never over NEW, inside the photo.
//  2. Press and hold in the feed plays the clip while held and stops on release; a hold never opens the full-screen view
//     (also when held longer than the clip); a quick tap still opens it; tapping the badge plays once; laptop hover plays;
//     the full-screen view plays it on arrival; real video posts still autoplay (the clip <video> is never taken for one).
//     Playing many Live Photos one after another keeps working and never leaves more than ONE clip player on the page
//     (iPhone only lets a page keep a few videos loaded; Matt 11 Dec: it stopped working after a few).
//  3. Android: the floating tab bar ignores the bottom safe-area inset Android Chrome reports for its own nav bar (it sat
//     ~50 px too high); iPhone keeps it. Both float 22 px above the bottom.
// The clip is a tiny test video made with ffmpeg at run time (no media in the repo); photos are served as 404s.
// Run: node --test tests/layout/live-photos.test.cjs  (after build-site)
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { chromium, devices } = require('playwright');
const { ROOT, serve } = require('./common.cjs');

const html = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');
const KEYS = new Set([...html.matchAll(/"lv":"([0-9a-f]{32})"/g)].map((m) => m[1]));
let CLIP = null;
try {
  const f = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'lv-')), 'c.mp4');
  execFileSync('ffmpeg', ['-v', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc=size=360x480:rate=30:duration=2', '-pix_fmt', 'yuv420p', '-c:v', 'libx264', '-movflags', '+faststart', f]);
  CLIP = fs.readFileSync(f);
} catch (e) {
  // no ffmpeg: locally the playback checks are skipped; in CI that must not pass quietly
  if (process.env.CI) throw new Error('ffmpeg is needed for the Live Photo playback tests');
}

async function page(b, srv, dev) {
  const ctx = await b.newContext(dev);
  const p = await ctx.newPage();
  p.errs = [];
  p.on('pageerror', (e) => p.errs.push(e.message));
  await p.route('**/_blob/**', (r) => {
    const k = new URL(r.request().url()).pathname.split('/').pop();
    if (CLIP && KEYS.has(k)) return r.fulfill({ status: 200, contentType: 'video/mp4', body: CLIP });
    return r.fulfill({ status: 404, body: '' });
  });
  await p.goto(`http://localhost:${srv.address().port}/`);
  await p.addStyleTag({ content: '.a2c{display:none!important}' });
  p.ctx = ctx;
  // SLOW=8 runs the page as on a machine 8 times slower (how the late clip start was found, 24 Dec 2026)
  if (process.env.SLOW) await (await ctx.newCDPSession(p)).send('Emulation.setCPUThrottlingRate', { rate: +process.env.SLOW });
  // was the clip still showing just after the page handled the finger lifting? (a clip that runs to its end stops by itself)
  await p.evaluate(() => document.addEventListener('touchend', () => { window.__onAfterRelease = !!document.querySelector('.sl .lvv.on'); }));
  return p;
}

// first post whose showing photo is a Live Photo (and has more than one photo, so it has a counter)
const firstLive = (p) => p.evaluate(() => {
  for (const post of document.querySelectorAll('#story .post')) {
    const f = post.querySelector('.car').children[0];
    if (f.dataset.lv && post.querySelector('.cnt')) { post.scrollIntoView({ block: 'center' }); return post.id; }
  }
  return null;
});
const state = (p, id) => p.evaluate((id) => {
  const f = document.querySelector('#' + id + ' .sl'), v = f.querySelector('.lvv');
  return { on: !!(v && v.classList.contains('on')), viewer: document.getElementById('vw').classList.contains('on') };
}, id);

// Wait for the clip itself, never a fixed time: on a busy CI machine it starts 1 to 2.5 s after the press, not 0.5 s
// (24 Dec 2026: a check after 900 ms failed now and then).
const WAIT = 15000;
const turns = (p, id, on) => p.waitForFunction(([id, on]) => !!document.querySelector('#' + id + ' .sl .lvv.on') === on, [id, on], { timeout: WAIT }).then(() => true, () => false);

test('there are Live Photos on the page', () => {
  assert.ok(KEYS.size > 0, 'no photo has a Live Photo clip (familymap/live.json)');
});

test('LIVE badge and video timer sit top left, level with the photo counter', async () => {
  const srv = await serve();
  const b = await chromium.launch();
  const bad = [];
  try {
    for (const [w, h] of [[320, 700], [360, 800], [390, 844], [430, 932], [768, 1024], [1280, 800], [1920, 1080]]) {
      const p = await page(b, srv, { viewport: { width: w, height: h } });
      const r = await p.evaluate(() => {
        const out = [];
        for (const post of document.querySelectorAll('#story .post')) {
          const c = post.querySelector('.cnt');
          for (const f of post.querySelectorAll('.sl[data-lv],.sl:has(.vlen)')) {
            const a = f.querySelector('.live') || f.querySelector('.vlen');
            if (!a) { out.push('no badge on a Live Photo'); continue; }
            const what = a.classList.contains('live') ? 'LIVE badge' : 'video timer';
            // the photo frame is tilted half a degree (scrapbook), so compare untransformed layout offsets, not screen boxes
            if (Math.abs(a.offsetLeft - 10) > 1 || Math.abs(a.offsetTop - 10) > 1) out.push(`${what} not top left (${a.offsetLeft},${a.offsetTop})`);
            if (c) { const car = f.parentElement, d = (car.offsetTop + a.offsetTop + a.offsetHeight / 2) - (c.offsetTop + c.offsetHeight / 2);
              if (Math.abs(d) > 1.5) out.push(`${what} middle ${d.toFixed(1)} px off the counter`); }
            const ar = a.getBoundingClientRect();
            const nb = f.querySelector('.nb');
            if (nb) { const nr = nb.getBoundingClientRect(); if (nr.top < ar.bottom && nr.bottom > ar.top && nr.left < ar.right && nr.right > ar.left) out.push(`NEW overlaps the ${what}`); }
          }
          if (out.length > 4) break;
        }
        return out;
      });
      r.slice(0, 3).forEach((m) => bad.push(`${w}x${h}: ${m}`));
      if (p.errs.length) bad.push(`${w}x${h}: page error ${p.errs[0]}`);
      await p.ctx.close();
    }
  } finally { await b.close(); srv.close(); }
  assert.deepStrictEqual(bad, []);
});

test('press and hold plays the clip; a hold never opens the full-screen view', { skip: !CLIP && 'no ffmpeg' }, async () => {
  const srv = await serve();
  const b = await chromium.launch();
  try {
    const p = await page(b, srv, devices['iPhone 13']);
    const id = await firstLive(p);
    assert.ok(id, 'no post shows a Live Photo first');
    await p.waitForTimeout(800);
    const bb = await p.locator('#' + id + ' .sl').first().boundingBox();
    const cdp = await p.ctx.newCDPSession(p);
    const x = bb.x + bb.width / 2, y = bb.y + bb.height / 2;
    const touch = (type) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: type === 'touchEnd' ? [] : [{ x, y }] });
    // hold: plays while held, stops on release, no viewer
    await touch('touchStart');
    assert.ok(await turns(p, id, true), 'holding the photo did not play the clip');
    await touch('touchEnd'); await p.waitForTimeout(900);
    assert.strictEqual(await p.evaluate(() => window.__onAfterRelease), false, 'clip kept playing after letting go');
    const s = await state(p, id);
    assert.strictEqual(s.on, false, 'clip started again after letting go');
    assert.strictEqual(s.viewer, false, 'letting go of a hold opened the full-screen view');
    // hold longer than the 2 s clip: still no viewer on release
    await touch('touchStart');
    assert.ok(await turns(p, id, true), 'a second hold did not play the clip');
    assert.ok(await turns(p, id, false), 'clip did not hand back to the photo while still held');
    await touch('touchEnd'); await p.waitForTimeout(900);
    assert.strictEqual((await state(p, id)).viewer, false, 'a hold longer than the clip opened the full-screen view');
    // tapping the badge plays once
    await p.tap('#' + id + ' .sl .live');
    assert.ok(await turns(p, id, true), 'tapping LIVE did not play');
    assert.ok(await turns(p, id, false), 'clip did not hand back to the photo at the end');
    // a quick tap still opens the full-screen view, which plays the Live Photo on arrival and shows its badge
    await p.tap('#' + id + ' .sl', { position: { x: bb.width / 2, y: bb.height / 2 } });
    await p.waitForFunction(() => document.querySelector('#vw.on .lvv.on'), null, { timeout: WAIT }).catch(() => {});
    const v = await p.evaluate(() => {
      const vw = document.getElementById('vw'), car = vw.querySelector('.vcar');
      const f = car.children[Math.round(car.scrollLeft / car.clientWidth)], c = f && f.querySelector('.lvv');
      return { open: vw.classList.contains('on'), badge: getComputedStyle(vw.querySelector('.vlive')).display, on: !!(c && c.classList.contains('on')) };
    });
    assert.deepStrictEqual(v, { open: true, badge: 'flex', on: true });
    assert.deepStrictEqual(p.errs, []);
  } finally { await b.close(); srv.close(); }
});

test('many Live Photos in a row all play, with one shared player', { skip: !CLIP && 'no ffmpeg' }, async () => {
  const srv = await serve();
  const b = await chromium.launch();
  const bad = [];
  try {
    const p = await page(b, srv, devices['iPhone 13']);
    const cdp = await p.ctx.newCDPSession(p);
    const ids = await p.evaluate(() => [...document.querySelectorAll('#story .post')].filter((post) => post.querySelector('.car').children[0].dataset.lv).slice(0, 8).map((x) => x.id));
    assert.ok(ids.length >= 4, 'need a few posts that open on a Live Photo');
    for (const [i, id] of ids.entries()) {
      // scroll until it stays put (posts above settle their height as they come into view)
      for (let k = 0; k < 4; k++) {
        await p.evaluate((id) => document.querySelector('#' + id + ' .sl').scrollIntoView({ block: 'center' }), id);
        await p.waitForTimeout(400);
      }
      const bb = await p.locator('#' + id + ' .sl').first().boundingBox();
      const pt = [{ x: bb.x + bb.width / 2, y: bb.y + bb.height / 2 }];
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: pt });
      if (!await turns(p, id, true)) bad.push(`Live Photo ${i + 1} did not play`);
      // the 2nd, 4th… are let go early (mid-clip), the others play to the end
      if (i % 2 === 0 && !await turns(p, id, false)) bad.push(`Live Photo ${i + 1} did not hand back to the photo`);
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
      await p.waitForTimeout(250);
      const n = await p.evaluate(() => document.querySelectorAll('video.lvv').length);
      if (n > 1) bad.push(`${n} clip players on the page after Live Photo ${i + 1}`);
      if ((await state(p, id)).viewer) bad.push(`Live Photo ${i + 1} opened the full-screen view`);
    }
    await p.waitForFunction(() => !document.querySelector('video.lvv')?.getAttribute('src'), null, { timeout: WAIT }).catch(() => {});
    const left = await p.evaluate(() => { const v = document.querySelector('video.lvv'); return v ? (v.getAttribute('src') || '') : ''; });
    if (left) bad.push('the clip stayed loaded after it finished');
    if (p.errs.length) bad.push('page error ' + p.errs[0]);
  } finally { await b.close(); srv.close(); }
  assert.deepStrictEqual(bad, []);
});

test('laptop: hovering LIVE plays; real video posts still autoplay', { skip: !CLIP && 'no ffmpeg' }, async () => {
  const srv = await serve();
  const b = await chromium.launch();
  try {
    const p = await page(b, srv, { viewport: { width: 1280, height: 800 } });
    const id = await firstLive(p);
    await p.waitForTimeout(800);
    await p.hover('#' + id + ' .sl .live');
    assert.ok(await turns(p, id, true), 'hovering LIVE did not play');
    await p.mouse.move(2, 2); await p.waitForTimeout(800);
    assert.strictEqual((await state(p, id)).on, false, 'moving off LIVE did not stop it');
    // the Live Photo clip <video> must never count as a video post
    const ok = await p.evaluate(() => [...document.querySelectorAll('#story .sl[data-lv]')].every((f) => !f.querySelector('.vlen,.snd')));
    assert.ok(ok, 'a Live Photo got video-post controls');
    assert.deepStrictEqual(p.errs, []);
  } finally { await b.close(); srv.close(); }
});

test('phone tab bar floats 22 px up on Android and iPhone', async () => {
  const srv = await serve();
  const b = await chromium.launch();
  const bad = [];
  try {
    for (const [d, and] of [['Galaxy S24', true], ['Pixel 7', true], ['Galaxy S9+', true], ['iPhone 13', false], ['iPhone 15 Pro Max', false]]) {
      if (!devices[d]) continue;
      const p = await page(b, srv, devices[d]);
      const r = await p.evaluate(() => {
        const j = document.querySelector('.jump').getBoundingClientRect(), cs = getComputedStyle(document.documentElement);
        return { and: document.documentElement.classList.contains('and'), sab: cs.getPropertyValue('--sab').trim(), gap: innerHeight - j.bottom };
      });
      if (r.and !== and) bad.push(`${d}: Android class ${r.and}`);
      if (and && r.sab !== '0px') bad.push(`${d}: bottom inset not ignored (${r.sab})`);
      if (Math.abs(r.gap - 22) > 1) bad.push(`${d}: bar ${r.gap.toFixed(1)} px from the bottom`);
      await p.ctx.close();
    }
  } finally { await b.close(); srv.close(); }
  assert.deepStrictEqual(bad, []);
});
