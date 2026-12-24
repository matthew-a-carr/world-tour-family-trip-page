// Headings and the full-screen title bar.
//  1. Every photo post has a heading: its title or day number, the date and how many photos. Also stops we stayed at for one day.
//  2. Full screen shows only the count, no title or place (Matt, 24 Dec 2026). It ends before Close and stays inside the bar.
//  3. Swiping between photos raises no script error, and the counter is in the page's language.
//  4. The home-screen card stays short on the smallest phones, in Vietnamese too.
// Run: node --test tests/layout/headings-viewer.test.cjs  (after build-site)
const test = require('node:test');
const assert = require('node:assert');
const { chromium, devices } = require('playwright');
const { serve } = require('./common.cjs');

let b, srv;
test.before(async () => { srv = await serve(); b = await chromium.launch(); });
test.after(async () => { await b.close(); srv.close(); });

async function open(width, locale, path = '/') {
  const ctx = await b.newContext({ ...devices['iPhone 15 Pro'], viewport: { width, height: 740 }, locale });
  const p = await ctx.newPage();
  p.errs = [];
  p.on('pageerror', (e) => p.errs.push(e.message));
  await p.route('**/_blob/**', (r) => r.fulfill({ status: 404, body: '' }));
  await p.goto(`http://localhost:${srv.address().port}${path}`);
  return p;
}

test('every photo post has a heading with the day and the photo count', async () => {
  const p = await open(390, 'en-GB');
  const bad = await p.$$eval('#story .post', (posts) => posts
    .filter((x) => !/Day \d+ · .*\d+ (photo|video)/.test((x.querySelector('.dayh') || {}).textContent || '')).map((x) => x.id));
  assert.deepEqual(bad, []);
  await p.context().close();
});

for (const [width, locale] of [[320, 'vi-VN'], [390, 'en-GB'], [440, 'vi-VN']]) {
  test(`full screen shows only the count, clear of Close, and swipes cleanly (${width} px, ${locale})`, async () => {
    const p = await open(width, locale);
    await p.addStyleTag({ content: '.a2c{display:none!important}' });
    const id = await p.evaluate(() => {
      const x = [...document.querySelectorAll('#story .post')].find((x) => x.querySelector('.cnt') && +x.querySelector('.cnt').textContent.split('/')[1] > 3);
      x.querySelector('.dayh').firstChild.textContent = 'A long day title that goes on well past the edge of any phone screen there is';
      x.scrollIntoView({ block: 'center', behavior: 'instant' });
      return x.id;
    });
    await p.waitForTimeout(500);
    await p.locator(`#${id} .sl`).first().click();
    await p.waitForSelector('#vw .vtop small:not(:empty)', { state: 'visible' });
    const bar = () => p.evaluate(() => {
      const r = (s) => { const x = document.querySelector('#vw ' + s).getBoundingClientRect(); return { l: x.left, r: x.right, t: x.top, b: x.bottom }; };
      return { bar: r('.vtop'), small: r('.vtop small'), x: r('.vx'), text: document.querySelector('#vw .vtop small').textContent, title: document.querySelector('#vw .vtop').textContent };
    });
    for (let k = 0; k < 3; k++) {
      await p.waitForTimeout(700);
      const m = await bar();
      assert.ok(m.small.r <= m.x.l, `the count runs under Close: ${JSON.stringify(m)}`);
      assert.ok(m.small.t >= m.bar.t && m.small.b <= m.bar.b, `the count is cut off by the bar: ${JSON.stringify(m)}`);
      assert.doesNotMatch(m.title, /A long day title/);
      assert.match(m.text, locale === 'vi-VN' ? new RegExp(`${k + 1}/\\d+`) : new RegExp(`${k + 1} of \\d+`));
      await p.evaluate(() => { const c = document.querySelector('#vw .vcar'); c.scrollLeft += c.clientWidth; });
    }
    assert.deepEqual(p.errs, []);
    await p.context().close();
  });
}

for (const locale of ['vi-VN', 'en-GB']) {
  test(`the home-screen card is short on a 320 px phone (${locale})`, async () => {
    const p = await open(320, locale, '/?a2hs=safari');
    const h = await p.locator('.a2c').evaluate((e) => e.getBoundingClientRect().height);
    assert.ok(h > 0 && h <= 150, `card is ${h} px tall`);
    await p.context().close();
  });
}
