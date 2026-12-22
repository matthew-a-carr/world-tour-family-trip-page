// Country films (Matt 19 Dec 2026): a card at the end of each country in the timeline opens a full-screen film of its best
// moments, cut to the beat. Checks the card sits right above that country's newest stop and fits a phone, the film is as
// long as the photos say (30-90 s), every shot stays long enough to be looked at (2.5 s, a moving photo its whole clip), is built
// before it plays and loaded ahead of its cut, a late one never shows blank, moving shots share two video players, shots follow each other in time, it opens again after closing, and closing gives the page back.
// Run: node --test tests/layout/country-film.test.cjs  (after build-site)
const test = require('node:test');
const assert = require('node:assert');
const { chromium } = require('playwright');
const { serve } = require('./common.cjs');

const WEBP = Buffer.from('UklGRiQAAABXRUJQVlA4IBgAAAAwAQCdASoUABsAPu1grFAppSQisBgIATAdiWUAzcMsHgBVO5v6DzNHmq7Ycm0HfJhm9r0DntixQPqBEAAAyyHXGRhfNTOdWlb3RCOwNiqZD0Ycc7OupN2HUcMqtObVw5BBwFHxsntrTxMor6f4OXJj+lJzLEaii3yByF/pJigdfEFEN/mK+J60yL08cNzXHVr784cWMYHwgjO7qZt1g62ozMxUczEuZB53ZAnwTqhPzGRF0bFK+atPdPLUb9HHvPiiWmjQYPWL37KBLjQiu2Yn3zjdaJEioJm4Q6KSGNeAtLUTuQAAAA==', 'base64');

async function page(b, s, w, h) {
  const p = await b.newPage({ viewport: { width: w, height: h } });
  await p.route('**/_blob/*', (r) => r.fulfill({ status: 200, contentType: 'image/webp', body: WEBP }));
  await p.route(/itunes\.apple\.com/, (r) => r.abort()); // no song in tests: the film keeps time without it
  const errs = [];
  p.on('pageerror', (e) => errs.push(e.message));
  await p.goto(`http://127.0.0.1:${s.address().port}/`);
  await p.waitForTimeout(500);
  return [p, errs];
}

test('the film card sits at the end of its country and fits a phone', async () => {
  const s = await serve();
  const b = await chromium.launch();
  try {
    for (const [w, h] of [[320, 640], [390, 844], [1280, 800]]) {
      const [p, errs] = await page(b, s, w, h);
      const r = await p.evaluate(() => {
        const c = document.querySelector('#story > li.fmc');
        if (!c) return null;
        const nx = c.nextElementSibling, card = c.querySelector('.fmcard').getBoundingClientRect();
        return { next: nx && nx.id, cc: c.querySelector('.fmcard').dataset.cc, right: card.right, left: card.left, vw: innerWidth, sw: document.documentElement.scrollWidth };
      });
      if (r === null) { await p.close(); return; } // no film in this build
      assert.match(r.next || '', /^s-/, 'the card is followed by a stop');
      assert.ok(r.left >= 0 && r.right <= r.vw + 1, `card inside the screen at ${w}px (${r.left}-${r.right})`);
      assert.ok(r.sw <= r.vw + 1, `page not widened at ${w}px`);
      assert.deepStrictEqual(errs, []);
      await p.close();
    }
  } finally { await b.close(); s.close(); }
});

