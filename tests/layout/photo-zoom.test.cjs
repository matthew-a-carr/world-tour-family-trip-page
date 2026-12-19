// Pinch to zoom a photo, Instagram style (Matt, 18 Dec 2026: "it zooms the full page and then when you go back to 100% it
// messes up").
//  1. The page itself never zooms: html and body only allow panning (touch-action), so a pinch is never the browser's page zoom.
//  2. Two fingers on a feed photo lift a copy of just that photo above the page, scaled with the fingers; the page and the
//     carousel do not move under it.
//  3. Letting go springs it back into its place, then the copy is gone and the feed is exactly as before (same scroll, same
//     slide, nothing wider than the screen, the viewport still at 1×).
//  4. The same works in the full-screen viewer, and a pinch there never starts the swipe-down-to-close.
// Photos are a small test picture made at run time (no media in the repo).
// Run: node --test tests/layout/photo-zoom.test.cjs  (after build-site)
const test = require('node:test');
const assert = require('node:assert');
const zlib = require('node:zlib');
const { chromium, devices } = require('playwright');
const { serve } = require('./common.cjs');

// a 64×80 PNG (two colours, so a moved copy would show): the page decodes photos from a blob it types as WebP, which only
// sniffed formats like PNG survive (an SVG would not)
const PIC = (() => {
  const W = 64, H = 80, raw = Buffer.alloc((W * 3 + 1) * H);
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) raw.set(y < H / 2 ? [122, 154, 90] : [232, 210, 138], y * (W * 3 + 1) + 1 + x * 3);
  const crcT = Array.from({ length: 256 }, (_, n) => { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; return c >>> 0; });
  const crc = (b) => { let c = ~0; for (const x of b) c = crcT[(c ^ x) & 255] ^ (c >>> 8); return (~c) >>> 0; };
  const chunk = (t, d) => { const l = Buffer.alloc(4), c = Buffer.alloc(4), td = Buffer.concat([Buffer.from(t), d]); l.writeUInt32BE(d.length); c.writeUInt32BE(crc(td)); return Buffer.concat([l, td, c]); };
  const ih = Buffer.alloc(13); ih.writeUInt32BE(W, 0); ih.writeUInt32BE(H, 4); ih.set([8, 2, 0, 0, 0], 8);
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk('IHDR', ih), chunk('IDAT', zlib.deflateSync(raw)), chunk('IEND', Buffer.alloc(0))]);
})();

async function open(b, srv) {
  const ctx = await b.newContext({ ...devices['iPhone 15 Pro'] });
  const p = await ctx.newPage();
  p.errs = [];
  p.on('pageerror', (e) => p.errs.push(e.message));
  await p.route('**/_blob/**', (r) => r.fulfill({ status: 200, contentType: 'image/png', body: PIC }));
  await p.goto(`http://localhost:${srv.address().port}/`);
  await p.addStyleTag({ content: '.a2c{display:none!important}' });
  p.cdp = await ctx.newCDPSession(p);
  p.ctx = ctx;
  return p;
}

// a feed post whose first photo is a loaded still, scrolled to the middle of the screen
const firstPhoto = async (p) => {
  const id = await p.evaluate(() => {
    for (const post of document.querySelectorAll('#story .post')) {
      const f = post.querySelector('.car').children[0];
      if (f && f.querySelector('img') && !f.querySelector('video:not(.lvv)')) { post.scrollIntoView({ block: 'center', behavior: 'instant' }); return post.id; }
    }
    return null;
  });
  assert.ok(id, 'a post with a photo');
  await p.waitForFunction((id) => { const m = document.querySelector('#' + id + ' .sl img'); return m && m.complete && m.naturalWidth > 0; }, id);
  await p.waitForTimeout(300);
  return id;
};

const touch = (p, type, pts) =>
  p.cdp.send('Input.dispatchTouchEvent', { type, touchPoints: pts.map(([x, y], i) => ({ x, y, id: i, radiusX: 5, radiusY: 5, force: 1 })) });

// pinch out from 40 px apart to `to` px apart around (cx, cy), in steps
async function pinch(p, cx, cy, to) {
  await touch(p, 'touchStart', [[cx - 20, cy]]);
  await touch(p, 'touchStart', [[cx - 20, cy], [cx + 20, cy]]);
  for (let i = 1; i <= 8; i++) {
    const h = 20 + ((to / 2 - 20) * i) / 8;
    await touch(p, 'touchMove', [[cx - h, cy], [cx + h, cy]]);
    await p.waitForTimeout(16);
  }
  await p.waitForTimeout(80);
}

