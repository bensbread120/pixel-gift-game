"""Props and landmarks, drawn 1:1: the trees, cottages, landmarks, furniture and
the little extras (the pet's "!", the dragon's snores, the heart, the birds).

Most are PixelLab map objects (art-src/pixellab/objects/, see
fetch_pixellab.py), cropped to their drawing. Where the game wants two frames
(the fountain, the sleeping dragon, the ducks, the possum), the second frame
is made here from the first: the water's light ripples drift, the dragon
breathes, the duck bobs, the possum ducks behind its bush. The extras are
simple enough to draw in code.

bed_sleeping is the bed with the hero's head on the pillow (from people.py).
"""
import functools
import os
import random
from PIL import Image

import recolour as rc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OBJECTS = os.path.join(ROOT, 'art-src', 'pixellab', 'objects')
CLEAR = (0, 0, 0, 0)
OUTLINE = (0, 0, 0, 255)

# sprite name -> PixelLab object, by theme. The winter objects are the summer
# ones redrawn in snow by PixelLab's image edit (same outline and footprint),
# so they fit the same maps.
THEMES = {
    'summer': {
        'tree0': 'tree_round', 'tree1': 'tree_pine', 'tree2': 'tree_autumn', 'bigtree': 'bigtree',
        'cottage_red': 'cottage_red', 'cottage_blue': 'cottage_blue', 'cottage_green': 'cottage_green',
        'fountain': 'fountain', 'dragon': 'dragon', 'stall': 'stall', 'basket': 'basket',
        'signpost': 'signpost', 'lamppost': 'lamppost', 'duck': 'duck', 'possum': 'possum',
    },
    'winter': {
        'tree0': 'tree_round_snow', 'tree1': 'tree_pine_snow', 'tree2': 'tree_bare_snow', 'bigtree': 'xmas_tree',
        'cottage_red': 'cottage_red_snow', 'cottage_blue': 'cottage_blue_snow', 'cottage_green': 'cottage_green_snow',
        'fountain': 'fountain_frozen', 'dragon': 'dragon_snow', 'stall': 'stall_xmas', 'basket': 'basket',
        'signpost': 'signpost_snow', 'lamppost': 'lamppost_snow', 'duck': 'duck', 'possum': 'possum_snow',
        'plant': 'poinsettia', 'snowman': 'snowman',
    },
}
# The summer oak in snow (bigtree_snow) is kept for a plain-winter theme
# without Christmas: the winter village has a Christmas tree in its place.
INDOORS = {'bed': 'bed', 'bookshelf': 'bookshelf', 'plant': 'plant', 'sofa': 'sofa', 'table': 'table', 'rug': 'rug'}

# What the code draws differently by theme: the fountain ripples, or twinkles
# when it's frozen; the blanket at the end is gingham or tartan; and which
# props stood on a patch of summer grass that should now be snow.
FROZEN = {'winter'}
BLANKET = {'summer': 'gingham', 'winter': 'tartan'}
SNOW_UNDER = {'winter': ['signpost', 'fountain']}

# The sleeping dragon's eyes (boxes in its PixelLab image), drawn shut.
DRAGON_EYES = [(53, 54, 62, 64), (32, 60, 41, 68)]
DRAGON_BREATH_ROW = 50   # rows above this rise a pixel on the second frame


@functools.lru_cache(maxsize=None)
def obj(name):
    return Image.open(os.path.join(OBJECTS, name + '.png')).convert('RGBA')


def crop(img):
    return img.crop(img.getbbox())


