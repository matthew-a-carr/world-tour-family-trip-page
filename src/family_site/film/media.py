"""Photos, clips and the song for a film, fetched once from the page's own media and kept in a cache folder."""

import os
import subprocess
import urllib.request
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from family_site import photolist
from family_site.film.look import H, W
from family_site.film.steps import there_and_back
from family_site.paths import DATA, FAMILY_MAP

SITE_URL = "https://world-tour.matthewcarr.dev/_blob/"
CACHE = Path(os.environ.get("FILM_CACHE", Path.home() / ".cache" / "family-film"))


def fetch(url: str, name: str) -> Path:
    f = CACHE / name
    if not f.is_file():
        CACHE.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(url, headers={"User-Agent": "family-film"})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        tmp = f.with_suffix(f".{os.getpid()}.part")
        tmp.write_bytes(data)
        tmp.replace(f)
    return f


def song_file(name: str) -> Path:
    """A song's address, or the name of one kept in the private project folder because its site needs a login."""
    if name.startswith("https://"):
        return fetch(name, "song-" + name.rsplit("/", 1)[-1])
    return FAMILY_MAP / "film-songs" / name


def blob(key: str) -> Path:
    return fetch(SITE_URL + key, key)


@lru_cache(1)
def photos() -> dict[str, dict]:
    """The page's photos by file id, each with the key of its still (p), video (pv) and Live Photo clip (live)."""
    import json

    live = json.loads((DATA / "live.json").read_text())
    return {p["file"].split(".")[0]: dict(p, live=live.get(p["id"])) for p in photolist.load()}


@lru_cache(24)
def still(k: str) -> np.ndarray:
    im = cv2.imdecode(np.frombuffer(blob(photos()[k]["p"]).read_bytes(), "u1"), cv2.IMREAD_COLOR)
    if im is None:
        raise RuntimeError(f"photo {k} can't be read")
    return im


def crop(im: np.ndarray, w: int, h: int, at=(0.5, 0.5), zoom: float = 1.0) -> np.ndarray:
    """im cut to w x h round the point `at` (0..1 across and down)."""
    ih, iw = im.shape[:2]
    s = max(w / iw, h / ih) * zoom
    cw, ch = w / s, h / s
    x = min(max(at[0] * iw - cw / 2, 0), iw - cw)
    y = min(max(at[1] * ih - ch / 2, 0), ih - ch)
    part = im[int(y) : int(y + ch) or None, int(x) : int(x + cw) or None]
    return cv2.resize(part, (w, h), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)


class Clip:
    """Frames of a video or Live Photo clip, read in order and cut to fill the frame.

    `back`: how many seconds of the clip to play forwards and backwards, over and over; 0 plays it once through."""

    def __init__(self, k: str, start: float, length: float, speed: float, fps: int, at=(0.5, 0.5), zoom=1.0, back=0.0):
        p = photos()[k]
        key = p.get("pv") or p["live"]
        if not key:
            raise RuntimeError(f"{k} has no video or Live Photo clip")
        z = f"scale={round(W * zoom)}:{round(H * zoom)}:force_original_aspect_ratio=increase:flags=bicubic"
        cut = f"crop={W}:{H}:(iw-{W})*{at[0]}:(ih-{H})*{at[1]}"
        vf = f"setpts=(PTS-STARTPTS)/{speed},fps={fps},{z},{cut}"
        cmd = ["ffmpeg", "-loglevel", "error", "-threads", "2", "-ss", str(start), "-t", str(back or length * speed)]
        cmd += ["-i", str(blob(key)), "-an", "-vf", vf, "-pix_fmt", "bgr24", "-f", "rawvideo", "-"]
        self.fps, self.n, self.frame = fps, -1, np.zeros((H, W, 3), "u1")
        # it is stopped early when the scene ends, so its complaint about that is not worth showing
        self.p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=W * H * 3)
        self.loop = None
        if back:
            data = np.frombuffer(self.p.stdout.read(), "u1")
            self.close()
            self.loop = data[: len(data) // self.frame.size * self.frame.size].reshape(-1, H, W, 3)
            if len(self.loop) < 2:
                raise RuntimeError(f"{k} has nothing to play back and forwards from {start} s")

    def at(self, t: float) -> np.ndarray:
        """The frame t seconds in; the last one stays when the clip runs out."""
        if self.loop is not None:
            return self.loop[there_and_back(int(t * self.fps + 1e-6), len(self.loop))]
        while self.p and self.n < int(t * self.fps + 1e-6):
            b = self.p.stdout.read(W * H * 3)
            if len(b) < W * H * 3:
                self.close()
                if self.n < 0:
                    raise RuntimeError("a clip gave no frames")
                break
            self.frame, self.n = np.frombuffer(b, "u1").reshape(H, W, 3), self.n + 1
        return self.frame

    def close(self) -> None:
        self.loop = None
        if self.p:
            self.p.stdout.close()
            self.p.wait()
            self.p = None


SR = 48000


def song(s: dict, path: Path) -> float:
    """Cut the song to its `use` parts (beats of the original), joined on the beat, and write a wav. Returns seconds."""
    src = song_file(s["file"])
    cmd = ["ffmpeg", "-loglevel", "error", "-i", str(src), "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"]
    x = np.frombuffer(subprocess.run(cmd, check=True, capture_output=True).stdout, "f4").reshape(-1, 2)
    b0, bp, use = s["b0"], s["bp"], s["use"]
    beats = sum(b - a for a, b in use)
    total = b0 + beats * bp
    y = np.zeros((int(total * SR) + SR, 2), "f4")
    at = 0.0  # film beat where this part starts
    for i, (a, b) in enumerate(use):
        fi = 0.0 if i == 0 else s.get("join", 0.25)
        fo = 0.0 if i == len(use) - 1 else s.get("join", 0.25)
        slip = s.get("slip", 0.0) if i else 0.0  # a band drifts from an even beat: how late the later parts are played
        t0 = a * bp if i == 0 else b0 + a * bp - fi + slip  # the film opens on the breath before its first beat
        t1 = b0 + b * bp + fo + slip
        part = x[int(t0 * SR) : int(t1 * SR)].copy()
        if i == 0 and a:  # a start part-way into the song comes in without a click
            n = int(0.05 * SR)
            part[:n] *= np.linspace(0, 1, n, dtype="f4")[:, None]
        for n, up in ((int(2 * fi * SR), True), (int(2 * fo * SR), False)):
            if n:
                c = np.sin(np.linspace(0, np.pi / 2, n, dtype="f4"))[:, None]
                if up:
                    part[:n] *= c
                else:
                    part[-n:] *= c[::-1]
        o = 0 if i == 0 else int((b0 + at * bp - fi) * SR)
        part = part[: len(y) - o]
        y[o : o + len(part)] += part
        at += b - a
    y = y[: int(total * SR)]
    n = int(s.get("fade", 8) * bp * SR)
    y[-n:] *= np.linspace(1, 0, n, dtype="f4")[:, None] ** 1.5
    y *= min(1.0, 0.94 / float(np.abs(y).max()))
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", str(path)]
    subprocess.run(cmd, input=y.tobytes(), check=True)
    return total
