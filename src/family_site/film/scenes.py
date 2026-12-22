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
            self.clip = media.Clip(s["k"], s["play"], length, speed, self.film.fps, tuple(self.a0), self.z0)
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
    1: ((560, 800), [(540, 920, -2.5)]),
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


class Map(Scene):
    """The route to the next stop: the last shot shrinks into the town we leave, a new one opens at the next."""

    def ready(self) -> None:
        f, s = self.film, self.spec
        self.a, self.b = f.town(s["from"]), f.town(s["to"])
        self.path, self.turns = f.way(s)
        country = f.title_view() if s.get("title") else f.country_view()
        far = s.get("far")  # a long way in from another part of the world
        self.v1 = atlas.fit([self.path], 0.24, s.get("close", 24)) if not far else country
        self.v0 = atlas.View(self.a, far) if far else self.v1.to(country, 0.35)
        before = f.scenes[-1] if f.scenes else None
        if isinstance(before, Map):  # one map after another: the camera carries on from where it was
            self.v0 = before.v1
        self.icons = [s["by"]] if isinstance(s["by"], str) else s["by"]
        self.past = f.travelled(self)
        self.title = atlas.name(f.say(s["title"]), 210, 25) if s.get("title") else None
        self.under = atlas.name(f.say(s["under"]), 74) if s.get("under") else None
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
        u = look.ease((t + 0.3) / (self.len * self.spec.get("settle", 0.9)))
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
        known = self.film.seen(self)
        for who, p in known:
            self.town(img, v, p, who, 1.0)
        # a new town appears as the line gets there
        for who, at in zip([*self.spec.get("via", []), self.spec["to"]], [*self.turns, 1.0], strict=True):
            if who not in dict(known):
                self.town(img, v, self.film.town(who), who, look.out((u - at + 0.16) / 0.16))
        if u < 0.999 or self.spec.get("stay"):
            self.traveller(img, v, u, q[-1], t)
        if self.title is not None:
            w = (t - self.spec.get("title_beat", 0) * self.film.bp) / 1.3
            if w > 0:
                y = self.spec.get("y", 215)
                look.lay(img, look.wipe(self.title, w), look.place(self.title, W / 2, y))
                if self.under is not None and w > 0.8:
                    look.lay(img, look.wipe(self.under, w - 0.8), look.place(self.under, W / 2, y + 150))
        return look.framed(img, n)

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
        if a <= 0:
            return
        q = v.px(p)
        atlas.dot(img, q, 15 * a)
        s = atlas.name(self.film.town_name(who))
        left = self.film.towns[who].get("side") == "left"
        dx = (s.shape[1] / 2 + 26) * (-1 if left else 1)
        look.lay(img, s, look.place(s, q[0] + dx, q[1] - 4), a)