def strip(imgs):
    w = max(i.width for i in imgs)
    h = max(i.height for i in imgs)
    out = Image.new('RGBA', (w * len(imgs), h), CLEAR)
    for k, im in enumerate(imgs):
        out.alpha_composite(im, (k * w + (w - im.width) // 2, h - im.height))
    return out


# ---------------------------------------------------------------------------
# second frames
# ---------------------------------------------------------------------------
def shimmer(img):
    """Water's light pixels (pale, bluish) drift two pixels right, over water."""
    out = img.copy()
    p, q = img.load(), out.load()
    W, H = img.size
    def watery(c):
        h, s, v = rc.hsv(c)
        return c[3] and 180 <= h <= 215 and s > 0.3
    def light(c):
        h, s, v = rc.hsv(c)
        return c[3] and v > 0.9 and s < 0.3
    lights = [(x, y) for y in range(H) for x in range(W) if light(p[x, y])
              and any(watery(p[x + dx, y]) for dx in (-2, -1, 1, 2) if 0 <= x + dx < W)]
    for x, y in lights:
        # fill with the nearest water colour on the row
        for dx in (1, -1, 2, -2, 3, -3):
            if 0 <= x + dx < W and watery(p[x + dx, y]):
                q[x, y] = p[x + dx, y]
                break
    for x, y in lights:
        if x + 2 < W and (watery(p[x + 2, y]) or light(p[x + 2, y])):
            q[x + 2, y] = p[x, y]
    return out


def twinkle(img, seed, count=3):
    """Glints on ice and snow: a few tiny four-point sparkles, different on
    each frame, so they come and go."""
    out = img.copy()
    p = out.load()
    W, H = img.size
    def icy(c):
        h, s, v = rc.hsv(c)
        return c[3] and 180 <= h <= 225 and 0.08 <= s <= 0.5 and v > 0.7
    spots = [(x, y) for y in range(1, H - 1) for x in range(1, W - 1)
             if all(icy(p[x + dx, y + dy]) for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)))]
    rnd = random.Random(seed)
    rnd.shuffle(spots)
    chosen = []
    for x, y in spots:
        if all(abs(x - a) + abs(y - b) > 12 for a, b in chosen):
            chosen.append((x, y))
            if len(chosen) == count:
                break
    for x, y in chosen:
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            p[x + dx, y + dy] = rc.mix(p[x + dx, y + dy], (255, 255, 255, 255), 0.6)
        p[x, y] = (255, 255, 255, 255)
    return out


def close_eyes(img, boxes):
    """Eyes drawn shut: the dark eye and its glint become face, with a little arc."""
    out = img.copy()
    p = out.load()
    for x0, y0, x1, y1 in boxes:
        eye = [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)
               if p[x, y][3] and (rc.hsv(p[x, y])[2] < 0.3 or (rc.hsv(p[x, y])[1] < 0.15 and rc.hsv(p[x, y])[2] > 0.85))]
        if not eye:
            continue
        ring = {}
        for x in range(x0 - 2, x1 + 3):
            for y in range(y0 - 2, y1 + 3):
                if (x, y) not in eye and 0 <= x < img.width and 0 <= y < img.height:
                    c = p[x, y]
                    if c[3] and rc.hsv(c)[2] > 0.35 and rc.hsv(c)[1] > 0.3:
                        ring[c] = ring.get(c, 0) + 1
        face = rc.most_common(ring)
        for x, y in eye:
            p[x, y] = face
        ex0, ex1 = min(x for x, _ in eye), max(x for x, _ in eye)
        ym = (min(y for _, y in eye) + max(y for _, y in eye)) // 2 + 1
        for x in range(ex0, ex1 + 1):
            p[x, ym + (1 if ex0 < x < ex1 else 0)] = OUTLINE
    return out


def breathe(img, row):
    """The body swells: everything above `row` rises a pixel."""
    out = Image.new('RGBA', img.size, CLEAR)
    out.alpha_composite(img.crop((0, 1, img.width, row + 1)), (0, 0))
    out.alpha_composite(img.crop((0, row, img.width, img.height)), (0, row))
    return out


def bob(img, dy=1):
    out = Image.new('RGBA', (img.width, img.height + dy), CLEAR)
    out.alpha_composite(img, (0, dy))
    return out.crop((0, 0, img.width, img.height))


def peek(img):
    """The possum ducks into its bush: only what's above the leaves, moved down
    behind them, so just its ears show."""
    leafy = lambda c: c[3] and 60 <= rc.hsv(c)[0] <= 170 and rc.hsv(c)[1] > 0.25
    p = img.load()
    W, H = img.size
    bush = Image.new('RGBA', img.size, CLEAR)
    animal = Image.new('RGBA', img.size, CLEAR)
    b, a = bush.load(), animal.load()
    top = {}
    for x in range(W):
        ys = [y for y in range(H) if leafy(p[x, y])]
        top[x] = min(ys) if ys else H
    for y in range(H):
        for x in range(W):
            c = p[x, y]
            if not c[3]:
                continue
            if y >= top[x] - 1:
                b[x, y] = c
            else:
                a[x, y] = c
    out = Image.new('RGBA', img.size, CLEAR)
    out.alpha_composite(animal.crop((0, 0, W, H - 6)), (0, 6))
    # the bush in front hides everything the animal now overlaps
    out.alpha_composite(bush)
    return out


