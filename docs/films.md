# Country films

When we leave a country the timeline gets a film card right above that country's newest stop. Tap it and a full-screen
film of the country's best moments plays, cut to the beat of a song (Matt, 19 Dec 2026: "funny and memorable and
incredible photos and memories that we'll look back on and be amazed by"). Prototype: Vietnam.

| Piece | Where |
|---|---|
| Picks, song, beat | `familymap/films.json`: per country code, `cover`, `song` (`name`, `by`, `url`, `link`, `b0` first beat, `bp` seconds per beat, `len`) and `picks` in order: `k` photo file id, `t` = `w` wow (a big 8-beat shot), `f` fun (grouped into split-screen collages), `m` moment (4 beats); optional `tag` label and `ss` start second for a video. |
| Build | `build.py` keeps only picks that are on the page (a film needs 12) and puts them in the page data as `D.films`. |
| Player | `familymap/template.html` (`country films`): card, plan, painter, player. |
| Test | `tests/layout/country-film.test.cjs` |

How it plays:

- **Length follows the photos**: about 1 s for every 12 photos of the country, 30–90 s. The plan stretches or trims shots to fit whole bars.
- **Smooth cuts**: every shot is built and its pictures fetched and decoded before Play is offered; while playing, shots only change opacity and transform, and a shot fades over the last one.
- **Styles**: Anime (each photo painted once in WebGL: Kuwahara smoothing, ink edges, brighter colour; hand-drawn border that "boils"; a doodle per shot), Upbeat (2-beat cuts, clips and Live Photos move), Scrapbook (Polaroids drop on paper with the day and place).
- **Music**: the song's 30 s Apple Music preview, streamed from Apple with a link back to Apple Music, looped on whole bars with the Web Audio clock and faded out at the end. Without sound the film keeps time on its own clock.

Music rules (checked 19 Dec 2026): a commercial song can't be hosted on our page. Apple's preview with a link back is the
prototype; a full song needs MusicKit and a viewer signed in to Apple Music. Spotify's developer policy forbids putting
its music to a slideshow or video. Instagram can use any song because Meta licenses music for use inside its own apps.
Read Apple's MusicKit terms before this goes to production.
