// Every journey on the map shows how we travel (Matt, 11 Dec 2026: the booked Saigon → Phnom Penh bus showed no bus, because
// the map skipped the icon on any leg shorter than 70 px on screen; "make sure it's all sorted going forwards").
// At "Where we are" and "Whole trip", on phones and laptops, every journey with a mode whose line is 26 px or longer on
// screen must have its icon (there and back between the same towns may share one). Shorter ones are drawn where there is room.
// Run: node --test tests/layout/map-icons.test.cjs  (after build-site)
const test = require('node:test');
const assert = require('node:assert');
const { chromium } = require('playwright');
const { serve } = require('./common.cjs');

const SIZES = [[360, 800], [390, 844], [430, 932], [768, 1024], [1280, 800], [1440, 900], [1920, 1080]];
const MIN = 26;

async function icons(p) {
  // the map redraws every frame; wait for a drawing after the view has settled
  await p.waitForFunction(() => window.__mapIcons && window.__mapIcons.legs.length > 0);
  await p.waitForTimeout(400);
  return p.evaluate(() => JSON.parse(JSON.stringify(window.__mapIcons)));
}

function missing(m) {
  const shown = new Set([...m.drawn, ...m.shared]);
  return m.legs.filter((l) => l.len >= MIN && !shown.has(l.id)).map((l) => `${l.id} (${l.mode}, ${l.len} px)`);
}

test('every journey on the map has its transport icon', async () => {
  const srv = await serve();
  const b = await chromium.launch();
  const bad = [];
  try {
    for (const [w, h] of SIZES) {
      const ctx = await b.newContext({ viewport: { width: w, height: h }, reducedMotion: 'reduce' });
      const p = await ctx.newPage();
      const errs = [];
      p.on('pageerror', (e) => errs.push(e.message));
      await p.route('**/_blob/**', (r) => r.fulfill({ status: 404, body: '' }));
      await p.goto(`http://localhost:${srv.address().port}/`);
      await p.locator('canvas').first().scrollIntoViewIfNeeded();
      const now = await icons(p);
      for (const x of missing(now)) bad.push(`${w}x${h} where we are: ${x}`);
      // the regression itself: a short booked overland leg in view gets its icon
      const short = now.legs.filter((l) => l.len >= MIN && l.len < 70);
      for (const l of short) if (![...now.drawn, ...now.shared].includes(l.id)) bad.push(`${w}x${h}: short leg ${l.id}`);
      await p.getByRole('button', { name: 'Whole trip' }).click();
      await p.waitForTimeout(300);
      for (const x of missing(await icons(p))) bad.push(`${w}x${h} whole trip: ${x}`);
      assert.deepStrictEqual(errs, [], `page errors at ${w}x${h}`);
      await ctx.close();
    }
  } finally {
    await b.close();
    srv.close();
  }
  assert.deepStrictEqual(bad, [], 'journeys with no icon:\n' + bad.join('\n'));
});
