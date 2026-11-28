"""Props and landmarks, at art scale (16 px to a tile; make_art.py doubles
everything) and all in the palette: the trees, cottages, landmarks, furniture and
the little extras (the pet's "!", the dragon's snores, the heart, the birds).

Most are PixelLab map objects (art-src/pixellab/objects/, see
fetch_pixellab.py), cropped to their drawing. Animated props get their other
frames here, from the first: the fountain's light ripples drift (or glints
come and go on the frozen one), the sleeping dragon breathes (its body swells
and its head stays still), the duck bobs, the possum blinks. The extras are
simple enough to draw in code.

Some PixelLab objects came out small for their footprint, so they're enlarged
here (ENLARGE) instead of being generated again: Scale2x three times, sampled
down to the size wanted, put back on the palette, and any outline that came
out two pixels thick thinned to one.

bed_sleeping is the bed with the hero's head on the pillow (from people.py).
"""
import functools
import os
import random
from PIL import Image

import palette as pal
import recolour as rc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OBJECTS = os.path.join(ROOT, 'art-src', 'pixellab', 'objects')
CLEAR = (0, 0, 0, 0)
OUTLINE = pal.INK
C = pal.c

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
INDOORS = {'bed': 'bed', 'bookshelf': 'bookshelf', 'plant': 'plant', 'sofa': 'sofa', 'table': 'table'}   # and the rug, drawn here

# PixelLab objects drawn too small for their footprint, by object: how much
# bigger to make them (see enlarge()). Both themes' versions of a prop get the
# same factor, so the maps fit either.
ENLARGE = {
    'bookshelf': 1.33,                          # 12x22 -> 16x29, a whole tile wide
    'sofa': 1.28,                               # 25x14 -> 32x18, its two tiles
    'fountain': 1.5, 'fountain_frozen': 1.5,    # about 47x50 on its 3x2 tiles
    'bigtree': 1.45, 'xmas_tree': 1.3, 'bigtree_snow': 1.45,
    'dragon': 1.8, 'dragon_snow': 1.8,          # about 55x45 on its 4x2 tiles
}

# What the code draws differently by theme: the fountain ripples, or twinkles
# when it's frozen; the blanket at the end is gingham or tartan; and which
# props stood on a patch of summer grass that should now be snow.
FROZEN = {'winter'}
BLANKET = {'summer': 'gingham', 'winter': 'tartan'}
SNOW_UNDER = {}   # every 16 px prop is drawn with no ground under it

# Each sleeping dragon (by PixelLab object): eyes to draw shut (boxes in its
# image; both are drawn asleep already, so none), and its breathing (see
# breathe): the head is left of head_right and stays still; the body's rise
# fades in up to body_left; the top of its back is about back_top and its
# feet are on ground. These are in the PixelLab image as it was drawn, before
# ENLARGE. One breath, in px of rise per frame.
DRAGONS = {
    'dragon': {'eyes': [], 'body': {'head_right': 33, 'body_left': 37, 'back_top': 15, 'ground': 36}},
    'dragon_snow': {'eyes': [], 'body': {'head_right': 33, 'body_left': 37, 'back_top': 15, 'ground': 36}},
}
DRAGON_BREATH = [0, 1, 1, 0]
# Each possum's eyes: (x0, y0, x1, y1, the row the shut eye's line is drawn
# on). It blinks on one frame in POSSUM_BLINK. At 16 px its eyes are a pixel
# or two, so none are listed and it just sits.
POSSUMS = {'possum': [], 'possum_snow': []}
POSSUM_BLINK = 8


@functools.lru_cache(maxsize=None)
def obj(name):
    img = pal.snap(Image.open(os.path.join(OBJECTS, name + '.png')))
    return enlarge(img, ENLARGE[name]) if name in ENLARGE else img


