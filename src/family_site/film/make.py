"""Make a country's film from its story in familymap/films.json (docs/films.md says how a story is written).

    uv run --group film film vn --sheets               every photo and clip on numbered sheets, to write the story from
    uv run --group film film --song URL                a song's beat and how it rises and falls
    uv run --group film film vn                        both languages, full size, into film-out/
    uv run --group film film vn --draft                quick look: small, 10 frames a second, English
    uv run --group film film vn --stills 12,40.5,90    single frames, to check the look
    uv run --group film film vn --ways                 look up the real roads, railways and flights of its maps
    uv run --group film film --due                     countries we have left that still need their film
    uv run --group film film vn --upload               put the finished files in R2 and their ids in films.json

Photos and clips come from the page's own media; the song from its composer's site. Nothing is recoloured.
"""

import argparse
import hashlib
import json
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

import cv2
import numpy as np

from family_site import r2
from family_site.film import atlas, look, media, scenes, survey, ways
from family_site.film.look import H, W
from family_site.fm.build import ict_today
from family_site.fm.films import due
from family_site.paths import DATA, REPO

FILMS = DATA / "films.json"
OUT = REPO / "film-out"
SOFT, ROUND, SLIDE = 0.8, 0.85, 0.5  # seconds a dissolve, a circle and a slide take


