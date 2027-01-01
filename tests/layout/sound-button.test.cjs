// The sound button on a video looks like Instagram's: a drawn white speaker, crossed out when silent and with waves when on, in the
// feed and full screen. Checks the drawing always matches the video, and that the area to tap is 44px.
// Run: node --test tests/layout/sound-button.test.cjs  (after build-site)
const test = require('node:test');
const assert = require('node:assert');
const { chromium } = require('playwright');
const { serve } = require('./common.cjs');

test('the sound button shows whether the video is silent', async () => {
  const s = await serve();
  const b = await chromium.launch();
  try {
    const p = await b.newPage({ viewport: { width: 390, height: 844 } });
    await p.goto(`http://127.0.0.1:${s.address().port}/`);
    await p.waitForTimeout(800);
    const ids = await p.evaluate(() => [...document.querySelectorAll('#story .post')]
      .filter((x) => x.querySelector('.car > .sl:first-child video')).slice(0, 2).map((x) => x.id));
    assert.strictEqual(ids.length, 2, 'needs two days that open on a video');
    const look = (sel, vid) => p.evaluate(([q, v]) => {
      const e = document.querySelector(q);
      const shown = (c) => getComputedStyle(e.querySelector(c)).display !== 'none';
      return { muted: document.querySelector(v).muted, cross: shown('.cx'), waves: shown('.wv'), text: e.textContent, label: e.getAttribute('aria-label'), w: e.offsetWidth, h: e.offsetHeight };
    }, [sel, vid]);
    const silent = { muted: true, cross: true, waves: false, text: '', label: 'Sound on', w: 44, h: 44 };
    const on = { ...silent, muted: false, cross: false, waves: true, label: 'Sound off' };
    const feed = (i) => [`#${ids[i]} .snd`, `#${ids[i]} .sl video:not(.lvv)`];
    const tap = (q) => p.evaluate((x) => document.querySelector(x).click(), q);
    const show = async (i) => {
      await p.evaluate((x) => document.getElementById(x).querySelector('.car').scrollIntoView({ block: 'center', behavior: 'instant' }), ids[i]);
      await p.waitForTimeout(500);
    };
    await show(0);
    assert.deepStrictEqual(await look(...feed(0)), silent);
    await tap(feed(0)[0]);
    assert.deepStrictEqual(await look(...feed(0)), on);
    // scrolled away, it goes silent again and the button says so
    await show(1);
    assert.deepStrictEqual(await look(...feed(0)), silent);

    await p.evaluate((i) => document.getElementById(i).querySelector('.sl').click(), ids[1]);
    await p.waitForTimeout(900);
    const vw = ['#vw .vsnd', '#vw .vcar > :first-child video:not(.lvv)'];
    const was = await look(...vw);
    assert.deepStrictEqual(was, was.muted ? silent : on);
    await tap(vw[0]);
    assert.deepStrictEqual(await look(...vw), was.muted ? on : silent);
  } finally { await b.close(); s.close(); }
});
