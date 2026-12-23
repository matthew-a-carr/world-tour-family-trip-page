"""What the person or Claude writing a story needs first: every photo and clip on numbered sheets, and a song's beat."""

import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from family_site.film import media


def _tag(im: np.ndarray, text: str) -> np.ndarray:
    cv2.rectangle(im, (0, 0), (12 * len(text) + 6, 24), (0, 0, 0), -1)
    cv2.putText(im, text, (3, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2, cv2.LINE_AA)
    return im


def _fit(im: np.ndarray, w: int, h: int) -> np.ndarray:
    s = min(w / im.shape[1], h / im.shape[0])
    small = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    out = np.zeros((h, w, 3), "u1")
    out[: small.shape[0], : small.shape[1]] = small[:h, :w]
    return out


def sheets(keys: list[str], out: Path) -> None:
    """stills-NN.jpg (66 photos each, V = video, L = Live Photo), videos-NN.jpg (6 moments of each) and list.txt."""
    ph = media.photos()
    out.mkdir(parents=True, exist_ok=True)
    lines = []
    for i, k in enumerate(keys):
        p = ph[k]
        what = "video" if p.get("pv") else "live" if p.get("live") else "photo"
        lines.append(f"{i} {k} {what} {p['date']} {p.get('dur', '')} {p.get('place', '')}".rstrip())
    (out / "list.txt").write_text("\n".join(lines) + "\n")

    def one(i: int) -> np.ndarray:
        p = ph[keys[i]]
        im = cv2.imdecode(np.frombuffer(media.blob(p["p"]).read_bytes(), "u1"), cv2.IMREAD_REDUCED_COLOR_4)
        return _tag(_fit(im, 180, 240), f"{i}{'V' if p.get('pv') else 'L' if p.get('live') else ''}")

    def moments(i: int) -> np.ndarray:
        p, row = ph[keys[i]], []
        for j in range(6):
            t = p["dur"] * (j + 0.5) / 6
            url = media.SITE_URL + p["pv"]
            cmd = [
                "ffmpeg",
                "-loglevel",
                "error",
                "-ss",
                f"{t:.2f}",
                "-i",
                url,
                "-frames:v",
                "1",
                "-vf",
                "scale=-2:300",
            ]
            raw = subprocess.run([*cmd, "-f", "mjpeg", "-"], capture_output=True).stdout
            im = cv2.imdecode(np.frombuffer(raw, "u1"), 1) if raw else np.zeros((300, 170, 3), "u1")
            row.append(_tag(_fit(im, 170, 300), f"{i} {t:.0f}s"))
        return np.hstack(row)

    with ThreadPoolExecutor(4) as ex:
        pics = list(ex.map(one, range(len(keys))))
        clips = list(ex.map(moments, [i for i, k in enumerate(keys) if ph[k].get("pv")]))
    blank = np.zeros((240, 180, 3), "u1")
    for n in range(0, len(pics), 66):
        part = pics[n : n + 66]
        part += [blank] * (-len(part) % 11)
        rows = [np.hstack(part[r : r + 11]) for r in range(0, len(part), 11)]
        cv2.imwrite(str(out / f"stills-{n // 66:02d}.jpg"), np.vstack(rows))
    for n in range(0, len(clips), 6):
        cv2.imwrite(str(out / f"videos-{n // 6:02d}.jpg"), np.vstack(clips[n : n + 6]))


def beat(url: str) -> None:
    """Print a song's tempo, first beat and loudness every 8 beats: b0, bp and where to cut it (`use`)."""
    src = media.fetch(url, "song-" + url.rsplit("/", 1)[-1])
    sr, hop, size = 22050, 256, 2048
    cmd = ["ffmpeg", "-loglevel", "error", "-i", str(src), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    x = np.frombuffer(subprocess.run(cmd, check=True, capture_output=True).stdout, "f4")
    n = (len(x) - size) // hop
    win = np.hanning(size).astype("f4")
    spec = np.log1p(10 * np.abs(np.fft.rfft(np.lib.stride_tricks.sliding_window_view(x, size)[::hop][:n] * win)))
    hit = np.maximum(0, np.diff(spec, axis=0)).sum(1)
    hit = np.maximum(0, hit - np.convolve(hit, np.ones(65) / 65, "same"))
    hit -= hit.mean()
    t = (np.arange(len(hit)) * hop + size / 2 + hop / 2) / sr
    end = t[-1]

    def pull(bpm: float) -> float:
        w = 2 * np.pi * bpm / 60 * t
        return abs(np.exp(-1j * w) @ hit) + abs(np.exp(-2j * w) @ hit)

    rough = max(np.arange(60, 140, 0.05), key=pull)
    bpm = max(np.arange(rough - 0.06, rough + 0.06, 0.005), key=pull)
    bp = 60 / bpm
    b0 = max(np.arange(0, bp, 0.005), key=lambda a: np.interp(np.arange(a + 20, end - 20, bp), t, hit).mean())
    print(f"{end:.0f} s, {bpm:.2f} beats a minute: bp {bp:.4f}, b0 {b0:.3f}")
    print("loudness every 8 beats (beat: 0-100); choose `use` parts that start and end on these")
    rms = [
        float(np.sqrt(np.mean(x[int(a * sr) : int((a + 8 * bp) * sr)] ** 2)))
        for a in np.arange(b0, end - 8 * bp, 8 * bp)
    ]
    print("  ".join(f"{i * 8}: {100 * r / max(rms):.0f}" for i, r in enumerate(rms)))