# ---------------------------------------------------------------------------
# enlarging pixel art
# ---------------------------------------------------------------------------
def scale2x(img):
    """Scale2x (EPX): every pixel becomes four, rounding off diagonal steps
    without adding colours."""
    W, H = img.size
    p = img.load()
    out = Image.new('RGBA', (W * 2, H * 2), CLEAR)
    q = out.load()
    for y in range(H):
        for x in range(W):
            P = p[x, y]
            A = p[x, y - 1] if y > 0 else P
            B = p[x + 1, y] if x < W - 1 else P
            L = p[x - 1, y] if x > 0 else P
            D = p[x, y + 1] if y < H - 1 else P
            q[2 * x, 2 * y] = A if L == A and L != D and A != B else P
            q[2 * x + 1, 2 * y] = B if A == B and A != L and B != D else P
            q[2 * x, 2 * y + 1] = L if D == L and D != B and L != A else P
            q[2 * x + 1, 2 * y + 1] = D if B == D and B != A and D != L else P
    return out


def thin_outline(img):
    """An outer outline that came out two pixels thick goes back to one: an
    ink pixel just inside the outer outline, with fill on its other side,
    takes that fill's colour."""
    W, H = img.size
    p = img.load()
    out = img.copy()
    q = out.load()
    ink = OUTLINE[:3]
    def clear(x, y):
        return not (0 <= x < W and 0 <= y < H) or p[x, y][3] == 0
    def outer(x, y):
        return (not clear(x, y) and p[x, y][:3] == ink
                and any(clear(x + dx, y + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))))
    for y in range(H):
        for x in range(W):
            if clear(x, y) or p[x, y][:3] != ink or outer(x, y):
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if outer(x - dx, y - dy) and not clear(x + dx, y + dy) and p[x + dx, y + dy][:3] != ink:
                    q[x, y] = p[x + dx, y + dy]
                    break
    return out


def enlarge(img, factor):
    """Pixel art made `factor` times bigger (any factor, such as 1.5) without
    blurring it or doubling some rows and not others: Scale2x three times
    (8x, curves kept smooth), sampled down to the new size, then back on the
    palette with the outline one pixel thick."""
    src = img.copy()
    p = src.load()
    for y in range(src.height):
        for x in range(src.width):   # one transparent value, so Scale2x sees them as equal
            p[x, y] = CLEAR if p[x, y][3] < 128 else p[x, y][:3] + (255,)
    big = scale2x(scale2x(scale2x(src)))
    W, H = round(img.width * factor), round(img.height * factor)
    out = Image.new('RGBA', (W, H), CLEAR)
    b, q = big.load(), out.load()
    for y in range(H):
        for x in range(W):
            q[x, y] = b[min(big.width - 1, int((x + 0.5) * big.width / W)),
                        min(big.height - 1, int((y + 0.5) * big.height / H))]
    return thin_outline(pal.snap(out))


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
        if all(abs(x - a) + abs(y - b) > 6 for a, b in chosen):
            chosen.append((x, y))
            if len(chosen) == count:
                break
    for x, y in chosen:
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            p[x + dx, y + dy] = pal.lighter(p[x + dx, y + dy])
        p[x, y] = pal.CREAM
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


def breathe(img, amount, head_right, body_left, back_top, ground):
    """Breathing in: the body swells by up to `amount` px, rising most along
    the top of its back and not at all at its feet, and bulging a little
    out at the back. The head stays exactly still, and between head and body
    the rise fades in over a few columns, so nothing tears along a line (the
    old version lifted everything above one row, head and all)."""
    def smooth(a, b, x):
        t = min(1.0, max(0.0, (x - a) / (b - a)))
        return t * t * (3 - 2 * t)
    W, H = img.size
    out = Image.new('RGBA', img.size, CLEAR)
    p, q = img.load(), out.load()
    for y in range(H):
        v = min(1.0, max(0.0, (ground - y) / (ground - back_top)))
        for x in range(W):
            u = smooth(head_right, body_left, x)
            dy = int(amount * u * v + 0.5)
            dx = int(amount * 0.5 * smooth(body_left + 6, W - 16, x) * v + 0.5)
            sx, sy = x - dx, y + dy
            if 0 <= sx < W and 0 <= sy < H:
                q[x, y] = p[sx, sy]
    return out


