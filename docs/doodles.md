# Doodles

Small hand-drawn line drawings scattered over the page (Tina's scrapbook brief, 9–10 Dec 2026). They live here in the
repo, are tagged by place and theme, and the build picks the ones that match what we did each day.

## Files

- `familymap/doodles/<name>.svg`: a whole SVG with a 64×64 `viewBox`, colours written as `var(--d1,#f5c518)` so GitHub can
  preview it. The page uses only what is inside `<svg>` and adds the hand-drawn wobble filter (`#rough`).
- `familymap/doodles.json`: one entry per SVG: `countries` (ISO codes from places.json, or `["*"]`), `words` (lower-case
  words or phrases that make it fit a day), optional `anim` (`wob` default, `spin`, `fly`, `hop`, `sway`) and optional
  `days` (dates whose photos show the thing: a doodle with `days` always appears on those days and otherwise only where
  its words match).
- `src/family_site/fm/doodles.py`: `library()` loads and checks them; `pick()` chooses 4 per photo day, up to 6 on a busy one.

## House style

- Outlines: `class="o"` (stroke colour and width come from the page). Lines drawn ON a filled shape (faces, stripes):
  `class="o in"`, so they stay dark. Details that sit on the background (whiskers, rays, steam) stay plain `class="o"`.
- Fills only from the palette: `--d1` lemon, `--d2` peach, `--d3` spa blue, `--d4` coral, `--leaf` scallion, `--dwhite`
  cream, as `style="fill:var(--d1,#f5c518)"`. Flat fills; no gradients, text, images, links or scripts (the build refuses them).
- Simple and friendly, a few strokes, readable at 36 px, not cute or girly. Dashed strokes for motion or routes.
- Dark mode (Matt 10 Dec): outer lines turn cream automatically and `in` lines stay dark. Check both panes of the sheet.

## How picks work

For each photo day the build folds the caption, day name, stop name and line, photo place names and the country name,
then scores each doodle: +20 if the day is in its `days`, +3 per matching word, +2 if it is tied to that country, −5 if
it was used the day before. Doodles tied to other countries are never used. Ties break on a stable hash, so the same
build gives the same page.

How many: at least 4 a day (Matt, 17 Dec: "3–4 minimum, maybe more dependent on what we've done"). Each doodle whose
words appear in the day's caption or day name, or whose `days` include it, counts as something we did; a day with more
than 4 of those gets one doodle per match, up to 6. Laptops show them all down both margins at spread heights; phones
and tablets put them in six fixed spots (`.fp.s0`–`.s5`): under the post on the right, the photo's bottom-left corner,
the gutter by the day's heading, and hanging off the photo's left and right edges. The sidebar/tab-bar icons are doodles too (`map`, `camera`, `plane`, `stamp`).

## Never over text

Doodles are placed by hand-picked CSS, so CI runs `node --test tests/layout/screen-sizes.test.cjs` after the build: it loads the page at every
phone width from 320 to 460 px (all iPhones and Android phones), tablets and laptops, and fails the deploy if the drawn part
of any doodle touches visible text. Run it locally after `uv run build-site` before pushing a template change. Fix a
failure by reserving space (padding beside the text) rather than nudging the doodle a few pixels.

## Over the timeline line

Feed doodles that hang into the gutter cross the timeline line, which is each day's left border. They sit at z-index 4 so they
draw over it (a negative z-index puts them under it). `tests/layout/screen-sizes.test.cjs` fails if one crossing the line is
under it, or if the page is wider than the screen (a wider page pans sideways in the home-screen app; `html` and `body` clip
sideways overflow, so doodles may hang off the edges).

## Stat pictures

The hero stats show a doodle (or flag) to the left of each number: `pack` by days, the flags of the newest three countries (a tap or the mouse opens the full list),
`compass` by km, and one transport doodle per journey type (`aeroplane`, `bus`, `car`, `boat`, `moped`, `train`; emoji if one is
missing). Syne's figures are old-style, so each icon is centred on the short figures (baseline to the top of "0") with a
`translateY(.064em)`. `tests/layout/screen-sizes.test.cjs` (CI, same sizes as above) fails if an icon is more than 1.5 px off
that centre, touches its number, or a stat spills out of its column. Shared sizes and server: `tests/layout/common.cjs`.

## New Year

"Happy 2027!" stands above New Year's Eve in the photo feed with a `popper` doodle (template only, `pick: false`) either side. Both
go off with confetti each time it scrolls into view, and on a tap. The confetti animates `transform` and `opacity` only and is
removed once it has fallen; with reduced motion on there is none. Test: `tests/layout/new-year.test.cjs`.

## Adding a doodle (nightly job step 1b3, or by hand)

1. If nothing in `doodles.json` fits a new place, food, animal or activity (temples at Angkor, elephants or yoga in
   Thailand), draw 1–2 new SVGs in house style. If the day's photos show something specific (a cat, a dragon statue),
   add that date to the doodle's `days`.
2. Add the entries to `doodles.json` with country codes and words that will appear in captions or place names.
3. `uv run doodle-sheet` → open or screenshot `/tmp/doodles.html` and check light and dark.
4. `uv run pytest` and `uv run build-site && uv run check-site`, then commit to `main`.