# ---------------------------------------------------------------------------
# drawn extras
# ---------------------------------------------------------------------------
def outline(img, c=OUTLINE):
    out = img.copy()
    p, q = img.load(), out.load()
    for y in range(img.height):
        for x in range(img.width):
            if p[x, y][3]:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                xx, yy = x + dx, y + dy
                if 0 <= xx < img.width and 0 <= yy < img.height and p[xx, yy][3]:
                    q[x, y] = c
                    break
    return out


def from_rows(rows, palette):
    img = Image.new('RGBA', (len(rows[0]), len(rows)), CLEAR)
    for y, r in enumerate(rows):
        for x, ch in enumerate(r):
            if ch in palette:
                img.putpixel((x, y), palette[ch])
    return img


def bubble():
    rows = [
        "..wwwwwwwwww..",
        ".wwwwwwwwwwww.",
        "wwwwwrrrrwwwwg",
        "wwwwwrRRrwwwwg",
        "wwwwwrRRrwwwwg",
        "wwwwwrRRrwwwwg",
        "wwwwwrRRrwwwwg",
        "wwwwwwrrwwwwwg",
        "wwwwwwwwwwwwwg",
        "wwwwwwrrwwwwwg",
        "wwwwwrRRrwwwwg",
        "wwwwwwrrwwwwwg",
        ".wwwwwwwwwwwg.",
        "..gggwwwggggg.",
        ".....www......",
        ".....ww.......",
        ".....w........",
    ]
    pal = {'w': (255, 255, 255, 255), 'g': (214, 208, 228, 255), 'r': (224, 72, 72, 255), 'R': (255, 120, 110, 255)}
    return outline(from_rows(rows, pal))


def zzz(frame):
    img = Image.new('RGBA', (18, 18), CLEAR)
    def z(x, y, s):
        for i in range(s + 1):
            img.putpixel((x + i, y), (255, 255, 255, 255))
            img.putpixel((x + i, y + s), (255, 255, 255, 255))
            img.putpixel((x + s - i, y + i), (255, 255, 255, 255))
    z(2, 10 - frame, 5)
    z(10, 3 - frame + 1, 3)
    return outline(img)


def heart():
    rows = [
        ".RRR...RRR.",
        "RwwRR.RRRRR",
        "RwRRRRRRRRR",
        "RRRRRRRRRRR",
        "RRRRRRRRRRd",
        ".RRRRRRRRd.",
        "..RRRRRRd..",
        "...RRRRd...",
        "....RRd....",
        ".....d.....",
    ]
    pal = {'R': (232, 72, 90, 255), 'w': (255, 190, 196, 255), 'd': (176, 40, 64, 255)}
    return outline(from_rows(rows, pal))


def bird(frame):
    up = ["#.........#", ".#.......#.", "..#.....#..", "...##.##...", ".....#....."]
    down = [".....#.....", "...##.##...", "..#.....#..", ".#.......#.", "#.........#"]
    img = from_rows(up if frame == 0 else down, {'#': (60, 62, 78, 255)})
    out = Image.new('RGBA', (16, 16), CLEAR)
    out.alpha_composite(img, (2, 5))
    return out


