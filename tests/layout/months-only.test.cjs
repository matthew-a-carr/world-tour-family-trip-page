// Stops to come show only a month, and where we are says "Now" (Matt, 24 Dec 2026): no days and no countdown, on the
// cards, the whole list, the map pop-up and the tour, in both languages. Next and the cards don't say how we'll get there. Also
// with a phone's clock a day either side of the build (time zones, or a page left open overnight): no errors, no "NaN" or "undefined".
// Run: node --test tests/layout/months-only.test.cjs  (after build-site)
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');
const { ROOT, serve } = require('./common.cjs');

const built = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8').match(/"built":"(\d{4}-\d\d-\d\d)"/)[1];
const MONTH = { en: /^(Around )?[A-Z][a-z]{2} 20\d\d$/, vi: /^(\D+ )?tháng \d{1,2}\/20\d\d$/i };

for (const lang of ['en', 'vi']) for (const shift of [-1, 0, 1]) {
  test(`${lang}, clock ${shift} days from the build: only months ahead`, async () => {
    const srv = await serve();
    const b = await chromium.launch();
    try {
      const p = await (await b.newContext({ viewport: { width: 390, height: 844 }, reducedMotion: 'reduce' })).newPage();
      const errs = [];
      p.on('pageerror', (e) => errs.push(e.message));
      await p.clock.setFixedTime(new Date(Date.parse(`${built}T05:00:00Z`) + shift * 864e5));
      await p.addInitScript((l) => localStorage.setItem('lwr-lang', l), lang);
      await p.route('**/_blob/**', (r) => r.fulfill({ status: 404 }));
      await p.goto(`http://localhost:${srv.address().port}/`, { waitUntil: 'load' });
      const got = await p.evaluate(() => {
        const t = (s) => [...document.querySelectorAll(s)].map((e) => e.textContent.trim());
        return { cards: t('#upnext .when'), ahead: t('#ahead li > span:last-child'),
          next: (document.querySelector('#next').lastChild || {}).textContent || '',
          here: t('#story li.here .when')[0] || '', all: document.body.innerText, stamps: t('#stamps .st:not(.in) small') };
      });
      assert.ok(got.cards.length && got.ahead.length, 'there are stops ahead');
      for (const w of [got.next, ...got.cards, ...got.ahead, ...got.stamps]) assert.match(w, MONTH[lang], w);
      assert.doesNotMatch(got.here, /\d/);
      assert.doesNotMatch(got.all, /NaN|undefined|Invalid/);
      // the tour, on its last stop (always one to come)
      await p.click('#replay');
      await p.click('#tcap [data-t=play]'); // pause: the slider is only for a paused tour
      await p.evaluate(() => { const s = document.querySelector('.tscrub'); s.value = s.max; s.dispatchEvent(new Event('input')); });
      const cap = await p.textContent('#tcap .tc small');
      assert.match(cap.split(' · ')[0], MONTH[lang], cap);
      assert.deepStrictEqual(errs, []);
    } finally { await b.close(); srv.close(); }
  });
}
