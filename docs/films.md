# Country films

Every country's film is a small circle in one slim line at the top of the photos, newest first, so the day's photos stay in
charge. The line never grows: what doesn't fit is behind a "+n" circle that opens them all. A film's ring is coloured until it
has been opened on that phone. A link also stays in the timeline, right above that country's newest stop, and sinks with it
like any other post.

The newest film also opens the page as a big card with a short silent trailer and that country's stamp, until it has been
watched or closed, or has been there on three different days. Previews always show it. Each film has its own link to send
(`/vietnam`, written by `build-site`): a chat shows its name and picture, and it opens the page with the film ready to play.
The player's share icon sends that link. The film is the whole screen: close, share and the time line lie over it and fade
away while it plays. One tap plays the film
full screen with sound, and at its end the next country's film is one tap away. It is a finished video, about three minutes long, one per language, so an iPhone plays it like
any other video: the song is inside it, nothing has to be assembled on the phone, and the silent switch doesn't mute it.

| Piece | Where |
|---|---|
| The story | `familymap/films.json`, one per country: `card` (photo ids: the first is the film's picture), `days`, `song`, `towns`, `scenes`, `until` (when we crossed the border: later photos are not counted, and the film may show that same day), `trailer` (`[second, length, top]` for each of the card's moments, cut from the finished English film; `top` slides the square up or down), `share` (three seconds of the trailer for the link's picture), `poster` (a second of the film without words: the picture a link opens on), and `out` (the finished files' R2 ids, written by `--upload`) |
| The way we went | `familymap/film-ways.json`: the real roads, railways, rivers, cable cars and flights of each map scene, written by `--ways` |
| Close-up shapes | `familymap/film-shapes.json`: islands (`land`), stretches of `coast` and rivers (`water`) drawn in detail where the page's coastline is too coarse. Add a country's own from OpenStreetMap (Nominatim gives an island's or river's outline) or Natural Earth |
| The film maker | `src/family_site/film/` (`uv run --group film film …`; needs ffmpeg) |
| Circles, timeline link and player | `familymap/template.html` (`country films`) |
| Tests | `tests/test_film.py` (the stories), `tests/layout/country-film.test.cjs` (circles and player) |

## When

**Only once we have finished the country** (Matt, 23 Dec 2026). A film is made after we leave, from every photo of
the whole stay, and the page shows it only when both are true (`src/family_site/fm/films.py`):

- the route says the day we left is over;
- the film's `days` run up to the day we left.

Anything made earlier is a trial. Previews show trials (`FILMS_PREVIEW=1`, set by CI on every branch but `main`); the real
page never does. `uv run --group film film --due` lists the countries that need their film.

