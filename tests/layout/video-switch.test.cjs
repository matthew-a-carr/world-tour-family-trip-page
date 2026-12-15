// Videos (Matt, 15 Dec 2026: "when I play one and then another it sometimes played the old one / didn't start straight away"):
// a clip streams from /_blob/<id> instead of downloading whole first; opening the viewer pauses every feed video; a clip whose
// viewer was closed or rebuilt never starts playing in the background; only one feed video plays at a time.
// Run: node --test tests/layout/video-switch.test.cjs  (after build-site)
const test = require('node:test');
const assert = require('node:assert');
const { chromium } = require('playwright');
const { serve } = require('./common.cjs');

test('switching videos plays only the one on screen, and streams it', async () => {
  const s = await serve();
  const b = await chromium.launch();
  try {
    const p = await b.newPage({ viewport: { width: 390, height: 844 } });
    // record every play(): which element, and whether it was still on the page
    await p.addInitScript(() => {
      window.__plays = [];
      const play = HTMLMediaElement.prototype.play;
      HTMLMediaElement.prototype.play = function () {
        window.__plays.push({ on: this.isConnected, vw: !!this.closest('#vw'), lv: this.classList.contains('lvv') || !!this.closest('.lvv') });
        return play.call(this).catch(() => {});
      };
    });
    await p.goto(`http://127.0.0.1:${s.address().port}/`);
    await p.waitForTimeout(800);
    const ids = await p.evaluate(() => [...document.querySelectorAll('#story .post')]
      .filter((x) => x.querySelector('.car > .sl:first-child video')).slice(0, 2).map((x) => x.id));
    assert.strictEqual(ids.length, 2, 'needs two days that open on a video');
    const open = async (id) => {
      await p.evaluate((i) => document.getElementById(i).scrollIntoView({ block: 'center', behavior: 'instant' }), id);
      await p.waitForTimeout(700);
      await p.evaluate((i) => document.getElementById(i).querySelector('.sl').click(), id);
      await p.waitForTimeout(900);
    };
    const close = () => p.keyboard.press('Escape');
    // A, close at once (before its clip has loaded), then B
    await open(ids[0]);
    await close();
    await open(ids[1]);
    const st = await p.evaluate(() => ({
      feedPlaying: [...document.querySelectorAll('#story video:not(.lvv)')].filter((v) => !v.paused).length,
      vwSrc: [...document.querySelectorAll('#vw video')].map((v) => v.getAttribute('src') || ''),
      ghost: window.__plays.filter((x) => !x.on && !x.lv).length,
    }));
    assert.strictEqual(st.feedPlaying, 0, 'no feed video may play behind the viewer');
    assert.strictEqual(st.ghost, 0, 'a video that is no longer on the page must never start');
    assert.ok(st.vwSrc.some((u) => u.startsWith('/_blob/')), `the viewer clip should stream from /_blob/, got ${st.vwSrc.join(', ')}`);
    await close();
    await p.waitForTimeout(1200);
    const after = await p.evaluate(() => [...document.querySelectorAll('#story video:not(.lvv)')].filter((v) => !v.paused).length);
    assert.ok(after <= 1, `one feed video at a time, ${after} are playing`);
  } finally { await b.close(); s.close(); }
});
