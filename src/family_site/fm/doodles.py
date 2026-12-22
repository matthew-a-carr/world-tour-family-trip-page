"""Doodles for the family page (Matt + Tina, 10 Dec 2026): small hand-drawn SVGs that match what we did each day.

familymap/doodles/<name>.svg   whole SVG, 64x64 viewBox; the page uses its inside (style: docs/doodles.md)
familymap/doodles.json   {name: {countries: [cc] or ["*"], words: [...], days?: [dates], anim?: wob|spin|fly|hop|sway}}

library() -> {name: {"s": svg, "a": anim}}, embedded in the page data as D.doodles.
pick(nodes, countries, caps) adds node["dd"] = {date: [names]}: MIN_PER_DAY doodles per photo day, more on a busy day
(one per extra doodle that matches what we did, up to MAX_PER_DAY), best match first (words found in that day's caption,
day name, stop name/line and photo places, then the country), never one tied to another country, the same pick every
build (stable hash), and not the same set as the day before.
"""

import hashlib
import json
import re
import unicodedata
from pathlib import Path

MIN_PER_DAY = 4
MAX_PER_DAY = 6
ANIMS = {"wob", "spin", "fly", "hop", "sway"}


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.replace("đ", "d").replace("Đ", "D"))
    return " " + re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s if not unicodedata.combining(c)).lower()) + " "


def _meta(folder: Path) -> dict:
    meta = json.loads((folder / "doodles.json").read_text(encoding="utf-8"))
    return {k: v for k, v in meta.items() if not k.startswith("_")}


def _inner(text: str) -> str:
    """A doodle file is a whole <svg> (so GitHub can preview it); the page wants only what is inside it."""
    text = text.strip()
    m = re.fullmatch(r"<svg\b[^>]*>(.*)</svg>", text, re.S)
    return (m.group(1) if m else text).strip()


def library(folder: Path) -> dict:
    out = {}
    for name, m in _meta(folder).items():
        f = folder / "doodles" / f"{name}.svg"
        if not f.exists():
            raise SystemExit(f"DOODLES: {name} is in doodles.json but {f.name} is missing")
        svg = _inner(f.read_text(encoding="utf-8"))
        if re.search(r"<script|on\w+=|href|<text|<image", svg, re.I):
            raise SystemExit(f"DOODLES: {f.name} has script, links, text or images (not allowed)")
        anim = m.get("anim", "wob")
        out[name] = {"s": svg, "a": anim if anim in ANIMS else "wob"}
        if m.get("rough") is False:
            out[name]["r"] = 0  # detailed illustration: no hand-drawn wobble filter
    for f in (folder / "doodles").glob("*.svg"):
        if f.stem not in out:
            raise SystemExit(f"DOODLES: {f.name} has no entry in doodles.json")
    return out


def pick(nodes: list, countries: dict, folder: Path) -> None:
    meta = _meta(folder)
    words = {k: [_fold(w).strip() for w in v.get("words", [])] for k, v in meta.items()}
    prev: set = set()
    for n in sorted((n for n in nodes if n.get("photos")), key=lambda n: n["first"]):
        days = sorted({p.get("date") for p in n["photos"] if p.get("date")})
        cc = n.get("cc") or ""
        for d in days:
            cap = (n.get("cap") or {}).get(d, "")
            ctx = _fold(
                " ".join(
                    [cap, (n.get("days") or {}).get(d, ""), n.get("name", ""), n.get("line", "")]
                    + list((n.get("where") or {}).get(d, []))
                    + [(countries.get(cc) or [""])[0]]
                )
            )
            did = _fold(" ".join([cap, (n.get("days") or {}).get(d, "")]))  # what we did that day
            scored = []
            for k, m in meta.items():
                if m.get("pick") is False:
                    continue  # placed by the template only
                cs = m.get("countries", ["*"])
                if "*" not in cs and cc not in cs:
                    continue
                s = sum(3 for w in words[k] if w and f" {w} " in ctx) + (2 if cc in cs else 0) - (5 if k in prev else 0)
                s += 20 if d in m.get("days", []) else 0
                hit = d in m.get("days", []) or any(w and f" {w} " in did for w in words[k])
                if m.get("days") and s <= 0:
                    continue  # a doodle tied to things seen in photos only goes where it was seen or named
                tie = hashlib.sha256((d + k).encode()).hexdigest()
                scored.append((-s, tie, k, hit))
            busy = sum(1 for *_, h in scored if h)  # doodles that match the caption, day name or a photo seen that day
            chosen = [k for _, _, k, _ in sorted(scored)[: min(MAX_PER_DAY, max(MIN_PER_DAY, busy))]]
            n.setdefault("dd", {})[d] = chosen
            prev = set(chosen)