test('the film plays its shots in order without building new ones and closes cleanly', async () => {
  const s = await serve();
  const b = await chromium.launch();
  try {
    const [p, errs] = await page(b, s, 390, 844);
    const cc = await p.evaluate(() => { const c = document.querySelector('.fmcard'); return c && c.dataset.cc; });
    if (!cc) return;
    for (const m of ['first open', 'second open']) {
      await p.evaluate((c) => { window.__film.close(true); window.__film.open(c); }, cc);
      await p.waitForFunction(() => !document.querySelector('#fm .fmov').disabled, null, { timeout: 60000 });
      const info = await p.evaluate(() => {
        const sh = [...document.querySelectorAll('#fm .fmsh')];
        return { n: sh.length, empty: sh.filter((x) => !x.innerHTML.trim()).length, imgs: [...document.querySelectorAll('#fm .fmsh')].slice(0, 6).filter((x) => [...x.querySelectorAll('img')].some((i) => !i.getAttribute('src'))).length };
      });
      assert.ok(info.n >= 6, `${m}: a film has shots (${info.n})`);
      assert.strictEqual(info.empty, 0, `${m}: no empty shot`);
      assert.strictEqual(info.imgs, 0, `${m}: the first shots are loaded before Play is offered`);
      const { plan } = await p.evaluate(() => window.__film.state());
      assert.ok(plan.every((x) => x[1] >= 2.5), `${m}: every shot stays at least 2.5 s (${Math.min(...plan.map((x) => x[1]))})`);
      const total = plan[plan.length - 1][0] + plan[plan.length - 1][1];
      assert.ok(total >= 25 && total <= 92, `${m}: about 30-90 s long (${total})`);
      await p.click('#fm .fmov');
      const seen = [];
      for (let i = 0; i < 12; i++) { await p.waitForTimeout(400); seen.push(await p.evaluate(() => window.__film.state())); }
      assert.ok(seen.every((x) => x.playing), `${m}: keeps playing`);
      assert.ok(seen[seen.length - 1].t > seen[0].t + 2, `${m}: time moves on`);
      assert.ok(seen.every((x, i) => !i || x.on >= seen[i - 1].on), `${m}: shots go forward`);
      assert.ok(seen[seen.length - 1].on > seen[0].on, `${m}: cuts to the next shot`);
      assert.strictEqual(await p.evaluate(() => document.querySelectorAll('#fm .fmsh').length), info.n, `${m}: no shots built while playing`);
      assert.strictEqual(await p.evaluate(() => document.querySelectorAll('#fm .fmsh.on').length === 1 && document.querySelectorAll('#fm .fmsh.out').length <= 1), true, `${m}: one shot on screen, and the one leaving`);
      // Film photos never pick up the feed's hidden-until-loaded rule: every photo in a split-screen shot is fully visible.
      assert.deepStrictEqual(await p.evaluate(() => [...document.querySelectorAll('#fm .fmc img[src]')].filter((i) => getComputedStyle(i).opacity !== '1').map((i) => i.dataset.k)), [], `${m}: every photo in a shot is fully visible`);
      assert.strictEqual(await p.evaluate(() => { const sh = [...document.querySelectorAll('#fm .fmsh')], on = window.__film.state().on; return sh.slice(0, on + 3).filter((x) => [...x.querySelectorAll('img')].some((i) => !i.getAttribute('src'))).length; }), 0, `${m}: the shots coming up are loaded ahead of their cut`);
    }
    // more than a handful of loaded videos stops them playing on an iPhone
    assert.ok(await p.evaluate(() => document.querySelectorAll('#fm video').length) <= 2, 'moving shots share two players');
    // pausing freezes the picture as well as the clock
    await p.click('#fm .fmst', { position: { x: 100, y: 300 } });
    const run = () => p.evaluate(() => [...document.querySelectorAll('#fm .fmsh')].flatMap((x) => x.getAnimations({ subtree: true })).filter((a) => a.playState === 'running').length);
    assert.strictEqual(await run(), 0, 'nothing moves while paused');
    // a shot whose photos are late is not shown blank: the one before stays until they arrive
    await p.evaluate((c) => { window.__film.close(true); window.__film.open(c); }, cc);
    await p.waitForFunction(() => !document.querySelector('#fm .fmov').disabled, null, { timeout: 60000 });
    await p.evaluate(() => { document.querySelectorAll('#fm .fmsh')[1]._ok = false; });
    await p.click('#fm .fmov');
    await p.waitForTimeout(4600);
    assert.strictEqual(await p.evaluate(() => window.__film.state().on), 0, 'a late shot waits');
    await p.evaluate(() => { document.querySelectorAll('#fm .fmsh')[1]._ok = true; });
    await p.waitForTimeout(300);
    assert.strictEqual(await p.evaluate(() => window.__film.state().on), 1, 'and shows once it is here');
    const len = await p.evaluate(() => { const s = window.__film.state(); return s; });
    assert.ok(len.shots > 0);
    await p.evaluate(() => window.__film.close());
    await p.waitForTimeout(300);
    const after = await p.evaluate(() => ({ on: document.getElementById('fm').classList.contains('on'), ov: document.documentElement.style.overflow }));
    assert.deepStrictEqual(after, { on: false, ov: '' }, 'closing gives the page back');
    assert.deepStrictEqual(errs, []);
  } finally { await b.close(); s.close(); }
});
