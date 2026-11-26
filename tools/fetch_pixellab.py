"""Download the PixelLab art the game is built from into art-src/pixellab/.

    tools/.venv/Scripts/python tools/fetch_pixellab.py            everything
    tools/.venv/Scripts/python tools/fetch_pixellab.py dog cat    just these

The sprites and tiles were generated with PixelLab (pixellab.ai) and are kept
in the repo, so building the game or a gift never needs PixelLab. Run this
only after adding or regenerating art there. art-src/pixellab/sources.json
lists each source by its PixelLab id and what to keep from it:

    characters  a character group (one person or animal and its states):
                which states, which rotations and which animations
    tilesets    a top-down (Wang) tileset: the sheet and its corner metadata
    objects     a map object: its image

Downloads need no login: each id is the key to its own files.
"""
import io
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'art-src', 'pixellab')
SOURCES = os.path.join(OUT, 'sources.json')
API = 'https://api.pixellab.ai/mcp'


def get(url, tries=4):
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'pixel-gift-game-fetch'})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (423, 429, 503) and attempt + 1 < tries:
                wait = int(e.headers.get('Retry-After') or 10)
                print(f'  {url}: {e.code}, retrying in {wait}s')
                time.sleep(wait)
                continue
            raise
        except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
            if attempt + 1 < tries:   # a dropped connection: try again
                print(f'  {url}: {e}, retrying in 5s')
                time.sleep(5)
                continue
            raise
    raise RuntimeError(f'could not fetch {url}')


def fetch_character(name, spec):
    """Unpack the chosen states, rotations and animations of a character group."""
    z = zipfile.ZipFile(io.BytesIO(get(f'{API}/characters/{spec["id"]}/download')))
    meta = json.loads(z.read('metadata.json'))
    folder = os.path.join(OUT, name)
    if os.path.isdir(folder):
        shutil.rmtree(folder)
    kept = {}
    for state in meta['states']:
        sname = state['folder']
        want = spec['states'].get(sname)
        if want is None:
            continue
        frames = state['frames']
        files = [frames['rotations'][d] for d in want.get('rotations', ['south', 'east', 'north'])]
        for anim in want.get('animations', []):
            if anim not in frames.get('animations', {}):
                sys.exit(f'{name}/{sname}: no animation {anim!r} (it has {sorted(frames.get("animations", {}))})')
            for d, paths in frames['animations'][anim].items():
                files += paths
        for f in files:
            dest = os.path.join(folder, *f.split('/'))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, 'wb') as out:
                out.write(z.read(f))
        kept[sname] = {'id': state['character']['id'], 'size': state['character']['size'],
                       'animations': {a: {d: len(p) for d, p in frames['animations'][a].items()}
                                      for a in want.get('animations', [])}}
    missing = set(spec['states']) - set(kept)
    if missing:
        sys.exit(f'{name}: states not in the download: {sorted(missing)} (have {[s["folder"] for s in meta["states"]]})')
    with open(os.path.join(folder, 'meta.json'), 'w') as f:
        json.dump(kept, f, indent=1)
    print(f'{name}: {len(kept)} states')


def fetch_tileset(name, tid):
    folder = os.path.join(OUT, 'tilesets')
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, name + '.png'), 'wb') as f:
        f.write(get(f'{API}/tilesets/{tid}/image?inline=true'))
    meta = json.loads(get(f'{API}/tilesets/{tid}/metadata'))
    tiles = [{'corners': t['corners'], 'box': t['bounding_box']} for t in meta['tileset_data']['tiles']]
    with open(os.path.join(folder, name + '.json'), 'w') as f:
        json.dump({'id': tid, 'lower': meta['lower_description'], 'upper': meta['upper_description'],
                   'tiles': tiles}, f, indent=1)
    print(f'tileset {name}')


def fetch_object(name, url):
    folder = os.path.join(OUT, 'objects')
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, name + '.png'), 'wb') as f:
        f.write(get(url))
    print(f'object {name}')


def main():
    with open(SOURCES) as f:
        sources = json.load(f)
    only = set(sys.argv[1:])
    for name, spec in sources.get('characters', {}).items():
        if not only or name in only:
            fetch_character(name, spec)
    for name, tid in sources.get('tilesets', {}).items():
        if not only or name in only:
            fetch_tileset(name, tid)
    for name, url in sources.get('objects', {}).items():
        if not only or name in only:
            fetch_object(name, url)


if __name__ == '__main__':
    main()