def blink(img, eyes):
    """Eyes shut for a moment: each eye becomes the face around it, with a
    dark line across it."""
    out = img.copy()
    p = out.load()
    for x0, y0, x1, y1, line in eyes:
        face = {}
        for x in range(x0 - 2, x1 + 3):
            for y in range(y0 - 2, y1 + 3):
                c = p[x, y]
                if c[3] and not (x0 <= x <= x1 and y0 <= y <= y1) and rc.hsv(c)[1] < 0.25 and rc.hsv(c)[2] > 0.6:
                    face[c] = face.get(c, 0) + 1
        skin = rc.most_common(face)
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                p[x, y] = OUTLINE if y == line else skin
    return out


def bob(img, dy=1):
    out = Image.new('RGBA', (img.width, img.height + dy), CLEAR)
    out.alpha_composite(img, (0, dy))
    return out.crop((0, 0, img.width, img.height))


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
    """The pet's "!" when it's excited."""
    rows = [
        ".wwwww.",
        "wwwrwwg",
        "wwwrwwg",
        "wwwrwwg",
        "wwwwwwg",
        "wwwrwwg",
        ".wwwwg.",
        "..ww...",
        "..w....",
    ]
    return outline(from_rows(rows, {'w': C('cream'), 'g': C('sand'), 'r': C('pink')}))


def zzz(frame):
    """The sleeping dragon's snores: a big z and a little one, rising."""
    img = Image.new('RGBA', (11, 11), CLEAR)
    def z(x, y, s):
        for i in range(s + 1):
            img.putpixel((x + i, y), C('cream'))
            img.putpixel((x + i, y + s), C('cream'))
            img.putpixel((x + s - i, y + i), C('cream'))
    z(1, 6 - frame, 3)
    z(6, 2 - frame + 1, 2)
    return outline(img)


def heart():
    rows = [
        ".RR.RR.",
        "RwRRRRR",
        "RRRRRRd",
        ".RRRRd.",
        "..RRd..",
        "...d...",
    ]
    return outline(from_rows(rows, {'R': C('pink'), 'w': C('cream'), 'd': C('red')}))


def bird(frame):
    up = ["#....#", ".#..#.", "..##.."]
    down = ["..##..", ".#..#.", "#....#"]
    img = from_rows(up if frame == 0 else down, {'#': C('navy')})
    out = Image.new('RGBA', (8, 8), CLEAR)
    out.alpha_composite(img, (1, 2))
    return out


MAT = 48   # the picnic blanket's size: 3x3 tiles, room for two people lying down and the pet


