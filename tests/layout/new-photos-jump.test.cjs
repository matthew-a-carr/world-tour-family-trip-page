// "What's new" goes straight to the new photos, not the start (Matt, 15 Dec 2026): the pill and a new-photo notification
// (which opens /#new=<added>) must land on the day's first new photo, with the carousel on that photo, not on slide 1.
// Run: node --test tests/layout/new-photos-jump.test.cjs  (after build-site)
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');
const { serve } = require('./common.cjs');

// A batch added after the newest day's first photo, so the right answer is not slide 1.
const photos = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '..', 'familymap', 'photos.json'), 'utf8'));
const newest = photos.filter((p) => p.added).map((p) => p.date).sort().at(-1);
const day = photos.filter((p) => p.date === newest).sort((x, y) => (x.taken || '').localeCompare(y.taken || ''));
// Best: the newest batch whose first photo (in the day's taken order) is not the day's first photo, so slide 1 would be wrong.
// When the album has no such batch (a late upload of an early photo), the newest batch still checks the scroll.
const stamps = [...new Set(day.map((p) => p.added).filter(Boolean))].sort().reverse();
const since = stamps.find((t) => day.findIndex((p) => p.added && p.added >= t) > 0) || stamps[0];

const where = (p) => p.evaluate(() => {
  const n = document.querySelector('#story .sl .nb'), post = n && n.closest('.post');
  if (!post) return null;
  const car = post.querySelector('.car'), r = post.getBoundingClientRect();
  return { at: Math.round(car.scrollLeft / car.clientWidth), want: [...car.children].indexOf(n.closest('.sl')),
    onScreen: r.top < innerHeight && r.bottom > 0 };
});

test('the pill and a notification open the first new photo', { skip: !since && 'needs photos with an added time' }, async () => {
  const s = await serve();
  const b = await chromium.launch();
  try {
    for (const [w, h] of [[390, 844], [1440, 900]]) {
      const u = `http://127.0.0.1:${s.address().port}/`;
      // notification tap: a phone that has never visited
      const p = await b.newPage({ viewport: { width: w, height: h } });
      await p.goto(`${u}#new=${since}`);
      await p.waitForTimeout(2000);
      let got = await where(p);
      assert.ok(got, `${w}px: no photo is marked new`);
      assert.ok(got.onScreen, `${w}px: the notification should scroll to the new photos`);
      assert.strictEqual(got.at, got.want, `${w}px: notification opened photo ${got.at + 1}, the first new one is ${got.want + 1}`);
      // the pill, for someone who last looked just before that batch
      const q = await b.newPage({ viewport: { width: w, height: h } });
      await q.goto(u);
      await q.evaluate((t) => localStorage.setItem('lwr-visit', JSON.stringify({ cur: Date.now(), last: Date.parse(t) - 60e3 })), since);
      await q.goto(u);
      await q.waitForTimeout(800);
      await q.click('#shownew');
      await q.waitForTimeout(2000);
      got = await where(q);
      assert.ok(got.onScreen, `${w}px: the pill should scroll to the new photos`);
      assert.strictEqual(got.at, got.want, `${w}px: pill opened photo ${got.at + 1}, the first new one is ${got.want + 1}`);
    }
  } finally { await b.close(); s.close(); }
});
