"""Embed stored translations (familymap/i18n.json) for the strings the page uses. Ported from family-map/i18n.py.
Translating new strings stays in the Claude nightly job (it writes the project copy; sync-inputs brings it here)."""

import json
import re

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
    return out


def embed(data, tpl):
    st = load()
    langs = st.get("langs", ["en"])
    want = ui_strings(tpl) | data_strings(data)
    tr = {
        lang: {s: st["strings"][s][lang] for s in want if lang in st["strings"].get(s, {})}
        for lang in langs
        if lang != "en"
    }
    return langs, tr