def picnic_mat():
    """A red and white checked blanket with a fringe, spread flat (3x3 tiles)."""
    W = H = MAT
    img = Image.new('RGBA', (W, H), CLEAR)
    red, pink, cream = C('pink'), C('sand'), C('cream')
    for y in range(1, H - 1):
        for x in range(1, W - 1):
            a, b = ((x - 1) // 4) % 2, ((y - 1) // 4) % 2
            c = red if a and b else cream if not a and not b else pink
            if x >= W - 2 or y >= H - 2:   # the far edges in shadow
                c = pal.darker(c)
            img.putpixel((x, y), c)
    for x in range(2, W - 2, 2):   # fringe
        img.putpixel((x, 0), cream)
        img.putpixel((x, H - 1), cream)
    return img


def tartan_mat():
    """A red tartan wool blanket with a fringe, for a picnic in the snow. Each
    pixel takes its column's stripe or its row's in a diagonal twill, so the
    green bands blend where they cross the red like a real weave."""
    W = H = MAT
    img = Image.new('RGBA', (W, H), CLEAR)
    stripes = 'GGRRRYRR'
    col = {'G': C('deep_teal'), 'R': C('red'), 'Y': C('gold')}
    cream = C('cream')
    for y in range(1, H - 1):
        for x in range(1, W - 1):
            warp, weft = stripes[(x - 1) % 8], stripes[(y - 1) % 8]
            c = col[warp] if (x + y) % 2 else col[weft]
            if x >= W - 2 or y >= H - 2:
                c = pal.darker(c)
            img.putpixel((x, y), c)
    for x in range(2, W - 2, 2):   # fringe
        img.putpixel((x, 0), cream)
        img.putpixel((x, H - 1), cream)
    return img


def rug():
    """The rug in each room (4x3 tiles), lying flat: a red field inside a plum
    border dotted with gold, a gold diamond in the middle with smaller ones
    round it, and cream tassels at both ends. (PixelLab dropped the red as
    background, so it's drawn here.)"""
    W, H = 60, 44
    img = Image.new('RGBA', (W, H), CLEAR)
    x0, x1, y0, y1 = 2, W - 3, 0, H - 1
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            edge = min(x - x0, x1 - x, y - y0, y1 - y)
            if edge == 0:
                c = OUTLINE
            elif edge <= 4:
                c = C('gold') if edge == 2 and (x + y) % 4 == 0 else C('plum')
            elif edge == 5:
                c = C('gold')
            else:
                c = C('red')
                cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                d = abs(x - cx) / 13 + abs(y - cy) / 9
                if d <= 1:
                    c = C('gold') if d > 0.55 else C('orange') if d > 0.2 else C('red')
                for qx, qy in ((x0 + 13, y0 + 11), (x1 - 13, y0 + 11), (x0 + 13, y1 - 11), (x1 - 13, y1 - 11)):
                    if abs(x - qx) / 3 + abs(y - qy) / 2 <= 1:
                        c = C('gold')
            img.putpixel((x, y), c)
    for y in range(y0 + 2, y1 - 1, 2):   # tassels
        for x in (0, 1, W - 2, W - 1):
            img.putpixel((x, y), C('cream'))
    return img


def grassy(c, x, y):
    """Green grass under a summer prop."""
    h, s, v = rc.hsv(c)
    return 55 <= h <= 110 and s > 0.3


def bed_sleeping(bed, head, pillow_y=4, blanket_y=None):
    """The bed with a head on the pillow and the blanket pulled up over the rest."""
    b = bed.copy()
    if blanket_y is None:
        blanket_y = pillow_y + head.height - 2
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
            img = pal.snap(rc.to_snow(img, grassy))
        out[name] = (crop(img), 1)
    f = obj(names['fountain'])
    f = crop(pal.snap(rc.to_snow(f, grassy)) if 'fountain' in SNOW_UNDER.get(theme, []) else f)
    out['fountain'] = (strip([twinkle(f, 1), twinkle(f, 2)] if theme in FROZEN else [f, shimmer(f)]), 2)
    dragon = DRAGONS[names['dragon']]
    k = ENLARGE.get(names['dragon'], 1)
    body = {key: round(v * k) for key, v in dragon['body'].items()}
    d = close_eyes(obj(names['dragon']), [tuple(round(v * k) for v in box) for box in dragon['eyes']])
    breaths = [breathe(d, a, **body) for a in DRAGON_BREATH]
    box = breaths[0].getbbox()
    for b in breaths[1:]:
        bb = b.getbbox()
        box = (min(box[0], bb[0]), min(box[1], bb[1]), max(box[2], bb[2]), max(box[3], bb[3]))
    out['dragon'] = (strip([b.crop(box) for b in breaths]), len(breaths))
    duck = crop(obj(names['duck']))
    canvas = Image.new('RGBA', (duck.width, duck.height + 1), CLEAR)   # room to bob
    canvas.alpha_composite(duck, (0, 0))
    out['duck'] = (strip([canvas, bob(canvas)]), 2)
    pos = obj(names['possum'])
    box = pos.getbbox()
    shut = blink(pos, POSSUMS[names['possum']]).crop(box)
    out['possum'] = (strip([pos.crop(box)] * (POSSUM_BLINK - 1) + [shut]), POSSUM_BLINK)
    for name, src in INDOORS.items():
        out[name] = (crop(obj(names.get(name, src))), 1)
    out['rug'] = (rug(), 1)
    out['bed_sleeping'] = (bed_sleeping(out['bed'][0], sleeper_head) if sleeper_head is not None else out['bed'][0], 1)
    out['picnic_mat'] = (tartan_mat() if BLANKET.get(theme) == 'tartan' else picnic_mat(), 1)
    out['bubble'] = (bubble(), 1)
    out['zzz'] = (strip([zzz(0), zzz(1)]), 2)
    out['heart'] = (heart(), 1)
    out['bird'] = (strip([bird(0), bird(1)]), 2)
    return out