class Mosaic(Scene):
    """Pulls back from one photo until every photo of the country makes its shape on the map."""

    def ready(self) -> None:
        f, s = self.film, self.spec
        keys = f.all_photos()
        self.count = len(keys)
        view = self.view1 = f.title_view()
        polys = [view.px(p) for p in atlas.outline(f.cc)]
        cells, self.size = self.fill(polys, len(keys))
        # north to south on the map, in the order of the journey within each stop
        cells = cells[np.lexsort((cells[:, 0], np.round(cells[:, 1] / self.size)))]
        keys = f.north_to_south(keys)
        star = min(range(len(cells)), key=lambda i: np.hypot(*(cells[i] - view.px(f.town(s["in"])))))
        i = keys.index(s["k"])
        keys[i], keys[star] = keys[star], keys[i]
        self.c0 = cells[star]
        # near the photo: big tiles; further out: smaller ones
        self.layers = []
        order = sorted(range(len(cells)), key=lambda i: np.abs(cells[i] - self.c0).max())
        for px, reach in ((512, 4.5), (128, 1e9)):
            near = [i for i in order if np.abs(cells[i] - self.c0).max() <= reach * self.size]
            lo = cells[near].min(0) - self.size / 2
            hi = cells[near].max(0) + self.size / 2
            k = px / self.size
            big = np.zeros((round((hi[1] - lo[1]) * k), round((hi[0] - lo[0]) * k), 4), "u1")
            for i, tile in zip(near, media.tiles([keys[i] for i in near], px), strict=True):
                x, y = (np.round((cells[i] - self.size / 2 - lo) * k)).astype(int)
                part = big[y : y + px, x : x + px]
                part[..., :3], part[..., 3] = tile[: part.shape[0], : part.shape[1]], 255
            self.layers.append((k, lo, big))
        k, lo, big = self.layers[-1]
        while k * self.size > 40:
            k, big = k / 2, cv2.resize(big, (big.shape[1] // 2, big.shape[0] // 2), interpolation=cv2.INTER_AREA)
            self.layers.append((k, lo, big))
        self.hero = media.still(s["k"])
        self.lines = [(atlas.name(f.say(x, photos=self.count), x.get("size", 90)), x) for x in s.get("lines", [])]

    @staticmethod
    def fill(polys: list[np.ndarray], want: int) -> tuple[np.ndarray, float]:
        """A square grid inside the outline with exactly `want` cells, and the cell size."""
        mask = np.zeros((H, W), "u1")
        for p in polys:
            cv2.fillPoly(mask, [look.fixed(p)], 255, cv2.LINE_AA, 4)
        size = math.sqrt((mask > 0).sum() / want) * 1.2
        while True:
            xs, ys = np.arange(size / 2, W, size), np.arange(size / 2, H, size)
            g = np.stack(np.meshgrid(xs, ys), -1).reshape(-1, 2)
            soft = cv2.blur(mask, (int(size) | 1, int(size) | 1))
            v = soft[g[:, 1].astype(int), g[:, 0].astype(int)]
            if (v > 95).sum() >= want:
                return g[np.argsort(-v.astype(int), kind="stable")[:want]], size
            size *= 0.985

    def draw(self, t: float, n: int) -> np.ndarray:
        hold, pull = self.spec.get("hold", 4) * self.film.bp, self.spec.get("pull", 16) * self.film.bp
        s1 = H / self.size
        u = look.ease((t - hold) / pull)
        # the whole scene also drifts out a little, so the finished picture is never quite still
        drift = 1.05 - 0.05 * min(1.0, max(0.0, (t + 0.5) / (self.len + 0.5)))
        s = s1 ** (1 - u) * (drift if u > 0.5 else 1 + (drift - 1) * 2 * u)
        k = (1 - 1 / s) / (1 - 1 / s1)
        middle = np.array([W / 2, H / 2])
        at = self.c0 * k + middle * (1 - k)  # what the middle of the frame looks at
        off = middle - at * s
        back = look.ease((u - 0.55) / 0.3)
        img = look.paper().copy()
        if back > 0:
            v = self.view1
            land = atlas.ground(atlas.View(v.c + (at - middle) / v.s, v.s * s), self.film.cc, n, look.PAPER)
            img = cv2.addWeighted(img, 1 - back, land, back, 0)
        need = s * self.size  # how wide a tile is on screen now
        fits = [x for x in self.layers if x[0] * self.size >= need * 0.95]
        use = [self.layers[1]] + [self.layers[0]] if need > 128 else [fits[-1] if fits else self.layers[1]]
        for lk, lo, big in use:
            m = np.array([[s / lk, 0, lo[0] * s + off[0]], [0, s / lk, lo[1] * s + off[1]]])
            look.lay(img, big, m)
        if need > 300:
            # the photo itself, at full quality, over its own tile
            ih, iw = self.hero.shape[:2]
            # the whole height of the photo to begin with, closing in on its square tile as it gets smaller
            z = need / iw * min(1.0, max(W / need, iw / ih))
            c = self.c0 * s + off
            wide, high = min(need, z * iw), min(need, z * ih)
            x = c[0] - iw * z / 2
            y = c[1] - min(max(0.45 * ih * z, high / 2), ih * z - high / 2)
            r = np.round([c - (wide / 2, high / 2), c + (wide / 2, high / 2)]).astype(int).clip(0, [W, H])
            pic = cv2.warpAffine(self.hero, np.array([[z, 0, x], [0, z, y]]), (W, H), flags=cv2.INTER_LINEAR)
            img[r[0][1] : r[1][1], r[0][0] : r[1][0]] = pic[r[0][1] : r[1][1], r[0][0] : r[1][0]]
        for sp, x in self.lines:
            w = (t - x["beat"] * self.film.bp) / 1.4
            gone = 1.0 - look.ease((t - x["until"] * self.film.bp) / 0.6) if "until" in x else 1.0
            if w > 0 and gone > 0:
                look.lay(img, look.wipe(sp, w), look.place(sp, x["x"], x["y"]), gone)
        return look.framed(img, n)

    def done(self) -> None:
        self.layers, self.hero = [], None


KINDS = {"shot": Shot, "prints": Prints, "words": Words, "map": Map, "mosaic": Mosaic}


def kind(spec: dict) -> str:
    for k in ("prints", "lines", "map", "mosaic"):
        if k in spec and not (k == "lines" and spec.get("mosaic")):
            return "words" if k == "lines" else k
    return "shot"
