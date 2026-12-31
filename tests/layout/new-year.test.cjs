// "Happy 2027!" above New Year's Eve in the feed (docs/doodles.md): the poppers go off as it scrolls into view and on a tap, the
// confetti is gone again afterwards, nobody who asked for less motion gets any, and it fits every phone in both languages.
// Run: node --test tests/layout/new-year.test.cjs  (after build-site)
const test = require('node:test');
const assert = require('node:assert');
const { chromium } = require('playwright');
const { serve } = require('./common.cjs');

async function withPage(opt, fn) {
  const s = await serve(), b = await chromium.launch();
  try {
    const c = await b.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, ...opt });
    const p = await c.newPage(), errs = [];
    p.on('pageerror', (e) => errs.push(e.message));
    await p.goto(`http://127.0.0.1:${s.address().port}/`);
    await p.waitForSelector('.ny', { state: 'attached' });
    await fn(p);
    assert.deepStrictEqual(errs, []);
  } finally { await b.close(); s.close(); }
}
const bits = (p) => p.locator('.ny .cf').count();
const show = (p) => p.evaluate(() => { const e = document.querySelector('.ny'); scrollTo({ top: e.getBoundingClientRect().top + scrollY - innerHeight * 0.4, behavior: 'instant' }); });
const popped = (p) => p.waitForFunction(() => document.querySelectorAll('.ny .cf').length > 0, null, { timeout: 5000 });
const cleared = (p) => p.waitForFunction(() => !document.querySelector('.ny .cf') && !document.querySelector('.ny.bang'), null, { timeout: 9000 });

test('the poppers go off on scrolling to it, clear up, and go off again on a tap', () => withPage({}, async (p) => {
  assert.strictEqual(await bits(p), 0, 'nothing before it is seen');
  assert.ok(await p.evaluate(() => document.querySelector('.ny').nextElementSibling.id.endsWith('-2026-12-31')), "it stands above New Year's Eve");
  await show(p);
  await popped(p);
  const moves = await p.evaluate(() => [...new Set(document.querySelector('.ny').getAnimations({ subtree: true }).flatMap((a) => a.effect.getKeyframes().flatMap((k) => Object.keys(k))))].filter((k) => !['offset', 'computedOffset', 'easing', 'composite'].includes(k)).sort());
  assert.deepStrictEqual(moves, ['opacity', 'transform']);
  await cleared(p);
  assert.strictEqual(await p.evaluate(() => document.querySelector('.ny').getAnimations({ subtree: true }).length), 0, 'at rest nothing runs');
  await p.locator('.ny').click();
  await popped(p);
}));

test('no confetti with reduced motion', () => withPage({ reducedMotion: 'reduce' }, async (p) => {
  await show(p);
  await p.waitForTimeout(800);
  await p.locator('.ny').click();
  assert.strictEqual(await bits(p), 0);
}));

for (const lang of ['English', 'Tiếng Việt']) {
  test(`the greeting is clear of the poppers and the screen edges in ${lang}`, () => withPage({}, async (p) => {
    await p.locator('#lang').getByText(lang).click();
    await p.waitForSelector('.ny', { state: 'attached' });
    assert.match(await p.locator('.ny b').innerText(), lang === 'English' ? /^Happy 2027!$/ : /^Chúc mừng\s2027!$/);
    for (const width of [320, 360, 390, 440, 768, 1280]) {
      await p.setViewportSize({ width, height: 800 });
      const [l, t, r] = await p.evaluate(() => [...document.querySelector('.ny').children].map((e) => { const x = e.getBoundingClientRect(); return [x.left, x.right]; }));
      assert.ok(l[0] >= 0 && l[1] <= t[0] && t[1] <= r[0] && r[1] <= width, `${width}px: ${JSON.stringify([l, t, r])}`);
      assert.ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${width}px: no sideways scroll`);
    }
  }));
}
