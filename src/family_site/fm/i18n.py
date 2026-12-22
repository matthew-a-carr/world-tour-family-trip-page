"""Embed stored translations (familymap/i18n.json) for the strings the page uses. Ported from family-map/i18n.py.
Translating new strings stays in the Claude nightly job (it writes the project copy; sync-inputs brings it here)."""

import json
import re
from html.parser import HTMLParser

from family_site.paths import DATA


def load():
    try:
        return json.loads((DATA / "i18n.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"langs": ["en", "vi"], "strings": {}}


def ui_strings(tpl):
    out = set()
    for m in re.finditer(r"\bU\(((?:[^()']|'(?:[^'\\]|\\.)*')*?)(?:,\{|\))", tpl):
        for s in re.findall(r"'((?:[^'\\]|\\.)*)'", m.group(1)):
            if s.strip():
                out.add(s.replace("\\'", "'"))
    for s in re.findall(r'<[a-z0-9]+\b[^<>]*\sdata-u(?:="[^"]*")?[^<>]*>([^<]+)<', tpl):
        if s.strip():
            out.add(s.strip())
    return out


ATTR = re.compile(r'(?:aria-label|title|alt|placeholder)="([^"\'+<>]*[A-Za-z][^"\'+<>]*)"')
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


def _scripts(tpl):
    js = "".join(re.findall(r"<script(?![^>]*application/json)[^>]*>(.*?)</script>", tpl, re.S))
    return re.sub(r"(^|[\s;{}])//[^\n]*", r"\1", js)  # drop // comments (not URLs)


def label_strings(tpl):
    """Static aria-label/title/alt values in the markup (the template translates them on load)."""
    html = re.sub(r"<script.*?</script>", "", tpl, flags=re.S)
    return {m.strip() for m in ATTR.findall(html)}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.st: list = []
        self.out: list = []

    def handle_starttag(self, tag, attrs):
        if tag not in VOID:
            self.st.append((tag, dict(attrs)))

    def handle_endtag(self, tag):
        for i in range(len(self.st) - 1, -1, -1):
            if self.st[i][0] == tag:
                del self.st[i:]
                break

    def handle_data(self, data):
        x = data.strip()
        if not x or not re.search("[A-Za-z]{2,}", x):
            return
        if any(t in ("script", "style", "title") for t, _ in self.st) or any(
            a.get("translate") == "no" for _, a in self.st
        ):
            return
        if self.st and "data-u" in self.st[-1][1]:
            return
        self.out.append(f"line {self.getpos()[0]}: text not marked data-u: {x[:80]!r}")


def unmarked(tpl):
    """Page text a Vietnamese reader would see in English (Matt, 9 Dec 2026: "none of the text like this is missed
    again"): markup text not marked data-u, and script text or labels not wrapped in U(...)."""
    p = _Text()
    p.feed(tpl)
    out = p.out
    js, ok = _scripts(tpl), ui_strings(tpl)
    out += [f"script label not wrapped in U(): {m.group(1)!r}" for m in ATTR.finditer(js)]
    for m in re.finditer(r"setAttribute\('(?:aria-label|title|alt|placeholder)',([^;]*)", js):
        for q in re.finditer(r"'([^']*[A-Za-z][^']*)'", m.group(1)):
            if not m.group(1)[: q.start()].endswith("U("):
                out.append(f"script label not wrapped in U(): {q.group(1)!r}")
    for m in re.finditer(r"'((?:[^'\\\n]|\\.)*)'", js):
        x = m.group(1)
        if re.fullmatch(r" [a-z]+ ", x):  # a word joining two values, like 3+' of '+54
            out.append(f"script text not wrapped in U(): {x!r}")
        prose = re.search(r"\b[A-Za-z]{2,}\s+[A-Za-z]{2,}", x)
        css = re.fullmatch(r"[a-z0-9 _-]+", x) and max(map(len, x.split()), default=0) <= 4  # class lists like 'fd wd '
        if prose and not css and not re.search(r'[<>{};=#/"]|\.\w|^\w+-', x) and x.strip() not in ok:
            out.append(f"script text not wrapped in U(): {x[:80]!r}")
    return out


def problems(tpl, store=None):
    """Everything that would show untranslated: unmarked text plus UI strings with no translation."""
    st = store or load()
    bad = unmarked(tpl)
    for lang in st["langs"]:
        if lang != "en":
            ui = ui_strings(tpl) | label_strings(tpl)
            bad += [f"no {lang} translation: {s!r}" for s in sorted(ui) if lang not in st["strings"].get(s, {})]
    return bad


def data_strings(data):
    out = set()

    def add(s):
        if isinstance(s, str) and s.strip() and re.search("[A-Za-z]", s):
            out.add(s.strip())

    for n in data["nodes"]:
        for k in ("name", "line", "to"):
            add(n.get(k))
        for v in (n.get("days") or {}).values():
            add(v)
        for v in (n.get("cap") or {}).values():
            add(v)
        for v in (n.get("where") or {}).values():
            for x in v:
                add(x)
        for p in n.get("photos") or []:
            add(p.get("place"))
    for m in data.get("moments", []):
        add(m.get("t"))
    for c in data.get("countries", {}).values():
        add(c[0])
    for f in data.get("films", {}).values():
        for p in f["picks"]:
            add(p.get("tag"))
    return out


def _until_translated(s, lang):
    """A photo place newer than the last nightly run: Vietnamese wording round the name until it is translated."""
    m = re.fullmatch(r"near (?:(District) )?(.+)", s) if lang == "vi" else None
    return f"gần {'Quận ' if m[1] else ''}{m[2]}" if m else None


def embed(data, tpl):
    st = load()
    langs = st.get("langs", ["en"])
    want = ui_strings(tpl) | label_strings(tpl) | data_strings(data)
    tr = {
        lang: {s: t for s in want if (t := st["strings"].get(s, {}).get(lang) or _until_translated(s, lang))}
        for lang in langs
        if lang != "en"
    }
    return langs, tr


def todo_main() -> None:
    """`uv run i18n-todo`: JSON {lang: [English strings on the page with no translation]} for the page as it would be
    built now from familymap/ (template + data, including place names of photos added by album sync). The nightly job
    translates them into the Claude project's i18n.json (`uv run i18n-set`), then `uv run sync-inputs` brings them
    here."""
    import tempfile
    from pathlib import Path

    from family_site.fm.build import build, ict_today

    with tempfile.TemporaryDirectory() as td:
        data = build(ict_today(), Path(td))
    tpl = (DATA / "template.html").read_text(encoding="utf-8")
    st = load()
    want = sorted(ui_strings(tpl) | label_strings(tpl) | data_strings(data))
    todo = {lang: [s for s in want if lang not in st["strings"].get(s, {})] for lang in st["langs"] if lang != "en"}
    print(json.dumps(todo, ensure_ascii=False, indent=1))
    for b in unmarked(tpl):
        print("UNMARKED", b)


def set_main(argv: list[str] | None = None) -> None:
    """`uv run i18n-set <lang> <file> [--force]`: save translations to the project's i18n.json, the store that
    `uv run sync-inputs` copies here. The file is {"<English>": "<translation>"}. A translation must keep the
    English text's {placeholders} exactly and must not look like a ref or a price; one that exists already is kept
    unless --force is given."""
    import sys

    from family_site.paths import FAMILY_MAP

    a = sys.argv[1:] if argv is None else argv
    if len(a) not in (2, 3):
        sys.exit(set_main.__doc__)
    lang, path, force = a[0], a[1], "--force" in a
    store = FAMILY_MAP / "i18n.json"
    try:
        st = json.loads(store.read_text(encoding="utf-8"))
    except FileNotFoundError:
        st = {"langs": ["en", "vi"], "strings": {}}
    with open(path, encoding="utf-8") as fh:
        new = json.load(fh)
    bad, kept = [], 0
    for en, tx in new.items():
        ph = sorted(re.findall(r"\{\w+\}", en))
        if not isinstance(tx, str) or not tx.strip():
            bad.append((en, "empty"))
        elif sorted(re.findall(r"\{\w+\}", tx)) != ph:
            bad.append((en, f"placeholders must be exactly {ph}"))
        elif re.search(r"\d{6,}|[£$€]\s?\d", tx):
            bad.append((en, "looks like a ref or price"))
        elif lang in st["strings"].get(en, {}) and not force:
            kept += 1
        else:
            st["strings"].setdefault(en, {})[lang] = tx.strip()
    if lang not in st["langs"]:
        st["langs"].append(lang)
    store.write_text(json.dumps(st, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    print(f"saved {len(new) - len(bad) - kept}, rejected {len(bad)}, kept existing {kept}")
    for en, why in bad:
        print("REJECTED", json.dumps(en, ensure_ascii=False), why)
