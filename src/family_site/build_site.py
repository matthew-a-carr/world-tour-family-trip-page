"""Build site/index.html and site/geo.json from familymap/ (see family_site.fm.build). Never edit those by hand.

uv run build-site [--today YYYY-MM-DD] [--out DIR] [--template FILE]
"""

from family_site.fm.build import main

if __name__ == "__main__":
    main()