class Film:
    def __init__(self, cc: str, lang: str, fps: int = 30):
        self.cc, self.lang, self.fps = cc, lang, fps
        self.story = json.loads(FILMS.read_text())[cc]
        s = self.story["song"]
        self.b0, self.bp = s["b0"], s["bp"]
        stops = json.loads((DATA / "places.json").read_text())["stops"]
        self.towns = {
            k: dict(v, at=v.get("at") or [stops[v["stop"]]["lat"], stops[v["stop"]]["lon"]])
            for k, v in self.story["towns"].items()
        }
        self.scenes, self.starts, self.captions = [], [], []
        beat = 0.0
        for spec in self.story["scenes"]:
            sc = scenes.KINDS[scenes.kind(spec)](spec, self)
            sc.len = spec["beats"] * self.bp
            if spec.get("say"):
                a = beat + spec.get("say_at", 0.5)
                self.captions.append((self.sec(a), self.sec(a + spec.get("say_for", spec["beats"] - 0.7)), spec["say"]))
            self.scenes.append(sc)
            self.starts.append(self.sec(beat) if beat else 0.0)
            beat += spec["beats"]
        self.beats, self.length = beat, self.sec(beat)

    def sec(self, beat: float) -> float:
        return self.b0 + beat * self.bp

    # ---- what scenes ask of the film ----
    def say(self, x: dict | None, **numbers) -> str:
        return x[self.lang].format(**numbers) if x else ""

    def town(self, k: str) -> np.ndarray:
        return atlas.proj(*self.towns[k]["at"])

    def town_name(self, k: str) -> str:
        return self.say(self.towns[k])

    def country_view(self, pad: float = 0.13) -> atlas.View:
        main = max(atlas.outline(self.cc), key=len)
        return atlas.fit([main, *(self.town(k)[None] for k, v in self.towns.items() if not v.get("away"))], pad)

    def title_view(self) -> atlas.View:
        """The whole country, with the top of the frame left free for words."""
        v = self.country_view()
        s = v.s * 0.86
        return atlas.View(v.c - (0, 130 / s), s)

    def way(self, spec: dict) -> tuple[np.ndarray, list[float]]:
        """The line of one map scene, through any `via` towns, and where along it (0..1) each new leg starts."""
        known = ways.saved()
        lines = []
        for a, b, by, _ in ways.legs(spec):
            line = known.get(ways.key(a, b, by))
            p = np.array([atlas.proj(*x) for x in line]) if line else atlas.arc(self.town(a), self.town(b), 0.12)
            lines.append(p)
        size = [float(np.hypot(*np.diff(x, axis=0).T).sum()) for x in lines]
        whole = np.vstack(lines)
        far = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(whole, axis=0).T))])
        even = np.linspace(0, far[-1], 700)
        line = np.stack([np.interp(even, far, whole[:, 0]), np.interp(even, far, whole[:, 1])], 1)
        return line, [sum(size[: i + 1]) / sum(size) for i in range(len(size) - 1)]

    def legs(self, upto) -> list:
        return [s for s in self.scenes[: self.scenes.index(upto)] if isinstance(s, scenes.Map)]

    def travelled(self, m) -> list[np.ndarray]:
        """The ways already gone on this side of the world; the long flight in would only cross the towns."""
        return [self.way(s.spec)[0] for s in self.legs(m) if not s.spec.get("far")]

    def seen(self, m) -> list[tuple[str, np.ndarray]]:
        ks = [m.spec["from"]]
        ks += [k for s in self.legs(m) for k in (*s.spec.get("via", []), s.spec["to"])]
        close = m.spec.get("close", 0) > 40  # small places are named only on a close-up map
        return [(k, self.town(k)) for k in dict.fromkeys(ks) if close or not self.towns[k].get("minor")]

    def line(self, a: str, b: str, by: str) -> np.ndarray:
        """One leg as it was travelled, in map units, with its points evenly spaced."""
        return self.way({"from": a, "to": b, "by": by})[0]

    def km(self, a: str, b: str, by: str) -> int:
        return ways.saved()["km"][ways.key(a, b, by)]

    def day(self, date_: str) -> int:
        """Which day of the stay a date was; the day we landed is day 1."""
        return (date.fromisoformat(date_) - date.fromisoformat(self.story["landed"])).days + 1

    def num(self, n: int) -> str:
        """1,234 in English, 1.234 in Vietnamese."""
        return f"{n:,}".replace(",", "." if self.lang == "vi" else ",")

    def facts(self) -> dict[str, int]:
        """The country in numbers, from the page's own data, so a later cut brings them up to date."""
        a, b = self.story["landed"], self.story["days"][1]
        days = (date.fromisoformat(b) - date.fromisoformat(a)).days
        # on the day we leave, only what was taken before the border (`until`) belongs to this country
        first, until = self.story["days"][0], self.story.get("until", b + "T99")
        mine = [p for p in media.photos().values() if first <= p["date"] and p["taken"] < until and not p.get("hide")]
        stops = [
            s
            for s in json.loads((DATA / "route.json").read_text())["stops"]
            if "first" in s and s["last"] >= a and s["first"] < b
        ]
        legs = [x for s in self.story["scenes"] if s.get("map") and not s.get("far") for x in ways.legs(s)]
        inside = [x[:3] for x in legs if not any(self.towns[k].get("away") for k in x[:2])]
        return {
            "km": round(sum(self.km(*x) for x in inside), -2),
            "days": days + 1,
            "nights": days,
            "places": len({s["place"] for s in stops if s["place"] not in ("Night train", "Night bus")}),
            "photos": sum(not p.get("pv") for p in mine),
            "videos": sum(bool(p.get("pv")) for p in mine),
        }

    def reads(self) -> list[tuple[str, float, float]]:
        """Every piece of writing in the film: the words, from when they can be read whole, and until when."""
        out = [(self.say(x), a + 0.55, b - 0.35) for a, b, x in self.captions]
        for i, (sc, start) in enumerate(zip(self.scenes, self.starts, strict=True)):
            how, d = self.change(i + 1) if i + 1 < len(self.scenes) else ("melt", 2.4)
            goes = sc.len - d * (0.8 if how in ("slide", "up") else 0.5)  # the change to the next scene has begun
            for x, a, b in sc.reads():
                out.append((x[self.lang], start + a, start + min(b, goes)))
        return sorted(out, key=lambda x: x[1])

    def unread(self) -> list[str]:
        """Writing that is cut off before it is all there, or gone before it can be read."""
        out = []
        for words, a, b in self.reads():
            text = " ".join(words.split())
            need = 1.0 if len(text) < 12 else min(3.0, 0.5 + 0.05 * len(text))
            if b - a < need - 0.01:
                out.append(f"{self.lang} {a:.1f} s: {text!r} can be read for {max(0.0, b - a):.1f} s, needs {need:.1f}")
        return out

    # ---- drawing ----
    def lead(self, spec: dict) -> float:
        """How long before its own start a scene can already be on screen."""
        return SOFT / 2

    def change(self, i: int) -> tuple[str, float]:
        """How scene i comes in: (kind, seconds)."""
        a, b = self.scenes[i - 1], self.scenes[i]
        if isinstance(a, scenes.Map) and not isinstance(b, scenes.Map):
            return "open", ROUND
        if isinstance(b, scenes.Map) and isinstance(a, scenes.Shot | scenes.Prints) and not b.spec.get("far"):
            return "close", ROUND
        how = b.spec.get("cut", "cut" if isinstance(a, scenes.Map) and isinstance(b, scenes.Map) else "slide")
        return how, {"melt": b.spec.get("soft", SOFT), "cut": 0.0}.get(how, SLIDE)

    def frame(self, t: float) -> np.ndarray:
        n = round(t * self.fps * 30 / self.fps)
        i = max(k for k, s in enumerate(self.starts) if s <= t + 1e-9)
        img = None
        for j in (i, i + 1):  # is a change under way?
            if 0 < j < len(self.scenes):
                how, d = self.change(j)
                early = 0.8 if how in ("slide", "up") else 0.5  # a slide lands on the beat, the others straddle it
                u = (t - (self.starts[j] - early * d)) / d if d else -1
                if 0 <= u < 1:
                    img = self.mix(
                        how, u if how in ("melt", "slide", "up") else look.ease(u), self.show(j - 1, t, n), j, t, n
                    )
                    break
        img = self.show(i, t, n) if img is None else img
        for a, b, x in self.captions:
            if a <= t <= b:
                u = min(look.out((t - a) / 0.55), look.out((b - t) / 0.35))
                s = look.label(self.say(x))
                tilt = -1.6 if len(x["en"]) % 2 else 1.2
                look.lay(img, s, look.place(s, W / 2, x.get("y", 1610) + 46 * (1 - u), 1, tilt), u)
        if t < 0.7:
            img = cv2.addWeighted(look.paper(), 1 - t / 0.7, img, t / 0.7, 0)
        left = self.length - t
        if left < 1.2:
            img = cv2.addWeighted(look.paper(), 1 - left / 1.2, img, left / 1.2, 0)
        return img

    def show(self, i: int, t: float, n: int) -> np.ndarray:
        s = self.scenes[i]
        for k in list(self.live):
            if k < i - 1:
                self.live.pop(k).done()
        if i not in self.live:
            s.ready()
            self.live[i] = s
        return s.draw(t - self.starts[i], n)

    live: dict

    def mix(self, how: str, u: float, old: np.ndarray, j: int, t: float, n: int) -> np.ndarray:
        new = self.show(j, t, n)
        if how == "melt":
            u = u * u * (3 - 2 * u)
            return cv2.addWeighted(old, 1 - u, new, u, 0)
        if how in ("slide", "up"):
            return look.slide(old, new, u, how == "up")
        # a hand-cut circle: a shot opens from its town on the map, or closes into the one we leave
        m = self.scenes[j - 1] if how == "open" else self.scenes[j]
        inner, outer = (new, old) if how == "open" else (old, new)
        c = m.spot("to" if how == "open" else "from", t - self.starts[j - 1 if how == "open" else j])
        yy, xx = np.ogrid[:H, :W]
        dx, dy = (xx - c[0]).astype("f4"), (yy - c[1]).astype("f4")
        d = np.sqrt(dx * dx + dy * dy)
        far = math_far(c)
        r = (u if how == "open" else 1 - u) * far * 1.04
        ang = np.arctan2(dy, dx) if r < far else 0
        r = r * (1 + 0.012 * np.sin(5 * ang + n // look.BOIL) + 0.008 * np.sin(11 * ang))
        a = np.clip(r - d, 0, 1).astype("f4")
        ring = np.clip(6 - np.abs(d - r), 0, 1).astype("f4") * (0.0 if u in (0, 1) else 1.0)
        img = cv2.blendLinear(inner, outer, a, 1 - a)
        ink = np.full_like(img, look.INK)
        return cv2.blendLinear(ink, img, ring, 1 - ring)


def math_far(c: np.ndarray) -> float:
    return max(float(np.hypot(x - c[0], y - c[1])) for x in (0, W) for y in (0, H))


def encode(path: Path, size: tuple[int, int], fps: int, crf: int, rate: str, preset: str) -> subprocess.Popen:
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}"]
    cmd += ["-r", str(fps), "-i", "-", "-vf", f"scale={size[0]}:{size[1]}:flags=area,format=yuv420p"]
    cmd += ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]
    cmd += ["-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-maxrate", rate, "-bufsize", "12M"]
    cmd += ["-g", str(fps * 2), str(path)]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def part(job: tuple) -> Path:
    """Draw the frames from a to b of one language into a piece of silent video."""
    cc, lang, fps, a, b, path, size, crf, rate, preset = job
    cv2.setNumThreads(1)
    f = Film(cc, lang, fps)
    f.live = {}
    p = encode(path, size, fps, crf, rate, preset)
    for n in range(a, b):
        p.stdin.write(f.frame(n / fps).tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError("ffmpeg failed")
    return path


def cuts(f: Film, pieces: int) -> list[int]:
    """Frames to split the work at: scene starts, clear of any change between scenes."""
    total = round(f.length * f.fps)
    mid = [round((f.starts[i] + f.scenes[i].len / 2) * f.fps) for i, s in enumerate(f.scenes) if still_scene(s)]
    want = [total * k / pieces for k in range(1, pieces)]
    return sorted({0, total, *(min(mid, key=lambda m: abs(m - w)) for w in want)})


def still_scene(s) -> bool:
    """A piece can start in the middle of a photo, not of a clip or of prints landing."""
    return isinstance(s, scenes.Map) or (isinstance(s, scenes.Shot) and s.spec.get("play") is None)


def make(cc: str, lang: str, draft: bool, jobs: int) -> list[Path]:
    fps = 10 if draft else 30
    f = Film(cc, lang, fps)
    if f.unread():
        raise SystemExit("give these scenes more beats, or the words an earlier start:\n" + "\n".join(f.unread()))
    OUT.mkdir(exist_ok=True)
    song = OUT / f"{cc}.wav"
    secs = media.song(f.story["song"], song)
    if abs(secs - f.length) > 0.05:
        raise SystemExit(f"the song is {secs:.1f} s and the story {f.length:.1f} s: make their beats match")
    size, crf, rate, preset = ((432, 768), 27, "2M", "veryfast") if draft else ((1080, 1920), 22, "4500k", "medium")
    c = cuts(f, jobs * 2 if jobs > 1 else 1)
    work = [
        (cc, lang, fps, a, b, OUT / f"{cc}-{lang}-{i:02d}.mp4", size, crf, rate, preset)
        for i, (a, b) in enumerate(zip(c, c[1:], strict=False))
    ]
    with ProcessPoolExecutor(jobs) as ex:
        pieces = list(ex.map(part, work))
    lst = OUT / f"{cc}-{lang}.txt"
    lst.write_text("".join(f"file '{p.name}'\n" for p in pieces))
    done = OUT / f"{cc}-{lang}{'-draft' if draft else ''}.mp4"
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-i", str(lst), "-i", str(song), "-c:v", "copy"]
    cmd += ["-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(done)]
    subprocess.run(cmd, check=True)
    for p in (*pieces, lst):
        p.unlink()
    if draft:
        return [done]
    smaller = [smaller_copy(done, *v) for v in SMALLER]
    return [done, *smaller]


# smaller copies for phones and for slow signal: name, size, quality, most bits a second
SMALLER = (("small", "720:1280", 25, "1600k"), ("lite", "540:960", 27, "750k"))


def smaller_copy(done: Path, name: str, size: str, crf: int, rate: str) -> Path:
    path = done.with_name(f"{done.stem}-{name}.mp4")
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-i", str(done), "-vf", f"scale={size}:flags=lanczos"]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", str(crf), "-maxrate", rate, "-bufsize", "2M", "-g", "60"]
    subprocess.run([*cmd, "-c:a", "copy", "-movflags", "+faststart", str(path)], check=True)
    return path


def trailer(cc: str) -> Path:
    """The film's best moments, silent and square, for the big card a first visit to the page opens with.

    It is cut from the middle of the picture, clear of the labels, so one file does for both languages.
    """
    path = OUT / f"{cc}-trailer.mp4"
    cmd = ["ffmpeg", "-loglevel", "error", "-y"]
    bits = json.loads(FILMS.read_text())[cc]["trailer"]
    for start, secs, _ in bits:
        cmd += ["-ss", str(start), "-t", str(secs), "-i", str(OUT / f"{cc}-en.mp4")]
    cut = "".join(f"[{i}:v]crop=960:960:60:{top}[v{i}];" for i, (*_, top) in enumerate(bits))
    join = "".join(f"[v{i}]" for i in range(len(bits)))
    cmd += ["-filter_complex", f"{cut}{join}concat=n={len(bits)}:v=1:a=0,scale=720:720:flags=lanczos,fps=30"]
    cmd += ["-an", "-c:v", "libx264", "-preset", "slow", "-crf", "29", "-maxrate", "1500k", "-bufsize", "3M"]
    subprocess.run([*cmd, "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path)], check=True)
    return path


def share_picture(cc: str) -> Path:
    """What a chat shows beside the film's link: three of the trailer's moments and a play button, 1200 x 630."""
    path = OUT / f"{cc}-share.jpg"
    film = cv2.VideoCapture(str(OUT / f"{cc}-trailer.mp4"))
    cols = []
    for at in json.loads(FILMS.read_text())[cc]["share"]:
        film.set(cv2.CAP_PROP_POS_MSEC, at * 1000)
        cols.append(film.read()[1][45:675, 162:558])
    gap = np.full((630, 6, 3), (33, 42, 29), np.uint8)
    img = np.hstack([cols[0], gap, cols[1], gap, cols[2]])
    cv2.circle(img, (600, 315), 84, (47, 67, 214), -1, cv2.LINE_AA)
    cv2.fillPoly(img, [np.array([(574, 268), (574, 362), (654, 315)])], (255, 255, 255), cv2.LINE_AA)
    cv2.imwrite(str(path), img, [cv2.IMWRITE_JPEG_QUALITY, 86])
    return path


def poster(cc: str) -> Path:
    """One whole picture of the film, without words: what somebody who followed its link sees before they press play."""
    path = OUT / f"{cc}-poster.jpg"
    at = str(json.loads(FILMS.read_text())[cc]["poster"])
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-ss", at, "-i", str(OUT / f"{cc}-en.mp4")]
    subprocess.run([*cmd, "-frames:v", "1", "-q:v", "4", str(path)], check=True)
    return path


def upload(cc: str, langs: list[str]) -> None:
    """Put the finished films in R2 under the hash of their bytes and note the ids in films.json."""
    films = json.loads(FILMS.read_text())
    out = films[cc].setdefault("out", {})
    for lang in langs:
        f = Film(cc, lang)
        for name, tail in (("big", ""), *((v[0], f"-{v[0]}") for v in SMALLER)):
            path = OUT / f"{cc}-{lang}{tail}.mp4"
            key = hashlib.sha256(path.read_bytes()).hexdigest()[:32]
            if out.setdefault(lang, {}).get(name) != key:  # already there: same bytes, same id
                r2.put(path, key, "video/mp4")
            out[lang][name] = key
            print(f"{path.name}: {path.stat().st_size / 1e6:.1f} MB -> {key}")
        out[lang]["s"] = round(f.length)
    for name, path, kind in (
        ("trailer", trailer(cc), "video/mp4"),
        ("share", share_picture(cc), "image/jpeg"),
        ("poster", poster(cc), "image/jpeg"),
    ):
        key = hashlib.sha256(path.read_bytes()).hexdigest()[:32]
        if out.get(name) != key:
            r2.put(path, key, kind)
        out[name] = key
    FILMS.write_text(json.dumps(films, indent=1, ensure_ascii=False) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("country", nargs="?")
    ap.add_argument("--sheets", action="store_true")
    ap.add_argument("--days", nargs=2, help="first and last day for --sheets, before the story exists")
    ap.add_argument("--due", action="store_true", help="countries we have left that still need their film")
    ap.add_argument("--song", metavar="URL")
    ap.add_argument(
        "--ways", action="store_true", help="look up the real roads, railways and flights of the map scenes"
    )
    ap.add_argument("--lang", choices=("en", "vi"), help="one language only")
    ap.add_argument("--draft", action="store_true")
    ap.add_argument("--trailer", action="store_true", help="cut the page's short silent trailer from the finished film")
    ap.add_argument(
        "--stills", help="seconds, comma separated, or `words`: every piece of writing, just before it goes"
    )
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--upload", action="store_true", help="upload what is in film-out/ (make it first)")
    args = ap.parse_args()
    if args.due:
        places = json.loads((DATA / "places.json").read_text())
        stops = json.loads((DATA / "route.json").read_text())["stops"]
        for s in due(json.loads(FILMS.read_text()), stops, places["legs"], ict_today()):
            print(f"FILM DUE {s['cc']} {s['first']} {s['leave']}")
        return None
    if args.song:
        return survey.beat(args.song)
    if args.sheets:
        a, b = args.days or json.loads(FILMS.read_text())[args.country]["days"]
        keys = [k for k, p in media.photos().items() if a <= p["date"] <= b and not p.get("hide")]
        return survey.sheets(keys, OUT / "sheets")
    if args.ways:
        f = Film(args.country, "en")
        return ways.find(f.story, f.towns)
    langs = [args.lang] if args.lang else ["en"] if args.draft else ["en", "vi"]
    if args.trailer:
        return print(trailer(args.country), share_picture(args.country))
    if args.upload:
        return upload(args.country, langs)
    if args.stills:
        OUT.mkdir(exist_ok=True)
        words = sorted({round(b - 0.1, 2) for _, _, b in Film(args.country, langs[0]).reads()})
        for t in words if args.stills == "words" else [float(x) for x in args.stills.split(",")]:
            f = Film(args.country, langs[0])
            f.live = {}
            cv2.imwrite(str(OUT / f"still-{langs[0]}-{t:06.2f}.jpg"), f.frame(t), [cv2.IMWRITE_JPEG_QUALITY, 90])
        return None
    for lang in langs:
        for p in make(args.country, lang, args.draft, args.jobs):
            print(f"{p}: {p.stat().st_size / 1e6:.1f} MB")
    return None


if __name__ == "__main__":
    sys.exit(main())
