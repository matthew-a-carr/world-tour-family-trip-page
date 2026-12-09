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
- `src/family_site/fm/doodles.py`: `library()` loads and checks them; `pick()` chooses up to 4 per photo day.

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
build gives the same page. The sidebar/tab-bar icons are doodles too (`map`, `camera`, `plane`, `stamp`).

## Adding a doodle (nightly job step 1b3, or by hand)

1. If nothing in `doodles.json` fits a new place, food, animal or activity (temples at Angkor, elephants or yoga in
   Thailand), draw 1–2 new SVGs in house style. If the day's photos show something specific (a cat, a dragon statue),
   add that date to the doodle's `days`.
2. Add the entries to `doodles.json` with country codes and words that will appear in captions or place names.
3. `uv run doodle-sheet` → open or screenshot `/tmp/doodles.html` and check light and dark.
4. `uv run pytest` and `uv run build-site && uv run check-site`, then commit to `main`.
