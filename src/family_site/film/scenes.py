"""The scenes a film is told with. Each one draws a finished frame for a moment `t` (seconds from its own start)."""

import math

import cv2
import numpy as np

from family_site.film import atlas, look, media
from family_site.film.look import H, W


class Scene:
    def __init__(self, spec: dict, film):
        self.spec, self.film, self.len = spec, film, 0.0

    def ready(self) -> None:
        """Load what the scene needs, just before it is first drawn."""

    def draw(self, t: float, n: int) -> np.ndarray:
        raise NotImplementedError

    def reads(self) -> list[tuple[dict, float, float]]:
        """Everything written in the scene: the words, when they are all there, and when they go (seconds)."""
        return []

    def done(self) -> None:
        """Let go of it all."""


class Shot(Scene):
    """One photo, clip or video filling the frame, with a slow camera move."""

    clip = im = None

    def ready(self) -> None:
        s = self.spec
        self.z0, self.z1 = s.get("zoom", [1.0, 1.07])
        self.a0 = np.array(s.get("at", [0.5, 0.45]), "f8")
        self.a1 = np.array(s.get("to", self.a0), "f8")
        if s.get("play") is not None:
            self.lead = self.film.lead(s)
            length = self.len + 2 * self.lead + 0.4
            speed = s.get("speed", 1.0)
            self.clip = media.Clip(
                s["k"], s["play"], length, speed, self.film.fps, tuple(self.a0), self.z0, s.get("back", 0)
            )
        else:
            self.im = media.still(s["k"])

    def picture(self, t: float) -> np.ndarray:
        if self.clip:
            return self.clip.at(max(0.0, t + self.lead))
        u = min(1.0, max(0.0, (t + 0.5) / (self.len + 1.0)))
        u = 0.5 * u + 0.5 * look.ease(u)
        ih, iw = self.im.shape[:2]
        z, at = self.z0 + (self.z1 - self.z0) * u, self.a0 + (self.a1 - self.a0) * u
        s = max(W / iw, H / ih) * z
        x = min(max(at[0] * iw * s - W / 2, 0), iw * s - W)
        y = min(max(at[1] * ih * s - H / 2, 0), ih * s - H)
        m = np.array([[s, 0, -x], [0, s, -y]])
        return cv2.warpAffine(self.im, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    def draw(self, t: float, n: int) -> np.ndarray:
        return look.framed(self.picture(t), n)

    def done(self) -> None:
        if self.clip:
            self.clip.close()
        self.clip = self.im = None


# where prints land on the table: centre x, centre y, turn; and the size of the photo on each
TABLE = {
    1: ((840, 1120), [(540, 930, -2.0)]),
    2: ((560, 740), [(375, 690, -5.0), (700, 1290, 4.0)]),
    3: ((500, 560), [(330, 560, -5.0), (740, 960, 4.5), (360, 1400, -3.0)]),
    4: ((430, 520), [(300, 640, -4.0), (780, 720, 3.5), (320, 1290, 3.0), (770, 1370, -4.0)]),
    6: (
        (400, 400),
        [(300, 540, -4), (775, 575, 3), (320, 1020, 3.5), (765, 1060, -3), (300, 1500, -2.5), (780, 1540, 4)],
    ),
    8: (
        (400, 330),
        [(300, 455, -4), (780, 480, 3), (315, 845, 3.5), (765, 875, -3)]
        + [(300, 1240, -3), (780, 1265, 4), (318, 1635, 3), (766, 1655, -3.5)],
    ),
}


class Prints(Scene):
    """Prints dropping onto the table one by one, each on its beat, under a few handwritten words."""

    def ready(self) -> None:
        items = [i if isinstance(i, dict) else {"k": i} for i in self.spec["prints"]]
        (w, h), self.spots = TABLE[len(items)]
        self.sprites = []
        for i in items:
            at, z = i.get("at", [0.5, 0.45]), i.get("zoom", 1.0)
            self.sprites.append(look.print_(media.crop(media.still(i["k"]), w, h, at, z), w, h))
        self.title = self.film.say(self.spec.get("title"))
        self.head = look.premult(look.words(self.title, 84, width=960)) if self.title else None
        self.first, self.gap = self.spec.get("first", 0.0) * self.film.bp, self.spec.get("every", 1) * self.film.bp
        self.table, self.landed = look.paper().copy(), 0

    def draw(self, t: float, n: int) -> np.ndarray:
        fall = 0.34
        while self.landed < len(self.sprites) and t >= self.first + self.landed * self.gap + fall:
            i = self.landed
            look.lay(self.table, self.sprites[i], look.place(self.sprites[i], *self.spots[i][:2], 1, self.spots[i][2]))
            self.landed += 1
        img = self.table.copy()
        for i in range(self.landed, len(self.sprites)):
            u = (t - self.first - i * self.gap) / fall
            if u <= 0:
                break
            x, y, r = self.spots[i]
            e = look.out(u)
            m = look.place(self.sprites[i], x, y - 60 * (1 - e), 1 + 0.32 * (1 - e), r + 7 * (1 - e))
            look.lay(img, self.sprites[i], m, min(1.0, u * 2.2))
        if self.head is not None:
            head = look.wipe(self.head, (t + 0.25) / 1.1)
            look.lay(img, head, look.place(self.head, W / 2, self.spec.get("y", 165)))
        # the camera leans in very slowly, so the table is never still
        z = 1.0 + 0.022 * min(1.2, max(0.0, t / max(self.len, 0.1)))
        m = np.array([[z, 0, W / 2 * (1 - z)], [0, z, H / 2 * (1 - z)]])
        img = cv2.warpAffine(img, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        return look.framed(img, n)

    def reads(self) -> list[tuple[dict, float, float]]:
        return [(self.spec["title"], 0.85, self.len)] if self.spec.get("title") else []

    def done(self) -> None:
        self.sprites = self.table = None


class Flick(Scene):
    """One big picture after another in the same place, each on its beat: prints pile up, or round ones swap over.

    `land` (beats) says when each lands; `count` numbers them; `after` is written there last, at `after_at`."""

    def ready(self) -> None:
        s, f = self.spec, self.film
        w, h = s.get("size", [900, 900])
        cut = lambda i: media.crop(media.still(i["k"]), w, h, i.get("at", (0.5, 0.5)), i.get("zoom", 1.0))  # noqa: E731
        self.sprites = [look.round_(cut(i)) if s.get("round") else look.print_(cut(i), w, h) for i in s["flick"]]
        gap = s.get("every", 1)
        self.lands = [x * f.bp for x in s.get("land", [1 + i * gap for i in range(len(self.sprites))])]
        rng = np.random.default_rng(len(self.sprites))
        self.lie = [(*rng.uniform(-26, 26, 2), (-1) ** i * rng.uniform(1.5, 5)) for i in range(len(self.sprites))]
        title = f.say(s["title"])
        size = next(z for z in range(132, 40, -4) if look.font(z).getlength(title) <= 960)
        self.title = look.premult(look.words(title, size))
        self.numbers = [look.premult(look.words(str(i + 1), 250)) for i in range(len(self.sprites))]
        self.after = look.premult(look.words(f.say(s["after"]), 118, width=980)) if s.get("after") else None
        self.table, self.landed = look.paper().copy(), 0

    def put(self, img: np.ndarray, i: int, u: float) -> None:
        x, y, r = self.lie[i] if not self.spec.get("round") else (0, 0, 0)
        e = look.out(u)
        turn = r + (9 if i % 2 else -9) * (1 - e)
        m = look.place(self.sprites[i], W / 2 + x, self.spec.get("y", 940) + y, 1 + 0.16 * (1 - e), turn)
        look.lay(img, self.sprites[i], m, min(1.0, 0.35 + u * 2))

    def draw(self, t: float, n: int) -> np.ndarray:
        fall = 0.2
        while self.landed < len(self.lands) and t >= self.lands[self.landed] + fall:
            if self.spec.get("round"):
                self.table = look.paper().copy()
            self.put(self.table, self.landed, 1.0)
            self.landed += 1
        img = self.table.copy()
        if self.landed < len(self.lands) and t > self.lands[self.landed]:
            self.put(img, self.landed, (t - self.lands[self.landed]) / fall)
        look.lay(img, look.wipe(self.title, (t + 0.3) / 0.8), look.place(self.title, W / 2, 270))
        low, late = self.spec.get("low", 1610), t - self.spec.get("after_at", self.spec["beats"]) * self.film.bp
        if self.after is not None and late > 0:
            look.lay(img, look.wipe(self.after, late / 0.7), look.place(self.after, W / 2, low))
        elif self.spec.get("count") and t > self.lands[0]:
            i = sum(t >= x for x in self.lands) - 1
            pop = 1 + 0.25 * (1 - look.out((t - self.lands[i]) / 0.2))
            look.lay(img, self.numbers[i], look.place(self.numbers[i], W / 2, low, pop))
        return look.framed(img, n)

    def reads(self) -> list[tuple[dict, float, float]]:
        s = self.spec
        after = [(s["after"], s.get("after_at", s["beats"]) * self.film.bp + 0.7, self.len)] if s.get("after") else []
        return [(s["title"], 0.5, self.len), *after]

    def done(self) -> None:
        self.sprites = self.table = None


class Words(Scene):
    """Handwriting on empty paper: `lines`, each written on its own beat."""

    def ready(self) -> None:
        lines = self.spec["lines"]
        self.lines = []
        for x in lines:
            size = x.get("size", 118)
            im = look.words(self.film.say(x), size, width=960)
            rows = max(1, round((im.height - size // 2) / int(size * 1.28)))
            self.lines.append([look.premult(im), W / 2, im.height + 50, x.get("beat", 0) * self.film.bp, rows])
        y = H / 2 - sum(x[2] for x in self.lines) / 2
        for x in self.lines:
            y, x[2] = y + x[2], y + x[2] / 2

    def draw(self, t: float, n: int) -> np.ndarray:
        img = look.paper().copy()
        for s, x, y, at, rows in self.lines:
            u = (t - at) / (1.1 * rows)
            if u > 0:
                look.lay(img, look.wipe(s, u, rows), look.place(s, x, y))
        return look.framed(img, n)

    def reads(self) -> list[tuple[dict, float, float]]:
        return [(x, x.get("beat", 0) * self.film.bp + 2.2, self.len) for x in self.spec["lines"]]


class Map(Scene):
    """The route to the next stop: the last shot shrinks into the town we leave, a new one opens at the next."""

    v1 = None

    def ready(self) -> None:
        f, s = self.film, self.spec
        self.a, self.b = f.town(s["from"]), f.town(s["to"])
        self.path, self.turns = f.way(s)
        country = f.title_view() if s.get("title") else f.country_view()
        far = s.get("far")  # a long way in from another part of the world
        self.v1 = atlas.fit([self.path], 0.24, s.get("close", 24)) if not far else country
        self.v0 = atlas.View(self.a, far) if far else self.v1.to(country, 0.35)
        self.early = 0.3  # seconds the camera is already moving when the scene starts
        i = f.scenes.index(self)
        before = f.scenes[i - 1] if i else None
        if isinstance(before, Map):  # one map after another: the camera carries on from where it was
            if before.v1 is None:  # a piece of the film that starts here
                before.ready()
            self.v0, self.early = before.v1, 0.0
        self.icons = [s["by"]] if isinstance(s["by"], str) else s["by"]
        self.past = f.travelled(self)
        self.title = atlas.name(f.say(s["title"]), s.get("size", 210), 25) if s.get("title") else None
        under = f.say(s.get("under"), day=f.day(s["date"]) if s.get("date") else 0)
        self.under = atlas.name(under, 74) if under else None
        self.credits = atlas.name(f.say(s["credits"]), 36, 13) if s.get("credits") else None
        self.go = s.get("go", 0.25)  # share of the scene before setting off

    def spot(self, which: str, t: float) -> np.ndarray:
        """Where a town is on screen (the circle that closes on it or opens from it)."""
        return self.view(t).px(self.a if which == "from" else self.b)

    def gone(self, t: float) -> float:
        """How far along the way we are (0..1)."""
        go, there = 0.6 * self.go * self.len, self.spec.get("arrive", 0.86) * self.len
        return look.ease((t - go) / (there - go))

    def on_path(self, u: float) -> np.ndarray:
        i = u * (len(self.path) - 1)
        a, b = self.path[int(i)], self.path[min(int(i) + 1, len(self.path) - 1)]
        return a + (b - a) * (i % 1)

    def view(self, t: float) -> atlas.View:
        u = look.ease((t + self.early) / (self.len * self.spec.get("settle", 0.9)))
        if not self.spec.get("far"):
            return self.v0.to(self.v1, u)
        # a long flight: the camera flies with the plane and settles on the country as it lands
        g = self.gone(t)
        w = look.ease((g - 0.74) / 0.26)
        s = math.exp(math.log(self.v0.s) * (1 - w) + math.log(self.v1.s) * w)
        return atlas.View(self.on_path(g) * (1 - w) + self.v1.c * w, s)

    def draw(self, t: float, n: int) -> np.ndarray:
        v = self.view(t)
        img = atlas.ground(v, self.film.cc, n)
        for p in self.past:
            atlas.dashes(img, v.px(p), (128, 140, 214), 6)
        u = self.gone(t)
        q = v.px(np.vstack([self.path[: int(u * (len(self.path) - 1)) + 1], self.on_path(u)]))
        atlas.dashes(img, q)
        if u < 0.999 or self.spec.get("stay"):  # under the names, so it never hides where it is
            self.traveller(img, v, u, q[-1], t)
        known = self.film.seen(self)
        for who, p in known:
            self.town(img, v, p, who, 1.0)
        # a new town appears as the line gets there
        for who, at in zip([*self.spec.get("via", []), self.spec["to"]], [*self.turns, 1.0], strict=True):
            if who not in dict(known):
                self.town(img, v, self.film.town(who), who, look.out((u - at + 0.16) / 0.16))
        if self.title is not None:
            w = (t - self.spec.get("title_beat", 0) * self.film.bp) / self.spec.get("write", 1.3)
            if w > 0:
                y = self.spec.get("y", 215)
                look.lay(img, look.wipe(self.title, w), look.place(self.title, W / 2, y))
                if self.under is not None and w > 0.8:
                    low = y + 45 + self.title.shape[0] * 0.5
                    look.lay(img, look.wipe(self.under, w - 0.8), look.place(self.under, W / 2, low))
        if self.credits is not None:
            u = look.ease((t - self.spec.get("credits_beat", 0) * self.film.bp) / 0.8)
            look.lay(img, self.credits, look.place(self.credits, W / 2, 1775), u)
        return look.framed(img, n)

    def reads(self) -> list[tuple[dict, float, float]]:
        s, bp = self.spec, self.film.bp
        start, write = s.get("title_beat", 0) * bp, s.get("write", 1.3)
        out = [(s["title"], start + write, self.len)] if s.get("title") else []
        out += [(s["under"], start + 1.8 * write, self.len)] if s.get("under") else []
        return out + ([(s["credits"], s.get("credits_beat", 0) * bp + 0.8, self.len)] if s.get("credits") else [])

    def traveller(self, img: np.ndarray, v: atlas.View, u: float, q: np.ndarray, t: float) -> None:
        """The plane points along its line; a bus, train or moped rides above the line, facing the way it goes."""
        by = self.icons[min(sum(u >= x for x in self.turns), len(self.icons) - 1)]
        icon = atlas.sticker(by, 125)
        d = v.px(self.on_path(min(1.0, u + 0.02))) - v.px(self.on_path(max(0.0, u - 0.02)))
        if by in atlas.HEADING:
            turn = math.degrees(math.atan2(d[1], d[0])) - atlas.HEADING[by]
            if d[0] < 0 and by == "aeroplane":  # flying west: mirrored, so it is not upside down
                icon = icon[:, ::-1]
                turn = math.degrees(math.atan2(-d[1], -d[0])) + atlas.HEADING[by]
            look.lay(img, icon, look.place(icon, q[0], q[1], 1.0, turn + 2 * math.sin(t * 5)))
            return
        if d[0] < 0 and by != "train":
            icon = icon[:, ::-1]
        look.lay(img, icon, look.place(icon, q[0], q[1] - 72 + 5 * math.sin(t * 9), 1.0, 4 * math.sin(t * 7)))

    def town(self, img: np.ndarray, v: atlas.View, p: np.ndarray, who: str, a: float) -> None:
        if self.film.towns[who].get("minor"):  # small places come up as the camera gets close
            a *= min(1.0, max(0.0, (v.s - 40) / 25))
        if a <= 0:
            return
        q = v.px(p)
        atlas.dot(img, q, 15 * a)
        s = atlas.name(self.film.town_name(who))
        side = self.film.towns[who].get("side", "right")
        dx = (s.shape[1] / 2 + 26) * {"left": -1, "right": 1, "under": 0}[side]
        look.lay(img, s, look.place(s, q[0] + dx, q[1] + (58 if side == "under" else -4)), a)


class Recap(Scene):
    """The whole country with every journey drawn in turn; what we went by stays on the map beside its line."""

    def ready(self) -> None:
        f, s = self.film, self.spec
        self.v = f.title_view()
        self.items = []
        for x in s["recap"]:
            way = x.get("way", [])
            path = np.vstack([f.line(*leg) for leg in way]) if way else f.town(x["at"])[None]
            q = self.v.px(path)
            q = q[q[:, 1] > self.spec.get("y", 170) + 90]  # a way in from the north starts below the title
            km = f.num(sum(f.km(*leg) for leg in way))
            tag = atlas.name(f.say(x, km=km), 46, 15) if "en" in x else None
            self.items.append((x, q, atlas.sticker(x["icon"], x.get("size", 118)), tag))
        self.title = atlas.name(f.say(s["title"]), 96, 21) if s.get("title") else None

    def draw(self, t: float, n: int) -> np.ndarray:
        img = atlas.ground(self.v, self.film.cc, n)
        now = [(t - x["beat"] * self.film.bp) / 1.1 for x, *_ in self.items]
        for (_, q, *_), u in zip(self.items, now, strict=True):
            if u > 0 and len(q) > 1:
                atlas.dashes(img, q[: max(2, int(look.ease(u) * len(q)))], wide=6, dash=20, gap=13)
        for k in self.spec["towns"]:
            atlas.dot(img, self.v.px(self.film.town(k)), 11)
        for (x, q, icon, tag), u in zip(self.items, now, strict=True):
            if u <= 0:
                continue
            # it rides out along its line, then settles beside it
            along, rest = look.ease(u), look.ease((u - 0.75) / 0.6)
            goal = x.get("stop", 0.5)
            at = q[int(min(along, goal) * (len(q) - 1))] + np.array(x.get("off", [0, 0])) * rest
            sway = 3 * math.sin(t * 2.2 + x["beat"])
            look.lay(img, icon, look.place(icon, *at, 0.7 + 0.3 * look.out(u * 2.5), sway), min(1.0, u * 4))
            if tag is not None and u > 1:
                side = x.get("tag", [0, 86])
                look.lay(img, look.wipe(tag, (u - 1) / 0.6), look.place(tag, at[0] + side[0], at[1] + side[1]))
        if self.title is not None:
            look.lay(
                img, look.wipe(self.title, (t + 0.2) / 1.1), look.place(self.title, W / 2, self.spec.get("y", 170))
            )
        return look.framed(img, n)

    def reads(self) -> list[tuple[dict, float, float]]:
        out = [(self.spec["title"], 0.9, self.len)] if self.spec.get("title") else []
        return out + [(x, x["beat"] * self.film.bp + 1.76, self.len) for x in self.spec["recap"] if "en" in x]


class Page(Scene):
    """A paper page that fills in one line at a time, under a handwritten title."""

    def ready(self) -> None:
        self.title = look.premult(look.words(self.film.say(self.spec["title"]), 104))
        self.load()

    def load(self) -> None:
        raise NotImplementedError

    def row(self, img: np.ndarray, i: int, t: float) -> None:
        raise NotImplementedError

    def big(self, img: np.ndarray, i: int, t: float) -> None:
        """The same row with the page to itself (`big` in the story)."""
        raise NotImplementedError

    def lands(self) -> list[float]:
        """The beat each row lands on."""
        s, n = self.spec, len(self.spec.get("stats") or self.spec["facts"])
        return s.get("land") or [
            s.get("first", 0 if s.get("big") else 1) + j * s.get("every", 1.5) for j in range(max(n, 9))
        ]

    def reads(self) -> list[tuple[dict, float, float]]:
        at = [x * self.film.bp for x in self.lands()]
        rows = self.spec.get("stats") or self.spec["facts"]
        out = [(self.spec["title"], 0.8, self.len)]
        for i, x in enumerate(rows):
            goes = at[i + 1] if self.spec.get("big") and i + 1 < len(rows) else self.len
            out.append(
                (x.get("more", x), at[i] + (0.95 if self.spec.get("big") else 1.4 if "more" in x else 0.55), goes)
            )
        return out

    def draw(self, t: float, n: int) -> np.ndarray:
        img = look.paper().copy()
        look.lay(img, look.wipe(self.title, (t + 0.2) / 1.0), look.place(self.title, W / 2, self.spec.get("y", 230)))
        if self.spec.get("big"):
            beats = t / self.film.bp - self.spec.get("first", 0)
            if beats >= 0:
                i = min(len(self.rows) - 1, int(beats / self.spec["every"]))
                self.big(img, i, t - (self.spec.get("first", 0) + i * self.spec["every"]) * self.film.bp)
            return look.framed(img, n)
        for i in range(len(self.rows)):
            since = t - self.lands()[i] * self.film.bp
            if since >= 0:
                self.row(img, i, since)
        return look.framed(img, n)


class Stats(Page):
    """Numbers, each with its doodle; they count up as they land."""

    def load(self) -> None:
        f = self.film
        self.rows = [
            (atlas.sticker(x["icon"], 215), f.facts()[x["n"]], look.premult(look.words(f.say(x), 72)))
            for x in self.spec["stats"]
        ]

    def row(self, img: np.ndarray, i: int, t: float) -> None:
        icon, number, words = self.rows[i]
        x, y = (292, 788)[i % 2], 455 + 505 * (i // 2)
        e = look.out(t / 0.28)
        grow, seen = 1.35 - 0.35 * e, min(1.0, 0.3 + t * 6)
        look.lay(img, icon, look.place(icon, x, y, grow, (-4, 4)[i % 2] + 12 * (1 - e)), seen)
        count = look.premult(look.words(self.film.num(round(number * look.out(t / 0.55))), 168))
        look.lay(img, count, look.place(count, x, y + 190, grow), seen)
        look.lay(img, look.wipe(words, (t - 0.05) / 0.4), look.place(words, x, y + 312))


class Facts(Page):
    """Things that only happened here: a print on one side, what it was on the other."""

    def load(self) -> None:
        f = self.film
        self.rows = []
        if self.spec.get("big"):
            for x in self.spec["facts"]:
                pic = media.crop(media.still(x["k"]), 820, 880, x.get("at", (0.5, 0.5)), x.get("zoom", 1.0))
                words = [
                    look.premult(look.words(f.say(x), 170)),
                    look.premult(look.words(f.say(x["more"]), 76, width=900)),
                ]
                self.rows.append((look.print_(pic, 820, 880), words))
            return
        for i, x in enumerate(self.spec["facts"]):
            pic = media.crop(media.still(x["k"]), 372, 330, x.get("at", (0.5, 0.5)), x.get("zoom", 1.0))
            words = [look.premult(look.words(f.say(x), 82)), look.premult(look.words(f.say(x["more"]), 52, width=470))]
            self.rows.append((look.print_(pic, 372, 330), words, (-3, 2.5, -2, 3)[i % 4]))

    def big(self, img: np.ndarray, i: int, t: float) -> None:
        for j in range(i + 1):  # each print lands on the ones before
            e = look.out(t / 0.25) if j == i else 1.0
            photo = self.rows[j][0]
            m = look.place(photo, W / 2, 850, 1.16 - 0.16 * e, (-3, 2.5, -1.5, 3)[j % 4] + 7 * (1 - e))
            look.lay(img, photo, m, min(1.0, 0.35 + t * 8) if j == i else 1.0)
        words, more = self.rows[i][1]
        look.lay(img, look.wipe(words, (t + 0.05) / 0.4), look.place(words, W / 2, 1490))
        look.lay(img, look.wipe(more, (t - 0.25) / 0.7), look.place(more, W / 2, 1590 + more.shape[0] / 2))

    def row(self, img: np.ndarray, i: int, t: float) -> None:
        photo, (big, small), tilt = self.rows[i]
        flip = i % 2
        y = 520 + 385 * i
        e = look.out(t / 0.4)
        m = look.place(photo, (300, 780)[flip], y - 50 * (1 - e), 1.25 - 0.25 * e, tilt)
        look.lay(img, photo, m, min(1.0, t * 5))
        x = (770, 310)[flip]
        look.lay(img, look.wipe(big, (t - 0.2) / 0.6), look.place(big, x, y - 85))
        look.lay(img, look.wipe(small, (t - 0.6) / 0.8), look.place(small, x, y - 25 + small.shape[0] / 2))


KINDS = {
    "shot": Shot,
    "prints": Prints,
    "flick": Flick,
    "words": Words,
    "map": Map,
    "recap": Recap,
    "stats": Stats,
    "facts": Facts,
}


def kind(spec: dict) -> str:
    """A scene is named by the field only it has; a plain photo or clip has none."""
    return next((k for k in KINDS if k in spec), "words" if "lines" in spec else "shot")
