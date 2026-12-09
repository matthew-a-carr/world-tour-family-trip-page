#!/usr/bin/env python3
"""Upload every family-page photo/video that isn't in R2 yet.

  python3 -I scripts/sync_media.py [--dry-run]

Reads travel-plan/family-map/assets.json (sha -> {id, name, size}) and uploads
family-map/photos/<name> to R2 bucket family-trip-media under key <id>, the same
id the artifact uses, so /_blob/<id> works on both. Already-uploaded ids are kept in
media-uploaded.json (ids only: no photos, GPS or names leave the project folder).
Needs CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID (environment secrets) and npx wrangler.
"""
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FM = os.environ.get('FAMILY_MAP', '/mnt/project-files/travel-plan/family-map')
BUCKET = 'family-trip-media'
DONE = os.path.join(HERE, 'media-uploaded.json')
TYPES = {'.webp': 'image/webp', '.avif': 'image/avif', '.jpg': 'image/jpeg', '.mp4': 'video/mp4'}

def main():
    dry = '--dry-run' in sys.argv
    assets = json.load(open(os.path.join(FM, 'assets.json')))
    done = set(json.load(open(DONE))) if os.path.exists(DONE) else set()
    todo = [a for a in assets.values() if a['id'] not in done]
    print(f'{len(assets)} assets, {len(done)} already in R2, {len(todo)} to upload')
    if not dry and not (os.environ.get('CLOUDFLARE_API_TOKEN') and os.environ.get('CLOUDFLARE_ACCOUNT_ID')):
        sys.exit('CLOUDFLARE_API_TOKEN / CLOUDFLARE_ACCOUNT_ID not set: add them as environment secrets')
    for a in todo:
        path = os.path.join(FM, 'photos', a['name'])
        ctype = TYPES.get(os.path.splitext(a['name'])[1], 'application/octet-stream')
        if dry:
            print('would upload', a['id'], a['name'], a['size']); continue
        subprocess.run(['npx', '--yes', 'wrangler@4', 'r2', 'object', 'put', f"{BUCKET}/{a['id']}",
                        '--file', path, '--content-type', ctype, '--remote'], check=True,
                       stdout=subprocess.DEVNULL)
        done.add(a['id'])
        json.dump(sorted(done), open(DONE, 'w'))
    print('OK')

if __name__ == '__main__':
    main()
