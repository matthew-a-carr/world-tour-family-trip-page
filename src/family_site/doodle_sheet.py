"""Write a contact sheet of every doodle, light and dark, to check a new drawing before committing it.

    uv run doodle-sheet [out.html]      # default /tmp/doodles.html; open it or screenshot it (see docs/doodles.md)

Uses the same colours, stroke and hand-drawn wobble as the page (familymap/template.html),
so what you see is what ships.
"""

import html
import sys
from pathlib import Path

from family_site.fm import doodles
from family_site.paths import DATA

CSS = """
body{margin:0;font:13px Inter,system-ui,sans-serif;display:grid;grid-template-columns:1fr 1fr}
.pane{padding:16px;display:grid;grid-template-columns:repeat(auto-fill,minmax(96px,1fr));gap:12px}
.l{background:#fdf0ea;color:#1d2a21;--dwhite:#fff}.d{background:#2d1f1d;color:#f1e8d4;--dwhite:#f4ecd9}
.pane{--d1:#f5c518;--d2:#f0a582;--d3:#b3e2e7;--d4:#e9764f;--leaf:#2e6b39;--dink:#1d2a21}
.d .o:not(.in){stroke:#efe4cc}.d .o[style*="--dwhite"]{stroke:#1d2a21}
figure{margin:0;text-align:center}svg{width:64px;height:64px;overflow:visible}
.o:not([fill]){fill:none}.o{stroke:var(--dink);stroke-width:2.2;stroke-linecap:round;stroke-linejoin:round}.o.in{stroke:#1d2a21}
"""
ROUGH = (
    '<svg width="0" height="0" style="position:absolute"><filter id="rough"><feTurbulence type="fractalNoise" '
    'baseFrequency=".035" numOctaves="2" seed="7"/><feDisplacementMap in="SourceGraphic" scale="2.4"/></filter></svg>'
)


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/doodles.html")
    lib = doodles.library(DATA)
    cells = "".join(
        f'<figure><svg viewBox="0 0 64 64"><g{"" if v.get("r") == 0 else ' filter="url(#rough)"'}>{v["s"]}</g></svg>'
        f"<figcaption>{html.escape(k)}</figcaption></figure>"
        for k, v in sorted(lib.items())
    )
    out.write_text(
        f'<!DOCTYPE html><meta charset="utf-8"><style>{CSS}</style>{ROUGH}'
        f'<div class="pane l">{cells}</div><div class="pane d">{cells}</div>',
        encoding="utf-8",
    )
    print(f"{len(lib)} doodles -> {out}")


if __name__ == "__main__":
    main()
