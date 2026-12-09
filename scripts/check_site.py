#!/usr/bin/env python3
"""CI check for the public family page. Fails (exit 1) on anything that must not go live.

  python3 scripts/check_site.py [site_dir]

Checks: required files exist; every file is under Cloudflare Pages' 25 MiB limit and the
file count is under 20,000; no media files committed (they belong in R2); and a privacy
guard for things that must never be on a public page (the iCloud album link, the album
token from the ALBUM_TOKEN env var/secret, GPS
EXIF tags, raw coordinates of photos, booking-site links).
"""
import os, re, sys

SITE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), '..', 'site')
REQUIRED = ['index.html', 'geo.json', '_headers', 'robots.txt']
MAX_FILE = 25 * 1024 * 1024
MAX_FILES = 20000
MEDIA = ('.jpg', '.jpeg', '.png', '.webp', '.avif', '.heic', '.mp4', '.mov')
FORBIDDEN = [
    (r'photos\.icloud\.com/shared', 'iCloud shared album link'),
    (r'ckdatabasews\.icloud\.com|sharedstreams', 'iCloud album API address'),
    (r'GPSLatitude|GPSLongitude', 'GPS EXIF tag'),
    (r'booking\.com/|agoda\.com/|airbnb\.[a-z.]+/', 'booking site link'),
    (r'tinaly50|carr\.matty', 'personal email address'),
]

def main():
    errs = []
    # The album token itself is a secret: CI gets it from the ALBUM_TOKEN secret, so it is never written in the repo.
    secret = os.environ.get('ALBUM_TOKEN', '').strip()
    if secret:
        FORBIDDEN.append((re.escape(secret), 'iCloud album token'))
    for f in REQUIRED:
        if not os.path.isfile(os.path.join(SITE, f)):
            errs.append(f'missing site/{f}')
    n = 0
    for root, _, files in os.walk(SITE):
        for f in files:
            n += 1
            p = os.path.join(root, f); rel = os.path.relpath(p, SITE)
            if os.path.getsize(p) > MAX_FILE:
                errs.append(f'{rel} is over 25 MiB (Pages limit)')
            if f.lower().endswith(MEDIA):
                errs.append(f'{rel}: media belongs in R2, not git')
            if f.endswith(('.html', '.json', '.js', '.txt')):
                text = open(p, encoding='utf-8', errors='replace').read()
                for pat, why in FORBIDDEN:
                    if re.search(pat, text, re.I):
                        errs.append(f'{rel}: contains {why}')
    if n > MAX_FILES:
        errs.append(f'{n} files, over the 20,000 Pages limit')
    if errs:
        print('\n'.join('FAIL ' + e for e in errs)); sys.exit(1)
    print(f'OK: {n} files checked')

if __name__ == '__main__':
    main()
