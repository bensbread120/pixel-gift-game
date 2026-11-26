"""Ground tiles, 32x32 and drawn 1:1: every kind of ground a map can use.

Most of the ground comes from PixelLab top-down tilesets (art-src/pixellab/
tilesets/), which are corner (Wang) sets: 16 tiles joining two terrains by
which of a tile's four corners are which. The game instead picks one of 47
tiles per cell by which of its eight NEIGHBOURS are the same kind (a blob
autotile), so blob_tiles() turns a corner set into a blob set: each 32px
tile is four 16px quarters, each cut from the corner tile whose boundary runs
the right way, offset so the bank sits a few pixels inside the cell. Plain
ground (grass, floor) then needs no variants, the bank never spills into the
next cell, and inner corners (a pond's bend) get a proper curve of bank.

Hedges are a tileset too (the hedge is the upper terrain, raised above the
grass). The rest (fences, bridges, walls, stairs, the doormat) is drawn here,
and rocks and flowerbeds are PixelLab objects stood on grass.

A theme (summer, winter) picks which tilesets and objects the ground uses;
GROUND says what each map character means (make_art.py writes it to
assets/ground.txt for the game).
"""
import functools
import json
import os
import random
from PIL import Image

import recolour as rc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TILESETS = os.path.join(ROOT, 'art-src', 'pixellab', 'tilesets')
OBJECTS = os.path.join(ROOT, 'art-src', 'pixellab', 'objects')
T, H = 32, 16
N_, E_, S_, W_ = 1, 2, 4, 8
OUTLINE = (0, 0, 0, 255)
CLEAR = (0, 0, 0, 0)

THEMES = {
    'summer': {
        'path': 'grass_path', 'water': 'grass_water', 'meadow': 'grass_meadow',
        'hedge': 'grass_hedge', 'rock': 'rock', 'flowerbed': 'planter', 'floor': 'floor',
        'flowers': [(255, 255, 255), (255, 224, 102), (255, 154, 176), (199, 155, 255), (255, 122, 107)],
        'meadow_flowers': [(255, 255, 255), (255, 106, 106), (199, 155, 255), (111, 176, 255)],
    },
    # The snowy village. The snow tile is nearly one flat colour, so plain snow
    # gets faint drifts and sparkles, and the decorations are dry grass, twigs
    # and bird tracks on the snow and rose hips in the frosty meadow instead of
    # flowers; fences wear snow on their posts and rails; and snow falls
    # outdoors ('weather' goes to ground.txt for the game).
    'winter': {
        'path': 'snow_path', 'water': 'snow_water', 'meadow': 'snow_meadow',
        'hedge': 'snow_hedge', 'rock': 'rock_snow', 'flowerbed': 'planter_snow', 'floor': 'floor',
        'snow': True, 'weather': 'snow',
    },
}


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=None)
def wang(name):
    """corner tuple (NW, NE, SW, SE), each 'L' lower or 'U' upper -> tile image."""
    sheet = Image.open(os.path.join(TILESETS, name + '.png')).convert('RGBA')
    with open(os.path.join(TILESETS, name + '.json')) as f:
        meta = json.load(f)
    tiles = {}
    for t in meta['tiles']:
        c, b = t['corners'], t['box']
        key = tuple('L' if c[k] == 'lower' else 'U' for k in ('NW', 'NE', 'SW', 'SE'))
        tiles[key] = sheet.crop((b['x'], b['y'], b['x'] + b['width'], b['y'] + b['height']))
    return tiles


@functools.lru_cache(maxsize=None)
def obj(name):
    return Image.open(os.path.join(OBJECTS, name + '.png')).convert('RGBA')


NE_, SE_, SW_, NW_ = 16, 32, 64, 128


def blob_mask(m):
    """A diagonal neighbour only matters when both of its sides join too."""
    if m & (N_ | E_) != N_ | E_:
        m &= ~NE_
    if m & (S_ | E_) != S_ | E_:
        m &= ~SE_
    if m & (S_ | W_) != S_ | W_:
        m &= ~SW_
    if m & (N_ | W_) != N_ | W_:
        m &= ~NW_
    return m