def picnic_mat():
    """A red and white checked blanket with a fringe, spread flat."""
    W = H = 64
    img = Image.new('RGBA', (W, H), CLEAR)
    red, pink, cream = (214, 72, 80), (240, 150, 150), (252, 242, 232)
    for y in range(2, H - 2):
        for x in range(2, W - 2):
            a, b = ((x - 2) // 6) % 2, ((y - 2) // 6) % 2
            c = red if a and b else cream if not a and not b else pink
            # a soft weave and a little shading towards the bottom right
            if (x + y) % 4 == 0:
                c = rc.mix(c + (255,), (90, 40, 60, 255), 0.06)[:3]
            if x > W - 6 or y > H - 6:
                c = rc.mix(c + (255,), (60, 30, 60, 255), 0.12)[:3]
            img.putpixel((x, y), c + (255,))
    for x in range(3, W - 3, 2):   # fringe
        img.putpixel((x, 1), cream + (255,))
        img.putpixel((x, H - 2), cream + (255,))
    return img


def tartan_mat():
    """A red tartan wool blanket with a fringe, for a picnic in the snow. Each
    pixel takes its column's stripe or its row's, in a diagonal twill, so the
    green bands blend where they cross the red like a real weave."""
    W = H = 64
    img = Image.new('RGBA', (W, H), CLEAR)
    stripes = 'GGGGRRRRRYRRRRRR'
    col = {'G': (36, 86, 60), 'R': (196, 48, 56), 'Y': (244, 214, 140)}
    cream = (246, 232, 204)
    for y in range(2, H - 2):
        for x in range(2, W - 2):
            warp, weft = stripes[(x - 2) % 16], stripes[(y - 2) % 16]
            c = col[warp] if (x + y) % 4 < 2 else col[weft]
            if x > W - 6 or y > H - 6:   # a little shading towards the bottom right
                c = rc.mix(c + (255,), (40, 20, 40, 255), 0.14)[:3]
            img.putpixel((x, y), c + (255,))
    for x in range(3, W - 3, 2):   # fringe
        img.putpixel((x, 1), cream + (255,))
        img.putpixel((x, H - 2), cream + (255,))
    return img


def grassy(c, x, y):
    """Green grass under a summer prop."""
    h, s, v = rc.hsv(c)
    return 55 <= h <= 110 and s > 0.3


def bed_sleeping(bed, head, pillow_y=8, blanket_y=None):
    """The bed with a head on the pillow and the blanket pulled up over the rest."""
    b = bed.copy()
    if blanket_y is None:
        blanket_y = pillow_y + head.height - 4
    x = (b.width - head.width) // 2
    b.alpha_composite(head, (x, pillow_y))
    # tuck in: the bed's own pixels from the blanket's top edge down go back on top
    cover = bed.crop((0, blanket_y, bed.width, bed.height))
    b.alpha_composite(cover, (0, blanket_y))
    return b


# ---------------------------------------------------------------------------
# all props
# ---------------------------------------------------------------------------
def sprites(theme='summer', sleeper_head=None):
    """name -> (strip, frames). sleeper_head: the hero's head for bed_sleeping."""
    names = THEMES[theme]
    out = {}
    for name, src in names.items():
        if name in ('fountain', 'dragon', 'duck', 'possum') or name in INDOORS:
            continue
        img = obj(src)
        if name in SNOW_UNDER.get(theme, []):
            img = rc.to_snow(img, grassy)
        out[name] = (crop(img), 1)
    f = obj(names['fountain'])
    f = crop(rc.to_snow(f, grassy) if 'fountain' in SNOW_UNDER.get(theme, []) else f)
    out['fountain'] = (strip([twinkle(f, 1), twinkle(f, 2)] if theme in FROZEN else [f, shimmer(f)]), 2)
    d = close_eyes(obj(names['dragon']), DRAGON_EYES)
    d2 = breathe(d, DRAGON_BREATH_ROW)
    box = d.getbbox()
    box = (box[0], box[1] - 1, box[2], box[3])
    out['dragon'] = (strip([d.crop(box), d2.crop(box)]), 2)
    duck = crop(obj(names['duck']))
    canvas = Image.new('RGBA', (duck.width, duck.height + 1), CLEAR)   # room to bob
    canvas.alpha_composite(duck, (0, 0))
    out['duck'] = (strip([canvas, bob(canvas)]), 2)
    pos = crop(obj(names['possum']))
    out['possum'] = (strip([peek(pos), pos]), 2)
    for name, src in INDOORS.items():
        out[name] = (crop(obj(names.get(name, src))), 1)
    out['bed_sleeping'] = (bed_sleeping(out['bed'][0], sleeper_head) if sleeper_head is not None else out['bed'][0], 1)
    out['picnic_mat'] = (tartan_mat() if BLANKET.get(theme) == 'tartan' else picnic_mat(), 1)
    out['bubble'] = (bubble(), 1)
    out['zzz'] = (strip([zzz(0), zzz(1)]), 2)
    out['heart'] = (heart(), 1)
    out['bird'] = (strip([bird(0), bird(1)]), 2)
    return out


def dragon_snore_offset(dragon_strip, frames=2):
    """Where the zzz floats: above the dragon's head (its face is on the left)."""
    fw = dragon_strip.width // frames
    return fw // 2 + 4, -14
