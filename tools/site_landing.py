"""The landing page's parade: people, pets and a few village props walking
and idling across a strip of lawn, drawn from the game's own art.

    tools/.venv/Scripts/python tools/site_landing.py <out folder>

gift.py deploy calls write_cast() into site/landing/, so the parade always
matches the game's current art. It writes, at art scale (the page scales
them up with pixelated rendering):

    cast-<n>.png      one walk strip per walker (equal-width frames)
    prop-<name>.png   a strip per prop (equal-width frames)
    ground.png        a seamless tile: lawn, the sandy path, lawn
    cast.json         what's what: frames, sizes, speeds, spacing

web/site/landing.js reads cast.json and animates them.
"""
import json
import os
import random
import sys

from PIL import Image

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)

# Who walks in the parade, left to right as they enter. Each person is an
# order's look (looks.py); a pet trots along with the person before it. Picked
# to show off the range: every skin tone, several hairstyles, outfits and
# extras, a dog and a cat.
CAST = [
    {'person': {'skin': 'light', 'hair': 'dark brown', 'outfit': 'green', 'trousers': 'denim',
                'hairstyle': 'short', 'clothes': 'shirt', 'extras': ['beard']}},
    {'person': {'skin': 'brown', 'hair': 'black', 'outfit': 'purple', 'trousers': 'navy',
                'hairstyle': 'bob', 'clothes': 'dress', 'extras': ['glasses']}},
    {'pet': {'kind': 'dog', 'coat': 'golden'}},
    {'gap': 1},
    {'person': {'skin': 'deep', 'hair': 'black', 'outfit': 'yellow', 'trousers': 'black',
                'hairstyle': 'afro', 'clothes': 'hoodie'}},
    {'person': {'skin': 'light', 'hair': 'ginger', 'outfit': 'teal', 'trousers': 'brown',
                'hairstyle': 'long wavy', 'clothes': 'coat', 'extras': ['beanie']}},
    {'pet': {'kind': 'cat', 'coat': 'black and white'}},
    {'gap': 1},
    {'person': {'skin': 'brown', 'hair': 'grey', 'outfit': 'red', 'trousers': 'beige',
                'hairstyle': 'bun', 'clothes': 'christmas jumper', 'extras': ['glasses']}},
    {'person': {'skin': 'light', 'hair': 'blonde', 'outfit': 'blue', 'trousers': 'navy',
                'hairstyle': 'buzz', 'clothes': 'jumper', 'extras': ['santa hat']}},
    {'pet': {'kind': 'dog', 'coat': 'chocolate'}},
    {'gap': 1},
]

# Props standing on the lawn, by where they sit along the strip (0 to 1) and
# which lawn row (back or front). Animated ones play their frames.
PROPS = [
    ('tree1', 0.06, 'back'), ('fountain', 0.24, 'back'), ('bigtree', 0.47, 'back'),
    ('duck', 0.66, 'front'), ('dragon', 0.82, 'back'), ('signpost', 0.36, 'front'), ('tree0', 0.95, 'front'),
]

WALK_FPS = 8        # the game's walk: four frames, about this fast
WALK_SPEED = 60     # art pixels a second (the game's 120 px/s at its 2x scale)
T = 16              # a tile, in art pixels


def _ground(seed=7, width=8):
    """Lawn over a sandy path over lawn, `width` tiles wide, seamless sideways."""
    import palette as pal
    import tiles
    rnd = random.Random(seed)
    img = Image.new('RGBA', (width * T, 3 * T))
    for i in range(width):
        img.paste(tiles.lawn(seed * 100 + i, tufts=rnd.choice((0, 1, 1, 2))), (i * T, 0))
        img.paste(tiles.lawn(seed * 100 + 50 + i, tufts=rnd.choice((0, 1, 1, 2))), (i * T, 2 * T))
    sand, speck, edge = pal.c('sand'), pal.c('cream'), pal.c('rose')
    p = img.load()
    for y in range(T, 2 * T):
        for x in range(width * T):
            p[x, y] = sand
    for x in range(width * T):        # a soft edge where the lawn meets the path
        p[x, T] = edge
        p[x, 2 * T - 1] = edge
    for _ in range(width * 5):
        p[rnd.randrange(width * T), rnd.randrange(T + 2, 2 * T - 2)] = speck
    return img


def _strip(frames):
    w = max(f.width for f in frames)
    h = max(f.height for f in frames)
    out = Image.new('RGBA', (w * len(frames), h))
    for i, f in enumerate(frames):
        out.alpha_composite(f, (i * w + (w - f.width) // 2, h - f.height))
    return out


def _trim_strip(strip, n):
    """The strip with the empty rows and columns round every frame cut away
    (the same box for every frame, so the walk doesn't wobble)."""
    w = strip.width // n
    frames = [strip.crop((i * w, 0, (i + 1) * w, strip.height)) for i in range(n)]
    boxes = [f.getbbox() for f in frames if f.getbbox()]
    if not boxes:
        return strip
    box = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
    return _strip([f.crop(box) for f in frames])


def write_cast(out_dir):
    import looks
    import people
    import pets
    import props
    os.makedirs(out_dir, exist_ok=True)
    _ground().save(os.path.join(out_dir, 'ground.png'))
    cast, slot = [], 0.0
    for i, c in enumerate(CAST):
        if 'gap' in c:
            slot += c['gap'] * 1.6
            continue
        if 'person' in c:
            p = looks.person(c['person'], 'parade', looks.HERO_DEFAULTS)
            strip, n = people.sprites(p, 'p')['p_walk_right']
            kind = 'person'
        else:
            pet = looks.pet(c['pet'])
            strip, n = pets.sprites(pet['kind'], pet['coat'])['pet_walk_right']
            kind = 'pet'
        strip = _trim_strip(strip, n)
        name = f'cast-{i}.png'
        strip.save(os.path.join(out_dir, name))
        cast.append({'img': name, 'frames': n, 'w': strip.width // n, 'h': strip.height,
                     'kind': kind, 'slot': round(slot, 2)})
        slot += 0.75 if kind == 'pet' else 1.0
    art = props.sprites('summer')
    scenery = []
    for name, at, row in PROPS:
        if name not in art:
            continue
        strip, n = art[name]
        strip = _trim_strip(strip, n)
        fname = f'prop-{name}.png'
        strip.save(os.path.join(out_dir, fname))
        scenery.append({'img': fname, 'frames': n, 'w': strip.width // n, 'h': strip.height,
                        'at': at, 'row': row, 'fps': 1.5 if name in ('fountain', 'duck') else 1.0})
    info = {'ground': {'img': 'ground.png', 'w': 8 * T, 'h': 3 * T, 'tile': T},
            'walk': {'fps': WALK_FPS, 'speed': WALK_SPEED, 'slots': round(slot, 2)},
            'cast': cast, 'props': scenery}
    with open(os.path.join(out_dir, 'cast.json'), 'w', encoding='utf-8', newline='\n') as f:
        json.dump(info, f, indent=1)
    return cast


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    made = write_cast(sys.argv[1])
    print(f'wrote {len(made)} walkers to {sys.argv[1]}')