# The 47 blob tiles' masks, in the order the game expects them (world.h, blobIndex).
BLOB_MASKS = [m for m in range(256) if blob_mask(m) == m]


def blob_tiles(name, margin=4, region='L'):
    """47 blob autotiles for the `region` terrain ('L' lower, 'U' upper) of a
    corner tileset, one per mask in BLOB_MASKS (N, E, S, W, NE, SE, SW, NW
    bits of same-kind neighbours). Each 32px tile is four 16px quarters, and
    each quarter depends on its two sides and the diagonal between them: an
    outer corner, an edge either way, an inner corner (both sides join but
    the diagonal doesn't: cut round the middle of a three-corner tile), or
    plain ground. Edges are offset so the bank sits `margin` px inside the cell."""
    wt = wang(name)
    R, O = region, 'U' if region == 'L' else 'L'
    a, b = H - margin, margin
    W = lambda *k: wt[k]
    out = []
    for m in BLOB_MASKS:
        n, e, s, w = bool(m & N_), bool(m & E_), bool(m & S_), bool(m & W_)
        ne, se, sw, nw = bool(m & NE_), bool(m & SE_), bool(m & SW_), bool(m & NW_)
        q = []
        q.append(((0, 0),) + (((W(R, R, R, R), 0, 0) if nw else (W(O, R, R, R), a, a)) if n and w else
                              (W(O, R, O, R), a, 0) if n else (W(O, O, R, R), 0, a) if w else (W(O, O, O, R), a, a)))
        q.append(((H, 0),) + (((W(R, R, R, R), H, 0) if ne else (W(R, O, R, R), b, a)) if n and e else
                              (W(R, O, R, O), b, 0) if n else (W(O, O, R, R), H, a) if e else (W(O, O, R, O), b, a)))
        q.append(((0, H),) + (((W(R, R, R, R), 0, H) if sw else (W(R, R, O, R), a, b)) if s and w else
                              (W(O, R, O, R), a, H) if s else (W(R, R, O, O), 0, b) if w else (W(O, R, O, O), a, b)))
        q.append(((H, H),) + (((W(R, R, R, R), H, H) if se else (W(R, R, R, O), b, b)) if s and e else
                              (W(R, O, R, O), b, H) if s else (W(R, R, O, O), H, b) if e else (W(R, O, O, O), b, b)))
        tile = Image.new('RGBA', (T, T))
        for (qx, qy), src, x0, y0 in q:
            tile.paste(src.crop((x0, y0, x0 + H, y0 + H)), (qx, qy))
        out.append(tile)
    return out


def plain(name, region='U'):
    return wang(name)[(region,) * 4]


def flips(tile):
    """Four looks of one seamless tile (mirrored), to break up the repeat."""
    return [tile, tile.transpose(Image.FLIP_LEFT_RIGHT), tile.transpose(Image.FLIP_TOP_BOTTOM),
            tile.transpose(Image.FLIP_LEFT_RIGHT).transpose(Image.FLIP_TOP_BOTTOM)]


def put(img, x, y, c):
    if 0 <= x < img.width and 0 <= y < img.height:
        img.putpixel((int(x), int(y)), tuple(c[:3]) + (255,))


def shade(c, t):
    return rc.mix(c + (255,) if len(c) == 3 else c, (38, 30, 72, 255), t) if t > 0 else rc.mix(c + (255,) if len(c) == 3 else c, (255, 246, 196, 255), -t)


def flower_tile(base, seed, colours, count=3):
    """Grass with a few little flowers: a plus of petals round a yellow middle."""
    rnd = random.Random(seed)
    t = base.copy()
    spots = []
    for _ in range(count):
        for _try in range(30):
            x, y = rnd.randrange(3, T - 4), rnd.randrange(3, T - 4)
            if all(abs(x - a) + abs(y - b) > 7 for a, b in spots):
                spots.append((x, y))
                break
    for x, y in spots:
        col = rnd.choice(colours)
        dark = shade(col, 0.35)
        put(t, x + 1, y + 2, shade(t.getpixel((x + 1, y + 2)), 0.3))      # a little shadow
        put(t, x, y + 2, shade(t.getpixel((x, y + 2)), 0.3))
        for dx, dy in ((0, -1), (-1, 0), (1, 0), (0, 1)):
            put(t, x + dx, y + dy, col)
        put(t, x + 1, y + 1, dark)
        put(t, x, y, (255, 214, 90))
    return t