const snap = (p) => p.evaluate(() => {
  const im = document.querySelector('.pzim'), bg = document.querySelector('.pzbg');
  const sc = im ? new DOMMatrix(getComputedStyle(im).transform).a : 0;
  return {
    sy: scrollY, sx: scrollX, vv: visualViewport.scale, wide: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    im: !!im, bg: bg ? +getComputedStyle(bg).opacity : 0, sc, hidden: document.querySelectorAll('.pzon').length,
    lefts: [...document.querySelectorAll('#story .car')].slice(0, 40).map((c) => c.scrollLeft),
    vw: document.getElementById('vw').classList.contains('on'),
  };
});

test('the page never zooms, a photo does', async () => {
  const srv = await serve();
  const b = await chromium.launch();
  try {
    const p = await open(b, srv);
    const ta = await p.evaluate(() => [getComputedStyle(document.documentElement).touchAction, getComputedStyle(document.body).touchAction]);
    assert.deepStrictEqual(ta, ['pan-x pan-y', 'pan-x pan-y'], 'html and body allow panning only, no page zoom');

    const id = await firstPhoto(p);
    const r = await p.evaluate((id) => { const q = document.querySelector('#' + id + ' .sl img').getBoundingClientRect(); return { x: q.left + q.width / 2, y: q.top + q.height / 2 }; }, id);
    const before = await snap(p);
    await pinch(p, r.x, r.y, 240);
    const mid = await snap(p);
    assert.ok(mid.im, 'a copy of the photo is lifted above the page');
    assert.ok(mid.sc > 2.5, 'the copy follows the fingers (scale ' + mid.sc + ')');
    assert.ok(mid.bg > 0.3, 'the page behind dims');
    assert.strictEqual(mid.hidden, 1, 'the photo in the feed is hidden while its copy is out');
    assert.strictEqual(mid.sy, before.sy, 'the page does not scroll under a pinch');
    assert.deepStrictEqual(mid.lefts, before.lefts, 'no carousel moves under a pinch');
    assert.strictEqual(mid.vv, 1, 'the browser does not zoom the page');

    await touch(p, 'touchEnd', []);
    await p.waitForTimeout(800);
    const after = await snap(p);
    assert.ok(!after.im && after.hidden === 0, 'the photo springs back and the copy is gone');
    assert.strictEqual(after.sy, before.sy, 'same scroll as before');
    assert.deepStrictEqual(after.lefts, before.lefts, 'every carousel on the same photo as before');
    assert.strictEqual(after.wide, 0, 'nothing wider than the screen');
    assert.strictEqual(after.vv, 1, 'viewport still at 1x');
    assert.ok(!after.vw, 'a pinch never opens the full-screen view');

    // full-screen viewer
    await p.evaluate((id) => document.querySelector('#' + id + ' .sl img').click(), id);
    await p.waitForFunction(() => document.getElementById('vw').classList.contains('on'));
    await p.waitForFunction(() => { const m = document.querySelector('#vw .vs img'); return m && m.complete && m.naturalWidth > 0; });
    await p.waitForTimeout(500);
    const vr = await p.evaluate(() => { const i = Math.round(document.querySelector('#vw .vcar').scrollLeft / innerWidth); const q = document.querySelectorAll('#vw .vs')[i].querySelector('img').getBoundingClientRect(); return { x: q.left + q.width / 2, y: q.top + q.height / 2 }; });
    await pinch(p, vr.x, vr.y + 40, 260);
    const vm = await snap(p);
    assert.ok(vm.im && vm.sc > 2.5, 'the viewer photo zooms with the fingers');
    await touch(p, 'touchEnd', []);
    await p.waitForTimeout(800);
    const va = await snap(p);
    assert.ok(!va.im && va.hidden === 0, 'and springs back');
    assert.ok(va.vw, 'the viewer stays open (a pinch is not a swipe down)');
    assert.deepStrictEqual(p.errs, []);
    await p.ctx.close();
  } finally {
    await b.close();
    srv.close();
  }
});
