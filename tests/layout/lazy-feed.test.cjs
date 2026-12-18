// The feed builds a day's photos after its first only when the day comes near the screen (12 Dec 2026), so the page opens
// as fast in month 12 as in week 2. Every photo must still be reachable: a day far down the page starts with one slide,
// gets all of them when scrolled to (the counter's total), and the full-screen viewer opens on all of them even when it is
// asked for before the day was scrolled to. Fails if a day loses photos or the page builds every slide up front again.
// Run: node --test tests/layout/lazy-feed.test.cjs  (after build-site)
const test = require('node:test');
const assert = require('node:assert');
const { chromium } = require('playwright');
const { serve } = require('./common.cjs');

const total = (post) => { const c = post.querySelector('.cnt'); return c ? +c.textContent.split('/')[1] : 1; };

test('every built photo and video appears exactly once in the feed, including overnight journeys', async () => {
  const s = await serve();
  const b = await chromium.launch();
  try {
    const p = await b.newPage({ viewport: { width: 390, height: 844 } });
    await p.goto(`http://127.0.0.1:${s.address().port}/`);
    const { expected, shown } = await p.evaluate(() => {
      const data = JSON.parse(document.getElementById('data').textContent);
      const expected = data.nodes.flatMap(n => n.photos.map(x => x.file.replace(/\.jpg$/, '')));
      // Clicking the post itself builds its remaining slides without opening the viewer.
      document.querySelectorAll('#story .post').forEach(post => post.click());
      const shown = [...document.querySelectorAll('#story .sl')].map(slide => slide.dataset.k);
      return { expected: expected.sort(), shown: shown.sort() };
    });
    assert.deepStrictEqual(shown, expected);
  } finally { await b.close(); s.close(); }
});

test('days far from the screen wait, and every photo is there once you get to them', async () => {
  const s = await serve();
  const b = await chromium.launch();
  try {
    for (const [w, h] of [[390, 844], [1440, 900]]) {
      const p = await b.newPage({ viewport: { width: w, height: h } });
      await p.goto(`http://127.0.0.1:${s.address().port}/`);
      await p.waitForTimeout(800);
      const st = await p.evaluate((totalSrc) => {
        const total = eval(totalSrc);
        const posts = [...document.querySelectorAll('#story .post')].filter((x) => total(x) > 1);
        return { n: posts.length, waiting: posts.filter((x) => x.querySelector('.car').children.length === 1).length, last: posts.at(-1).id, mid: posts[Math.floor(posts.length / 2)].id };
      }, total.toString());
      assert.ok(st.n > 3, 'needs a few days with more than one photo');
      assert.ok(st.waiting >= st.n / 2, `${w}px: most days should still be waiting at load, ${st.waiting} of ${st.n} are`);
      // scroll to the oldest day: all of its photos appear and the counter still tells the truth
      await p.evaluate((id) => document.getElementById(id).scrollIntoView({ block: 'center' }), st.last);
      await p.waitForFunction((id) => { const r = document.getElementById(id).getBoundingClientRect(); return r.top < innerHeight && r.bottom > 0; }, st.last, { timeout: 8000 }); // the page scrolls smoothly
      await p.waitForTimeout(700);
      const got = await p.evaluate(([id, totalSrc]) => { const x = document.getElementById(id); return [x.querySelector('.car').children.length, eval(totalSrc)(x)]; }, [st.last, total.toString()]);
      assert.strictEqual(got[0], got[1], `${w}px: ${st.last} shows ${got[0]} of its ${got[1]} photos after scrolling to it`);
      // the viewer, opened on a day that has not been scrolled to, has every photo
      const fresh = await b.newPage({ viewport: { width: w, height: h } });
      await fresh.goto(`http://127.0.0.1:${s.address().port}/`);
      await fresh.waitForTimeout(800);
      const v = await fresh.evaluate(async ([id, totalSrc]) => {
        const x = document.getElementById(id), before = x.querySelector('.car').children.length;
        x.querySelector('.sl').click();
        await new Promise((r) => setTimeout(r, 900));
        return { before, inViewer: document.querySelectorAll('#vw .vcar > *').length, want: eval(totalSrc)(x), open: document.getElementById('vw').classList.contains('on') };
      }, [st.last, total.toString()]);
      assert.ok(v.open, `${w}px: viewer opened`);
      assert.strictEqual(v.inViewer, v.want, `${w}px: viewer holds ${v.inViewer} of ${v.want} photos (day had ${v.before} built)`);
      await fresh.close();
      // jumping to the bottom of the page (the Stamps tab) must not build every day on the way past
      const jump = await b.newPage({ viewport: { width: w, height: h } });
      await jump.goto(`http://127.0.0.1:${s.address().port}/`);
      await jump.addStyleTag({ content: '#story .post{margin-bottom:8000px}' }); // as long as the feed will be after a few months
      await jump.waitForTimeout(800);
      await jump.evaluate(() => document.getElementById('stamps').scrollIntoView());
      await jump.waitForTimeout(2500);
      const still = await jump.evaluate((id) => document.getElementById(id).querySelector('.car').children.length, st.mid);
      assert.strictEqual(still, 1, `${w}px: a day in the middle (${st.mid}) was built while the page scrolled past it`);
      await jump.close();
      await p.close();
    }
  } finally { await b.close(); s.close(); }
});