def stand(base, thing, shadow=True, dy=0):
    """A small object stood on a ground tile, bottom-centred, with a soft shadow."""
    t = base.copy()
    bb = thing.getbbox()
    o = thing.crop(bb)
    x0, y0 = (T - o.width) // 2, T - o.height - 1 + dy
    if shadow:
        cx, cy, rx, ry = T / 2 + 1, T - 3 + dy, o.width / 2, 3
        for y in range(T):
            for x in range(T):
                if ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1:
                    t.putpixel((x, y), rc.mix(t.getpixel((x, y)), (30, 40, 60, 255), 0.3))
    t.alpha_composite(o, (x0, max(0, y0)))
    return t


# ---------------------------------------------------------------------------
# snow: plain snow's faint texture, and what lies on it
# ---------------------------------------------------------------------------
SNOW_SHADE, SNOW_LIGHT, SNOW_DOT, SPARKLE = (206, 223, 246), (244, 249, 255), (178, 204, 236), (255, 255, 255)
DRY_GRASS = [(148, 126, 87), (173, 147, 98), (211, 190, 136)]
TWIG = [(72, 60, 55), (103, 85, 74)]
BERRY = [(130, 30, 44), (200, 46, 52), (246, 120, 104)]


def snow_tiles(base):
    """Four looks of plain snow: as it is, with drifts (a little ridge, lit on
    top and shaded below), with sparkles, and with both."""
    def drift(t, x, y, n):
        for i in range(n):
            put(t, x + i, y, SNOW_SHADE)
        for i in range(1, n - 1):
            put(t, x + i, y - 1, SNOW_LIGHT)
    out = [base.copy() for _ in range(4)]
    drift(out[1], 5, 9, 7)
    drift(out[1], 18, 24, 6)
    for x, y in ((8, 5), (24, 14), (13, 26)):
        put(out[2], x, y, SPARKLE)
    drift(out[3], 13, 16, 8)
    put(out[3], 5, 26, SPARKLE)
    put(out[3], 26, 6, SPARKLE)
    return out