**Only when Matt asks, and live only when he merges** (Matt, 23 Dec 2026: "Claude shouldn't automatically create and
publish this"). For every country:

1. The night after we leave, the nightly job posts one reminder. It makes nothing.
2. Matt says go. The film gets a new thread and its own branch from `main`.
3. The branch has its own preview address, so one country's film never mixes with another's. Changes happen there.
4. When he says go, it is merged through a pull request. That is the only way a film reaches the real page.

Vietnam's film in `films.json` is the trial the look and the song were agreed on. When we have left, it is made again from the start:
all the photos looked at afresh, with Christmas Day and Ben Tre in it, `days` to the day we left, and the numbers and facts
brought up to date.

## The look

One look for every country. Cream paper, and a thin ink line in the paper margin that wobbles gently. A hand-drawn map
carries us from town to town; the picture closes into the town we leave and opens out of the next. Photos are only moved,
scaled and cropped: never recoloured, never drawn on. Words sit on their own strip of paper. No doodles on photos.

The shape of every story:

1. **A cold open**: the best few seconds of the whole trip, before anything is explained. The film ends on the other half of it.
   Then a print or two and the way there.
2. **The map**: the flight or bus in, with the country's name.
3. **The stops**, in the order we went. Real videos and Live Photos first (movement), stills between them.
   Days out get their own close-up map (a loop, a moped day, a boat or cable car ride), just before their first picture.
   When a friend joins us: one picture of us all and a page of prints, with a dry line each. Friends are never named.
4. **Two running jokes**: eight prints landing on the beat (noodles, faces).
5. **The quiet moment** where the song drops: one photo that says it all.
6. **How we got around**: the whole country on one map, and everything we travelled by staying beside its line.
7. **In numbers**: distance, places, days, nights, photos and videos, each with its doodle. The film counts them itself.
8. **Only here**: four facts that belong to this country and these photos (animals met, highest road, longest ride).
   Look each one up or count it; never guess.
9. **The next stop and the credits** (music and OpenStreetMap: the licences need them).

Words are few, dry and factual. No sentiment on screen: the photos and the quiet moment carry it.

## Making the next one

Start when Matt asks (see When), once the last day's photos are on the page, in a new thread and on its own branch.
What to pick, the shape, the words and the song: the `country-film` skill. This page is the commands and the fields.

1. `uv run --group film film kh --sheets --days FIRST LAST` puts every photo and clip on numbered sheets in
   `film-out/sheets/`, with `list.txt` giving each number's id. **Look at all of them.** Funny, full of character or
   beautiful wins; we two are the subject, never strangers or children. No hotel names, prices or tickets in view.
2. **Song**: driven, with good beats and some character, soulful more than polished; no singing, nothing that sounds
   1980s. Vietnam's, "My Baby's Gone", is the one to measure others against. It must be free with no payment or trial, and
   free to use on a public page (see Music rules): mobygratis.com, freemusicarchive.org and archive.org's netlabels have
   them. One with a quiet stretch and a clear lift after it. Check the whole song for voices by splitting it with a
   voice separator; tags miss them. A song from a site that needs a login is kept in the private project folder,
   `family-map/film-songs/`, never in this repo, and `file` is just its name.
   `film --song URL` (or that name) prints its beat (`bp`, `b0`) and how loud every 8 beats are. `use` lists the parts to keep, in beats
   of the original, joined where the loudness either side is alike and always 8 beats apart. `slip` (seconds) lines a
   later part up when the band drifts from an even beat. The first part may start part-way in (`[[32, 348]]`), to put
   the song's quiet stretch under the quiet scenes.
3. **Write the story** in `films.json`; copy Vietnam's and change it. Words: short, only what we did, warm or funny,
   English and Vietnamese. The scenes' `beats` must add up to the beats in `use`; put the biggest moments where the song
   rises, and the quiet moment where it drops. `landed` is the first day in the country: days and nights count from it.
4. `film kh --ways` looks up the roads (OpenStreetMap), railways (Natural Earth) and flights of the map scenes. Give
   `through` points where we took another way; the photos' places by day show it. `familymap/film-ways.json` is committed.
5. `film kh --draft` makes a small, quick version; `film kh --stills 12,40.5` single frames. Watch it all through. Check
   faces aren't cut off, every clip shows its best second, labels don't cover faces, and the route is the way we went.
6. `film kh` makes both languages in full; `film kh --upload` puts them in R2 and writes `out`. Then
   `uv run build-site`, `uv run check-site`, `uv run pytest` and the layout test, push, and give Matt the preview link.

If a photo is added or taken away later the film still plays; make it again only if the change matters.

## Scenes

Each has `beats` (its length) and can have `say` (a paper label: `en`, `vi`), with `say_at` and `say_for` in beats.

| Scene | Fields |
|---|---|
| Shot | `k` photo id. Still: `at` [across, down] the point to keep in view, `to` where the camera ends, `zoom` [start, end]. Moving: `play` the second to start at (plays its video or Live Photo clip, silent), `speed`; `back` (seconds of the clip, 0.6 to 1.5) plays that much forwards and backwards, over and over, like a boomerang |
| Prints | `prints`: 1, 2, 3, 4, 6 or 8 photo ids or `{k, at, zoom}`; `first` and `every` in beats; `title` |
| Flick | `flick`: photos (`{k, at, zoom}`) that land one after another in the same big place: a pile of prints, or with `round` (for bowls) each swapping for the next; `title`; `land` (the beat each lands on) or `every`; `size` [across, down], `y`; `count` numbers them; `after` is written where the number was, at `after_at` |
| Words | `lines`: `{en, vi, beat, size}` |
| Map | `map: 1`, `from`, `to`, `via` (towns on the way), `by` (a doodle's name, or one per leg), `through` ({leg number: [[lat, lon], …]} points on the way), `close` (a close-up: how far in; about 90 for a loop of small places, 300 for an island, 1,000 for a boat trip in a city; above 100 it uses the close-up shapes; `by` `boat` follows the river, `cablecar` goes straight), and a town marked `minor` is named only on close-ups; for the flight in, `far` (how close the map starts), `title`, `under`, `title_beat`. The last map takes `title`, `size`, `credits`, `credits_beat`, and `stay` keeps the bus on it |
| Recap | `recap`: what we travelled by, each `{en, vi, icon, beat}` with `way` (a list of legs `[from, to, by]`, as in the map scenes; `{km}` in the words becomes their length) or `at` (a town), `off` [x, y] how far the doodle rests from its line, `stop` where along it (0 to 1); `towns` to mark; `title` |
| Stats | `stats`: six `{en, vi, icon, n}`, with `n` one of `km`, `places`, `days`, `nights`, `photos`, `videos`; `title`, `first` and `every` in beats |
| Facts | `facts`: four `{en, vi, more: {en, vi}, k, at, zoom}`: a few big words, a line under them and a photo; `title`, `first`, `every` |

Any map can carry the town's name: `title` with `size`, `write` (seconds to write it) and `y`, and `under`, where `{day}` becomes
the day of the stay of `date`. `facts` takes `big`: one at a time with the page
to itself, `every` that many beats. The numbers in `stats` stay on the page as the next ones come (Matt, 25 Dec 2026); `land`
lists the beat each lands on.

How a scene comes in is `cut`: `slide` (the default: the next page slides over from the right and lands on the beat), `up` (from
below), `melt` (a 0.8 s dissolve; for the quiet part) or `cut`. Maps open and close in a circle over 0.85 s, and one map after
another carries straight on.

**Scenes start on a bar or half-bar**: 4, 6, 8, 10 or 12 beats, with the 6s in pairs so the next scene is back on the first beat
of a bar.

**Every word is finished and stays long enough to read.** `Film.reads()` lists each piece of writing with the moment it is all
there and the moment it goes; a scene type that writes something must say so in its own `reads`. If one is cut off or too quick,
`film kh` stops before making anything and says which scene to lengthen, and `tests/test_film.py` fails. Afterwards look at
them all in the finished film: `film kh --lang vi --stills words` saves a picture of each, just before it goes.

## Playing

On a laptop the film takes the whole height, with the controls beside it and a soft glow of its own colours behind, and a button
fills the screen. The film stays upright there too: nearly all our photos are upright, so a wide cut would lose most of each one.

Each film comes in three sizes: `big` 1080 x 1920, `small` 720 x 1280 and `lite` 540 x 960 (under 1 Mbit/s, for weak signal).
Laptops start with the big one and phones with the small one; if nothing plays for a few seconds the player steps down a size, at
the same moment. While a film is open the page's photo downloads wait (`PK.hold`), so a weak signal is all the film's. The controls sit under the film. Pausing, leaving the app
and closing all stop it.

## Trying songs on a preview

`tries` in a country's story is a list of songs (`name`, `by`, `link`, `licence`, and `out`: the R2 ids of the film with
that song from its `start` and, if it is long enough, from `midway`, each with that song's credit on its last page). Previews then show a song
picker under the film; the real page never does. Take `tries` out before the film's pull request is merged.

## Music rules (checked 22 Dec 2026)

- A commercial song can't be put in a video on our page. Apple's previews are 30 seconds, and Spotify forbids setting
  its music to pictures. Instagram can because Meta pays for a licence that covers only its own apps.
- Creative Commons BY songs can be used in full, and cut to fit, as long as the credit is shown: song, writer, licence
  and that it was cut. NC (non-commercial) is fine too, as the page earns nothing. SA (share alike) means the film itself
  must carry the same licence, and its last page says so. Never ND (no changes: setting it to pictures counts as one).
- mobygratis.com songs are free for non-commercial use with a free account, under
  [its own licence](https://mobygratis.com/license-agreement): credit only "mobygratis" and never the musician's name,
  use the song as it is (one unbroken stretch), and take it down if they ask, as they can end the permission at any time.
- Check the licence where the artist or label put it. An upload by somebody else proves nothing (the band's own page may
  say all rights reserved), and archive.org's CC0 uploads of known bands are not theirs to give.
- A small artist may say yes if asked. Keep their written permission, and use `"licence": "Ours, with permission"`.
