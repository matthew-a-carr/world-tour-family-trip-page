# Country films

When we leave a country the timeline gets a film card right above that country's newest stop. Tap it and a full-screen
film of the country's best moments plays, cut to the beat of a song (Matt, 19 Dec 2026: "funny and memorable and
incredible photos and memories that we'll look back on and be amazed by"). Prototype: Vietnam.

| Piece | Where |
|---|---|
| Picks, song, beat | `familymap/films.json`: per country code, `cover`, `songs`, a list of songs in play order (`name`, `by`, `url`, `link`, `b0` first beat, `bp` seconds per beat, `len`; the first sets the beat the shots cut on) and `picks` in order: `k` photo file id, `t` = `w` wow (stays 12 beats, about 3.9 s), `m` moment (8 beats, about 2.6 s), `f` fun (runs of them become split-screens of two, 8 beats, or three, 12 beats); optional `tag`, a short label for a new place (needs Vietnamese, `uv run i18n-todo` lists it). `mv: 1` on a Live Photo makes it a moving shot, with `s` its clip length in seconds: the clip plays once, muted, dissolves back to the photo just before it ends, and the shot stays at least 0.7 s longer than the clip. |
| Build | `build.py` keeps only picks that are on the page (a film needs 12) and puts them in the page data as `D.films`. |
| Player | `familymap/template.html` (`country films`): card, plan, painter, player. |
| Test | `tests/layout/country-film.test.cjs` |

How it plays:

- **Length follows the photos**: about 1 s for every 9 photos of the country, 30–90 s. When the picks run past that, whole shots go (plain singles, from the middle of the longest run of them); a shot is never shortened, so pick about 25–28 shots for an 85 s film.
- **Unhurried moves**: a soft dissolve (0.8 s) for most shots, a push (0.9 s) into a shot with a `tag`, a gentle settle for a moving photo. Each starts 0.4 s before its beat, so it is half done on the beat, and the shot leaving stays underneath until the new one has landed. Photos drift slowly, 6% at most.
- **Whole photos**: an upright photo fills the frame; a wide one on its own is shown whole over its own blurred colours. A wide photo in a split-screen is cropped, so avoid that when faces are at its edges.
- **Quick start, smooth playing**: every shot is built up front; the first six are fetched (phone-sized on a phone) and decoded before Play is offered and the rest load in film order behind them. A shot whose photos haven't arrived at its cut is not shown; the one before it stays on. While playing, shots only change opacity and transform. Pausing, or leaving the app, freezes everything.
- **Two video players** are shared by all moving shots, each loaded one or two moving shots ahead: an iPhone keeps only a handful of videos loaded, and starts one from a script only if a tap once started that same element (Play does).
- **One look** (Matt: no style options, "just one that's the best"; photos never altered): the real photos in a paper margin with a thin hand-drawn line that "boils" round them (never over them), no doodles on the photos, outlined titles, split-screen collages for the fun ones.
- **Music**: a mix of 30 s Apple Music previews, streamed from Apple with a link back to the song playing. Each song runs from its second bar to its last whole bar, sped to the first song's beat (`playbackRate`), and crossfades into the next over one bar on a beat of the film, and the list starts again (crossfaded over a bar) when the film outlasts it. A film with one song loops it without a gap between `la` and `lz`: two points a whole phrase apart where the song sounds the same (found by comparing the spectrum around every pair of beats, then matching the waveform to the sample), so the repeat doesn't jump. Pick songs whose tempo is within a few per cent and whose keys sit together (same key or its relative minor). Without Web Audio, the first song plays in an `<audio>` element, looped on whole bars. The audio session is set to playback so the iPhone silent switch doesn't mute it; if the song won't decode, a plain audio element plays it instead.

Music rules (checked 19 Dec 2026): a commercial song can't be hosted on our page. Apple's preview with a link back is the
prototype; a full song needs MusicKit and a viewer signed in to Apple Music. Spotify's developer policy forbids putting
its music to a slideshow or video. Instagram can use any song because Meta licenses music for use inside its own apps.
Read Apple's MusicKit terms before this goes to production.