def tuft(t, x, y):
    """Dry grass poking up through the snow, rooted at (x, y)."""
    for dx in range(-2, 4):
        put(t, x + dx, y + 1, SNOW_SHADE)
    for bx, h, lean in ((-2, 3, -1), (0, 5, 0), (2, 4, 1), (1, 2, 0)):
        for k in range(h):
            col = DRY_GRASS[0] if k == 0 else DRY_GRASS[2] if k == h - 1 else DRY_GRASS[1]
            put(t, x + bx + (lean if k >= h // 2 else 0), y - k, col)


def twig(t, x, y):
    """A fallen twig with a fork, and its shadow."""
    stick = [(0, 0), (1, 0), (2, -1), (3, -1), (4, -2), (5, -2), (6, -3)]
    for dx, dy in stick:
        put(t, x + dx, y + dy + 1, SNOW_SHADE)
    for dx, dy in stick + [(3, -2), (3, -3)]:
        put(t, x + dx, y + dy, TWIG[1])
    put(t, x, y, TWIG[0])


def tracks(t, x, y):
    """A bird's footprints hopping across: three toes forward, one back."""
    for i in range(4):
        px, py = x + i * 5, y - i * 3 + (2 if i % 2 else 0)
        for dx, dy in ((-1, -1), (1, -1), (0, 0), (0, 1)):
            put(t, px + dx, py + dy, SNOW_DOT)


def snow_decor(base, variant):
    """Plain snow with something on it (the winter version of FLOWERS)."""
    t = base.copy()
    if variant == 0:
        tuft(t, 9, 12)
        tuft(t, 22, 25)
    elif variant == 1:
        tuft(t, 21, 11)
        twig(t, 6, 24)
    else:
        tracks(t, 7, 22)
    return t


def rosehips(base, seed, count=2):
    """The frosty meadow's winter colour: little sprigs of red rose hips."""
    rnd = random.Random(seed)
    t = base.copy()
    spots = []
    for _ in range(count):
        for _try in range(30):
            x, y = rnd.randrange(4, T - 5), rnd.randrange(5, T - 5)
            if all(abs(x - a) + abs(y - b) > 9 for a, b in spots):
                spots.append((x, y))
                break
    for x, y in spots:
        for k in range(1, 4):   # a stem, and its shadow
            put(t, x, y + k, TWIG[1])
        put(t, x + 1, y + 4, shade(t.getpixel((x + 1, y + 4)), 0.3))
        for bx, by in ((-1, -1), (1, 0)):   # two berries, lit at the top left
            put(t, x + bx, y + by, BERRY[2])
            put(t, x + bx + 1, y + by, BERRY[1])
            put(t, x + bx, y + by + 1, BERRY[1])
            put(t, x + bx + 1, y + by + 1, BERRY[0])
    return t


# ---------------------------------------------------------------------------
# drawn pieces
# ---------------------------------------------------------------------------
WOOD = [(106, 64, 48), (150, 96, 60), (196, 140, 86), (226, 178, 116), (246, 214, 158)]


def fence(base, mask, snowy=False):
    """A wooden rail fence along its neighbours, on grass: posts and two rails.
    In winter, snow lies along the rails and on top of each post."""
    t = base.copy()
    horiz = bool(mask & (E_ | W_)) or not mask & (N_ | S_)
    vert = bool(mask & (N_ | S_))
    # a rail's rows (across it), from the outline on top to the outline below
    rail = (OUTLINE, SNOW_LIGHT, SNOW_SHADE, WOOD[1], OUTLINE) if snowy else (OUTLINE, WOOD[3], WOOD[2], WOOD[1], OUTLINE)

    def rail_h(x0, x1, y):
        for x in range(x0, x1 + 1):
            for k, c in enumerate(rail):
                put(t, x, y + k, c)
            for k in (5, 6):   # its shadow on the grass
                put(t, x, y + k, shade(t.getpixel((x, y + k)), 0.28))

    def rail_v(y0, y1, x):
        for y in range(y0, y1 + 1):
            for k, c in enumerate(rail):
                put(t, x + k, y, c)
            put(t, x + 5, y, shade(t.getpixel((x + 5, y)), 0.28))

    if horiz:
        x0 = 0 if mask & W_ else 12
        x1 = T - 1 if mask & E_ else 19
        rail_h(x0, x1, 9)
        rail_h(x0, x1, 17)
    if vert:
        y0 = 0 if mask & N_ else 8
        y1 = T - 1 if mask & S_ else 26
        rail_v(y0, y1, 13)
    # the post: a little cylinder, lit on the left, with a cap
    for y in range(26, 30):
        for x in range(13, 22):
            put(t, x, y, shade(t.getpixel((x, y)), 0.3))
    for y in range(4, 27):
        for x in range(12, 20):
            if x in (12, 19) or y == 26:
                put(t, x, y, OUTLINE)
            else:
                put(t, x, y, WOOD[4] if x == 13 else WOOD[3] if x < 16 else WOOD[2] if x < 18 else WOOD[1])
    for x in range(12, 20):
        put(t, x, 3, OUTLINE)
    for x in range(13, 19):
        put(t, x, 4, WOOD[4])
    if snowy:   # a cap of snow on the post, lit on the left
        for x in range(13, 19):
            put(t, x, 1, OUTLINE)
        for x in range(12, 20):
            put(t, x, 2, OUTLINE if x in (12, 19) else SNOW_LIGHT)
            put(t, x, 3, OUTLINE if x in (12, 19) else SNOW_LIGHT if x < 16 else SNOW_SHADE)
        for x in range(13, 19):
            put(t, x, 4, SNOW_SHADE)
    return t


def bridge(water, horizontal, mask):
    """Wooden planks across the water. Bridges wider than a cell join up: the
    edges (and the shadow on the water) only go where the next cell isn't bridge."""
    t = water.copy()
    if horizontal:   # walked left-right: its edges are at the top and bottom
        near, far = not mask & N_, not mask & S_
    else:
        near, far = not mask & W_, not mask & E_
    lo = 3 if near else 0
    hi = T - 5 if far else T - 1
    for y in range(T):
        for x in range(T):
            along, across = (x, y) if horizontal else (y, x)
            if lo <= across <= hi:
                k = along % 6
                col = WOOD[3] if k in (1, 2) else WOOD[2] if k in (3, 4) else WOOD[1] if k == 5 else WOOD[4]
                if near and across == lo or far and across == hi:
                    col = OUTLINE[:3]
                elif near and across == lo + 1:
                    col = WOOD[4]
                elif far and across == hi - 1:
                    col = WOOD[0]
                t.putpixel((x, y), col + (255,))
            elif far and across in (hi + 1, hi + 2):
                t.putpixel((x, y), rc.mix(t.getpixel((x, y)), (20, 40, 90, 255), 0.45))
    return t


WALLPAPER, WALLPAPER_D, TRIM = (251, 236, 202), (236, 213, 164), (122, 78, 52)


def wall(window=False, snowy=False):
    """The back wall, face on: a dark cornice, striped wallpaper, a lit wooden
    wainscot. In winter the window shows a pale sky with snow falling, snow
    banked in the corners of the panes and along the sill."""
    t = Image.new('RGBA', (T, T))
    for y in range(T):
        for x in range(T):
            col = WALLPAPER_D if x % 8 in (2, 3) else WALLPAPER
            if y >= 16:
                col = shade(col, 0.04 + (y - 16) * 0.006)[:3]
            t.putpixel((x, y), col + (255,))
    for y in range(0, 4):
        for x in range(T):
            t.putpixel((x, y), shade(TRIM, 0.2))
    for x in range(T):
        t.putpixel((x, 4), TRIM + (255,))
        t.putpixel((x, 5), shade(WALLPAPER, 0.18))
        t.putpixel((x, 6), shade(WALLPAPER, 0.08))
    for y in range(T - 10, T):
        for x in range(T):
            t.putpixel((x, y), WOOD[1] + (255,))
    for x in range(T):
        t.putpixel((x, T - 10), WOOD[3] + (255,))
        t.putpixel((x, T - 9), WOOD[2] + (255,))
        t.putpixel((x, T - 1), WOOD[0] + (255,))
    for x in range(0, T, 16):
        for y in range(T - 7, T - 2):
            t.putpixel((x + 7, y), WOOD[0] + (255,))
    if window:
        frame, frame_d, glass = (251, 251, 246), (207, 202, 216), (143, 208, 242)
        for y in range(6, 23):
            for x in range(6, 26):
                t.putpixel((x, y), frame + (255,))
        for y in range(8, 21):
            for x in range(8, 24):
                t.putpixel((x, y), glass + (255,))
        for x in range(8, 24):
            t.putpixel((x, 8), (90, 160, 208, 255))
        for y in range(8, 21):
            t.putpixel((8, y), (90, 160, 208, 255))
        for (x, y) in ((11, 11), (12, 10), (13, 11), (18, 15), (19, 14)):
            t.putpixel((x, y), (230, 247, 255, 255))
        for y in range(8, 21):
            t.putpixel((16, y), frame + (255,))
        for x in range(8, 24):
            t.putpixel((x, 14), frame + (255,))
        for y in range(6, 23):
            t.putpixel((25, y), frame_d + (255,))
        for x in range(6, 26):
            t.putpixel((x, 22), frame_d + (255,))
        for y in range(22, 25):
            for x in range(4, 28):
                t.putpixel((x, y), (WOOD[3] if y == 22 else WOOD[2]) + (255,))
        if snowy:
            for y in range(9, 21):   # a paler, wintry sky behind the glass
                for x in range(9, 24):
                    if t.getpixel((x, y))[:3] == glass:
                        t.putpixel((x, y), (198, 222, 242, 255))
            for x, y in ((10, 10), (13, 16), (19, 9), (21, 12), (11, 19), (18, 18), (22, 17)):
                t.putpixel((x, y), (255, 255, 255, 255))   # flakes
            for x0, x1 in ((9, 15), (17, 23)):   # snow banked along the bottom of each pane
                for x in range(x0, x1 + 1):
                    t.putpixel((x, 13), SNOW_LIGHT + (255,))
                    t.putpixel((x, 20), SNOW_LIGHT + (255,))
                t.putpixel((x0, 12), SNOW_LIGHT + (255,))
                t.putpixel((x0, 19), SNOW_LIGHT + (255,))
            for x in range(4, 28):   # and on the sill
                t.putpixel((x, 22), SNOW_LIGHT + (255,))
        for x0 in (3, 24):   # curtains, lit on the left
            for y in range(6, 21):
                for x in range(x0, x0 + 5):
                    c = (238, 142, 160) if x < x0 + 3 else (200, 100, 120)
                    t.putpixel((x, y), c + (255,))
            t.putpixel((x0, 6), (255, 184, 196, 255))
    return t


def stairs(down):
    t = Image.new('RGBA', (T, T), (WOOD[0] if down else WOOD[2]) + (255,))
    for step in range(4):
        y = step * 8
        col = rc.mix((58, 42, 34, 255), WOOD[2] + (255,), step / 4) if down else rc.mix(WOOD[3] + (255,), WOOD[1] + (255,), step / 4)
        for x in range(2, T - 2):
            t.putpixel((x, y), shade(col, -0.2))
            for k in range(1, 6):
                t.putpixel((x, y + k), col)
            t.putpixel((x, y + 6), shade(col, 0.2))
            t.putpixel((x, y + 7), shade(col, 0.4))
    for y in range(T):
        for x in (0, 1, T - 2, T - 1):
            t.putpixel((x, y), (WOOD[0] if x in (0, T - 1) else WOOD[1]) + (255,))
    return t


def doormat(floor, mask):
    """A coir doormat; side by side, mats join into one long one."""
    t = floor.copy()
    x0 = 0 if mask & W_ else 4
    x1 = T - 1 if mask & E_ else T - 5
    for y in range(8, 26):
        for x in range(x0, x1 + 1):
            edge = y in (8, 25) or (x == x0 and not mask & W_) or (x == x1 and not mask & E_)
            t.putpixel((x, y), (122, 82, 52, 255) if edge else ((185, 133, 82, 255) if x % 3 else (162, 112, 63, 255)))
    for x in range(x0 + 1, x1 + 2):   # its shadow on the boards
        if x < T:
            t.putpixel((x, 26), rc.mix(t.getpixel((x, 26)), (40, 24, 20, 255), 0.35))
    return t


# ---------------------------------------------------------------------------
# water's second frame: the ripples drift
# ---------------------------------------------------------------------------
def shimmer(tile, water_base):
    """Move the water's light ripples two pixels to the right (where it is still
    water). A ripple is a pale pixel with water on both sides, so pale ground
    on the bank (snow) never drifts."""
    t = tile.copy()
    p = tile.load()
    q = t.load()
    bl = rc.lightness(water_base)
    is_water = lambda c: c[3] and abs(rc.hsv(c)[0] - rc.hsv(water_base)[0]) < 25 and rc.hsv(c)[1] > 0.25
    pale = lambda c: c[3] and rc.lightness(c) > bl + 18 and rc.hsv(c)[1] < 0.35
    def in_water(x, y):
        return (any(is_water(p[x - d, y]) for d in (1, 2, 3) if x - d >= 0) and
                any(is_water(p[x + d, y]) for d in (1, 2, 3) if x + d < T))
    lights = {(x, y) for y in range(T) for x in range(T) if pale(p[x, y]) and in_water(x, y)}
    for x, y in lights:
        q[x, y] = water_base
    for x, y in lights:
        nx = x + 2
        if nx < T and (is_water(p[nx, y]) or (nx, y) in lights):
            q[nx, y] = p[x, y]
    return t


# ---------------------------------------------------------------------------
# all ground tiles for a theme, in atlas order
# ---------------------------------------------------------------------------
def snowy_rock(rock):
    """The rock sits in a hollow of snow instead of on a dark patch of earth:
    the warm greys and the brown rim round its base (its cool greys are rock)."""
    def earth(c, x, y):
        h, s, v = rc.hsv(c)
        return y >= rock.height // 2 and (h >= 275 or h <= 45) and s < 0.4 and v < 0.7
    return rc.to_snow(rock, earth)


def tile_groups(theme='summer'):
    th = THEMES[theme]
    snowy = th.get('snow', False)
    grass = plain(th['path'], 'U')
    grass4 = snow_tiles(grass) if snowy else flips(grass)
    meadow = blob_tiles(th['meadow'], margin=0, region='L')
    water = blob_tiles(th['water'], margin=4, region='L')
    wl = plain(th['water'], 'L')
    counts = {}
    for c in wl.getdata():
        counts[c] = counts.get(c, 0) + 1
    water_base = rc.most_common(counts)
    floor_tiles = [obj(f'{th["floor"]}_{i}') for i in (2, 5, 7)]
    planter = obj(th['flowerbed'])
    if snowy:
        flowers = [snow_decor(grass, i) for i in range(3)]
        wildflowers = [rosehips(t, 40 + i) for i, t in enumerate(meadow)]
        rock = stand(grass, snowy_rock(obj(th['rock'])), shadow=False)
    else:
        flowers = [flower_tile(grass4[i], 10 + i, th['flowers']) for i in range(3)]
        wildflowers = [flower_tile(t, 40 + i, th['meadow_flowers'], 2) for i, t in enumerate(meadow)]
        rock = stand(grass, obj(th['rock']))
    return [
        ('GRASS', grass4),
        ('FLOWERS', flowers),
        ('LONG_GRASS', meadow),
        ('WILDFLOWERS', wildflowers),
        ('PATH', blob_tiles(th['path'], margin=4, region='L')),
        ('WATER', water),
        ('WATER2', [shimmer(t, water_base) for t in water]),
        ('BRIDGE_H', [bridge(wl, True, m) for m in range(16)]),
        ('BRIDGE_V', [bridge(wl, False, m) for m in range(16)]),
        ('FENCE', [fence(grass, m, snowy) for m in range(16)]),
        ('HEDGE', blob_tiles(th['hedge'], margin=2, region='U')),
        ('ROCK', [rock]),
        ('FLOWERBED', [stand(g, planter, shadow=True) for g in grass4[:3]]),
        ('FLOOR', floor_tiles),
        ('WALL', [wall()]),
        ('WALL_WINDOW', [wall(True, snowy)]),
        ('STAIRS_DOWN', [stairs(True)]),
        ('STAIRS_UP', [stairs(False)]),
        ('DOORMAT', [doormat(floor_tiles[0], m) for m in range(16)]),
    ]


# What each ground character means (make_art.py writes it to assets/ground.txt):
# (char, group, fixed|random|auto, flags), as ground.txt describes them.
GROUND = [
    (',', 'GRASS', 'random', ''),
    ('T', 'GRASS', 'random', 'solid'),
    (';', 'FLOWERS', 'random', ''),
    ('l', 'LONG_GRASS', 'auto8', 'joins lw'),
    ('w', 'WILDFLOWERS', 'auto8', 'joins lw'),
    ('=', 'PATH', 'auto8', 'road joins =HI'),
    ('~', 'WATER', 'auto8', 'solid joins ~HI anim WATER2'),
    ('H', 'BRIDGE_H', 'auto', 'road joins H'),
    ('I', 'BRIDGE_V', 'auto', 'road joins I'),
    ('f', 'FENCE', 'auto', 'solid'),
    ('h', 'HEDGE', 'auto8', 'solid'),
    ('o', 'ROCK', 'fixed', 'solid'),
    ('*', 'FLOWERBED', 'random', 'solid'),
    ('#', 'WALL', 'fixed', 'solid wall'),
    ('W', 'WALL_WINDOW', 'fixed', 'solid wall window'),
    ('.', 'FLOOR', 'random', 'road'),
    ('v', 'STAIRS_DOWN', 'fixed', ''),
    ('^', 'STAIRS_UP', 'fixed', ''),
    ('e', 'DOORMAT', 'auto', 'joins e'),
]
