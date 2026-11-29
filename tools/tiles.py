"""Ground tiles, 16x16 at art scale (make_art.py doubles everything, so a
tile is 32x32 in the game): every kind of ground a map can use, all in the
palette (palette.py).

Most of the ground comes from PixelLab top-down tilesets (art-src/pixellab/
tilesets/), which are corner (Wang) sets: 16 tiles joining two terrains by
which of a tile's four corners are which. The game instead picks one of 47
tiles per cell by which of its eight NEIGHBOURS are the same kind (a blob
autotile), so blob_tiles() turns a corner set into a blob set: each 16 px
tile is four 8 px quarters, each cut from the corner tile whose boundary runs
the right way, offset so the bank sits a pixel or two inside the cell. Plain
ground (grass, snow) then needs no variants, the bank never spills into the
next cell, and inner corners (a pond's bend) get a proper curve of bank.

Hedges are a tileset too (the hedge is the upper terrain, raised above the
grass). The rest (fences, bridges, walls, the floor, stairs, the doormat, the
water's surface, flowers and what lies on the snow) is drawn here, and rocks
and flowerbeds are PixelLab objects stood on the ground.

A theme (summer, winter) picks which tilesets and objects the ground uses;
GROUND says what each map character means (make_art.py writes it to
assets/ground.txt for the game).
"""
import functools
import json
import os
import random
from PIL import Image

import palette as pal
import recolour as rc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TILESETS = os.path.join(ROOT, 'art-src', 'pixellab', 'tilesets')
OBJECTS = os.path.join(ROOT, 'art-src', 'pixellab', 'objects')
T, H = 16, 8
N_, E_, S_, W_ = 1, 2, 4, 8
C = pal.c
OUTLINE = pal.INK
CLEAR = (0, 0, 0, 0)

THEMES = {
    'summer': {
        'path': 'grass_path', 'water': 'grass_water', 'meadow': 'grass_meadow',
        'hedge': 'grass_hedge', 'rock': 'rock', 'flowerbed': 'planter',
        'flowers': ['cream', 'gold', 'pink', 'blue', 'orange'],
        'meadow_flowers': ['cream', 'pink', 'gold', 'blue'],
    },
    # The snowy village. Plain snow gets a few drifts, and the decorations are
    # dry grass, twigs and bird tracks on the snow and rose hips in the frosty
    # meadow instead of flowers; fences wear snow on their posts and rails;
    # and snow falls outdoors ('weather' goes to ground.txt for the game).
    'winter': {
        'path': 'snow_path', 'water': 'snow_water', 'meadow': 'snow_meadow',
        'hedge': 'snow_hedge', 'rock': 'rock_snow', 'flowerbed': 'planter_snow',
        'snow': True, 'weather': 'snow',
    },
}


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
# Per tileset, palette colours swapped for others (PixelLab drew the path's
# bank shadow in blue, which reads as water).
SWAP = {
    'snow_path': {'indigo': 'rose', 'blue': 'rose', 'navy': 'plum', 'deep_teal': 'plum'},
    # the summer path was cream blotched with sand: plain sand, pebbles added below
    'grass_path': {'cream': 'sand'},
}
# Per tileset, a few pebbles sprinkled on plain ground: (pebble colour,
# ground colour, share of the ground's pixels that get one)
SPRINKLE = {
    'grass_path': ('cream', 'sand', 0.012),
}
# Per tileset, ground textures calmed down: small specks of one colour lying
# in another are mostly removed, keeping this share of them, so plain ground
# doesn't look busy or show its repeat. [(speck colour, ground colour,
# share kept, biggest patch counted as a speck)]
CALM = {
    'snow_path': [('mint', 'cream', 0.3, 6)],
}

# The summer lawn is drawn here, the way the anniversary game drew its grass:
# plain green with a light speck here and there, and little "v" tufts (two
# dark blades either side of a lit one). PixelLab's grass was flat green with
# a few lime dots in a regular pattern. The lawn replaces PixelLab's grass in
# every summer tileset too (LAWN_SETS: which terrain of each is the grass),
# so the grass along paths, water, hedges and the field matches the open lawn.
# Tufts only go on the open lawn's own tiles: a tuft cut in half where a
# bank tile is put together would show.
LAWN = {'base': 'green', 'speck': 'lime', 'density': 0.04, 'tuft': ('deep_teal', 'lime')}
LAWN_SETS = {'grass_path': 'U', 'grass_water': 'U', 'grass_hedge': 'L', 'grass_meadow': 'U'}


def lawn(seed, tufts=0):
    """A 16 px tile of lawn: specks, and `tufts` tufts kept apart and off the
    tile's edges."""
    rnd = random.Random(seed)
    t = Image.new('RGBA', (T, T), C(LAWN['base']))
    p = t.load()
    for y in range(T):
        for x in range(T):
            if rnd.random() < LAWN['density']:
                p[x, y] = C(LAWN['speck'])
    dark, lit = (C(n) for n in LAWN['tuft'])
    spots = []
    for _ in range(tufts):
        for _try in range(60):
            x, y = rnd.randrange(1, T - 4), rnd.randrange(2, T - 2)
            if all(abs(x - a) > 4 or abs(y - b) > 3 for a, b in spots):
                spots.append((x, y))
                # clear round it so a speck doesn't touch it, then the tuft
                for yy in range(y - 2, y + 2):
                    for xx in range(x - 1, x + 4):
                        p[xx, yy] = C(LAWN['base'])
                p[x, y - 1] = dark
                p[x + 1, y - 1] = lit
                p[x + 2, y - 1] = dark
                p[x + 1, y] = dark
                break
    return t


def lawn_mask(tile, corners, region):
    """The grass pixels of a corner tile: green (or a lone lime speck in the
    green) reached from the tile's grass corners without crossing anything
    else, so a hedge's own green or the field's lime is never taken."""
    p = tile.load()
    green, lime = C('green')[:3], C('lime')[:3]

    def grassy(x, y):
        c = p[x, y]
        if not c[3]:
            return False
        if c[:3] == green:
            return True
        return c[:3] == lime and sum(1 for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                                     if 0 <= x + dx < T and 0 <= y + dy < T and p[x + dx, y + dy][:3] == green) >= 3
    seeds = [xy for xy, k in zip(((0, 0), (T - 1, 0), (0, T - 1), (T - 1, T - 1)), corners) if k == region]
    seen = {s for s in seeds if grassy(*s)}
    todo = list(seen)
    while todo:
        x, y = todo.pop()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            q = (x + dx, y + dy)
            if 0 <= q[0] < T and 0 <= q[1] < T and q not in seen and grassy(*q):
                seen.add(q)
                todo.append(q)
    return seen


def regrass(tile, corners, region, seed):
    """A corner tile with its grass redrawn as lawn (specks only). A speck
    only goes where all eight neighbours are grass too, so none sits on a
    bank's edge or in a gap of a hedge."""
    mask = lawn_mask(tile, corners, region)
    tex = lawn(seed).load()
    out = tile.copy()
    p = out.load()
    for x, y in mask:
        inner = all((x + dx, y + dy) in mask or not (0 <= x + dx < T and 0 <= y + dy < T)
                    for dx in (-1, 0, 1) for dy in (-1, 0, 1))
        p[x, y] = tex[x, y] if inner else C(LAWN['base'])
    return out


def swap(sheet, table):
    lut = {C(a)[:3]: C(b) for a, b in table.items()}
    out = sheet.copy()
    p = out.load()
    for y in range(out.height):
        for x in range(out.width):
            if p[x, y][3] and p[x, y][:3] in lut:
                p[x, y] = lut[p[x, y][:3]]
    return out


def sprinkle(sheet, pebble, ground, share):
    """Single pebbles on plain ground: a ground pixel whose eight neighbours are
    all ground gets one when a hash of its place falls in `share`."""
    out = sheet.copy()
    p = sheet.load()
    q = out.load()
    g = C(ground)[:3]
    for y in range(1, sheet.height - 1):
        for x in range(1, sheet.width - 1):
            if all(p[x + dx, y + dy][3] and p[x + dx, y + dy][:3] == g for dx in (-1, 0, 1) for dy in (-1, 0, 1))                     and (x * 7919 + y * 104729 + x * y * 31) % 1000 < share * 1000:
                q[x, y] = C(pebble)
    return out


def calm(sheet, speck, ground, keep, biggest=6):
    """Remove most small specks: each patch of `speck` pixels (a colour, or a
    tuple of colours taken together; joined side to side) of up to `biggest`
    pixels, lying wholly in `ground`, stays only if a hash of its place falls
    in the `keep` share. Bigger patches (a bank's edge) are never touched."""
    out = sheet.copy()
    p = out.load()
    W, Hh = out.size
    specks = {C(n)[:3] for n in ((speck,) if isinstance(speck, str) else speck)}
    g = C(ground)[:3]
    seen = set()
    for y0 in range(Hh):
        for x0 in range(W):
            if (x0, y0) in seen or not p[x0, y0][3] or p[x0, y0][:3] not in specks:
                continue
            patch, todo, ok = [], [(x0, y0)], True
            seen.add((x0, y0))
            while todo:
                x, y = todo.pop()
                patch.append((x, y))
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    xx, yy = x + dx, y + dy
                    if not (0 <= xx < W and 0 <= yy < Hh):
                        continue
                    c = p[xx, yy]
                    if c[3] and c[:3] in specks:
                        if (xx, yy) not in seen:
                            seen.add((xx, yy))
                            todo.append((xx, yy))
                    elif not c[3] or c[:3] != g:
                        ok = False
            if ok and len(patch) <= biggest and (x0 * 7919 + y0 * 104729) % 100 >= keep * 100:
                for x, y in patch:
                    p[x, y] = C(ground)
    return out


@functools.lru_cache(maxsize=None)
def wang(name):
    """corner tuple (NW, NE, SW, SE), each 'L' lower or 'U' upper -> tile image."""
    sheet = pal.snap(Image.open(os.path.join(TILESETS, name + '.png')))
    if name in SWAP:
        sheet = swap(sheet, SWAP[name])
    for rule in CALM.get(name, []):
        sheet = calm(sheet, *rule)
    if name in SPRINKLE:
        sheet = sprinkle(sheet, *SPRINKLE[name])
    with open(os.path.join(TILESETS, name + '.json')) as f:
        meta = json.load(f)
    tiles = {}
    for t in meta['tiles']:
        c, b = t['corners'], t['box']
        key = tuple('L' if c[k] == 'lower' else 'U' for k in ('NW', 'NE', 'SW', 'SE'))
        tiles[key] = sheet.crop((b['x'], b['y'], b['x'] + b['width'], b['y'] + b['height']))
    if name in LAWN_SETS:
        for i, key in enumerate(sorted(tiles)):
            tiles[key] = regrass(tiles[key], key, LAWN_SETS[name], 300 + i)
    return tiles


@functools.lru_cache(maxsize=None)
def obj(name):
    return pal.snap(Image.open(os.path.join(OBJECTS, name + '.png')))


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


def blob_tiles(name, margin=2, region='L'):
    """47 blob autotiles for the `region` terrain ('L' lower, 'U' upper) of a
    corner tileset, one per mask in BLOB_MASKS (N, E, S, W, NE, SE, SW, NW
    bits of same-kind neighbours). Each tile is four quarters, and each
    quarter depends on its two sides and the diagonal between them: an outer
    corner, an edge either way, an inner corner (both sides join but the
    diagonal doesn't: cut round the middle of a three-corner tile), or plain
    ground. Edges are offset so the bank sits `margin` px inside the cell."""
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


def shadow_at(img, x, y):
    """Darken one pixel a palette step: a shadow on the ground."""
    if 0 <= x < img.width and 0 <= y < img.height:
        img.putpixel((x, y), pal.darker(img.getpixel((x, y))))


def flower_tile(base, seed, colours, count=2):
    """Grass with a few little flowers: four petals round a gold middle."""
    rnd = random.Random(seed)
    t = base.copy()
    spots = []
    for _ in range(count):
        for _try in range(30):
            x, y = rnd.randrange(2, T - 2), rnd.randrange(2, T - 3)
            if all(abs(x - a) + abs(y - b) > 5 for a, b in spots):
                spots.append((x, y))
                break
    for x, y in spots:
        col = C(rnd.choice(colours))
        shadow_at(t, x + 1, y + 2)
        for dx, dy in ((0, -1), (-1, 0), (1, 0), (0, 1)):
            put(t, x + dx, y + dy, col)
        put(t, x, y, C('gold') if col != C('gold') else C('orange'))
    return t


def stand(base, thing, shadow=True, dy=0):
    """A small object stood on a ground tile, bottom-centred, with a shadow."""
    t = base.copy()
    bb = thing.getbbox()
    o = thing.crop(bb)
    x0, y0 = (T - o.width) // 2, T - o.height + dy
    if shadow:
        cx, cy, rx, ry = T / 2 + 0.5, T - 1.5 + dy, o.width / 2, 1.6
        for y in range(T):
            for x in range(T):
                if ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1:
                    shadow_at(t, x, y)
    t.alpha_composite(o, (x0, max(0, y0)))
    return t


# ---------------------------------------------------------------------------
# snow: plain snow's drifts, and what lies on it
# ---------------------------------------------------------------------------
SNOW, SNOW_SHADE = C('cream'), C('mint')
DRY_GRASS = [C('rose'), C('sand')]
TWIG = [C('plum'), C('rose')]


def snow_tiles(base):
    """Four looks of plain snow: as it is, mirrored, and with a little drift
    (a ridge lit on top, shaded below)."""
    def drift(t, x, y, n):
        for i in range(n):
            put(t, x + i, y, SNOW_SHADE)
        for i in range(1, n - 1):
            put(t, x + i, y - 1, SNOW)
    out = flips(base)
    out[1] = out[1].copy()
    drift(out[1], 3, 5, 4)
    out[3] = out[3].copy()
    drift(out[3], 8, 11, 5)
    return out


def tuft(t, x, y):
    """Dry grass poking up through the snow, rooted at (x, y)."""
    for dx in (-1, 0, 1, 2):
        put(t, x + dx, y + 1, SNOW_SHADE)
    for bx, h in ((-1, 2), (0, 3), (1, 2)):
        for k in range(h):
            put(t, x + bx, y - k, DRY_GRASS[1] if k == h - 1 else DRY_GRASS[0])


def twig(t, x, y):
    """A fallen twig with a fork, and its shadow."""
    stick = [(0, 0), (1, 0), (2, -1), (3, -1), (4, -2)]
    for dx, dy in stick:
        put(t, x + dx, y + dy + 1, SNOW_SHADE)
    for dx, dy in stick + [(2, -2)]:
        put(t, x + dx, y + dy, TWIG[0])


def tracks(t, x, y):
    """A bird's footprints hopping across."""
    for i in range(3):
        px, py = x + i * 4, y - i * 2 + (1 if i % 2 else 0)
        put(t, px - 1, py - 1, SNOW_SHADE)
        put(t, px + 1, py - 1, SNOW_SHADE)
        put(t, px, py, SNOW_SHADE)


def snow_decor(base, variant):
    """Plain snow with something on it (the winter version of FLOWERS)."""
    t = base.copy()
    if variant == 0:
        tuft(t, 4, 6)
        tuft(t, 11, 12)
    elif variant == 1:
        tuft(t, 10, 5)
        twig(t, 3, 12)
    else:
        tracks(t, 3, 11)
    return t


def frosty_meadow(base, seed):
    """The frosty meadow: plain snow with a tuft or two of dry grass poking
    through. (PixelLab's frosty meadow was a dense carpet of stems, too busy
    for the picnic field.) It's the same snow as plain snow, so it needs no
    edges, and in winter the game picks its tiles at random (ground())
    instead of by their neighbours, so the tufts don't line up in a grid."""
    rnd = random.Random(seed)
    t = base.copy()
    spots = []
    for _ in range(rnd.choice((0, 1, 1, 2))):
        for _try in range(30):
            x, y = rnd.randrange(2, T - 3), rnd.randrange(4, T - 2)
            if all(abs(x - a) + abs(y - b) > 6 for a, b in spots):
                spots.append((x, y))
                break
    for x, y in spots:
        tuft(t, x, y)
    return t


def rosehips(base, seed, count=2):
    """The frosty meadow's winter colour: little sprigs of red rose hips."""
    rnd = random.Random(seed)
    t = base.copy()
    spots = []
    for _ in range(count):
        for _try in range(30):
            x, y = rnd.randrange(2, T - 3), rnd.randrange(2, T - 4)
            if all(abs(x - a) + abs(y - b) > 6 for a, b in spots):
                spots.append((x, y))
                break
    for x, y in spots:
        put(t, x, y + 1, TWIG[0])
        put(t, x, y + 2, TWIG[0])
        put(t, x - 1, y, C('pink'))
        put(t, x + 1, y, C('red'))
    return t


# ---------------------------------------------------------------------------
# drawn pieces
# ---------------------------------------------------------------------------
WOOD = [C('ink'), C('plum'), C('rose'), C('sand'), C('cream')]   # dark to light


def fence(base, mask, snowy=False):
    """A wooden rail fence along its neighbours: posts and two rails, with
    their shadow. In winter, snow lies along the rails and on each post."""
    t = base.copy()
    horiz = bool(mask & (E_ | W_)) or not mask & (N_ | S_)
    vert = bool(mask & (N_ | S_))
    # a rail's rows, from the outline on top to the outline below
    rail = (OUTLINE, SNOW, WOOD[2], OUTLINE) if snowy else (OUTLINE, WOOD[3], WOOD[2], OUTLINE)

    def rail_h(x0, x1, y):
        for x in range(x0, x1 + 1):
            for k, c in enumerate(rail):
                put(t, x, y + k, c)
            shadow_at(t, x, y + 4)

    def rail_v(y0, y1, x):
        for y in range(y0, y1 + 1):
            for k, c in enumerate(rail):
                put(t, x + k, y, c)
            shadow_at(t, x + 4, y)

    if horiz:
        rail_h(0 if mask & W_ else 6, T - 1 if mask & E_ else 9, 4)
        rail_h(0 if mask & W_ else 6, T - 1 if mask & E_ else 9, 8)
    if vert:
        rail_v(0 if mask & N_ else 4, T - 1 if mask & S_ else 13, 6)
    # the post, lit on the left, with its shadow
    for x in range(7, 11):
        shadow_at(t, x, 14)
    for y in range(2, 14):
        for x in range(6, 10):
            put(t, x, y, OUTLINE if x in (6, 9) or y == 13 else WOOD[3] if x == 7 else WOOD[2])
    for x in range(6, 10):
        put(t, x, 1, OUTLINE)
    put(t, 7, 2, WOOD[4])
    put(t, 8, 2, WOOD[3])
    if snowy:
        for x in range(6, 10):
            put(t, x, 0, OUTLINE)
            put(t, x, 1, OUTLINE if x in (6, 9) else SNOW)
        put(t, 7, 2, SNOW)
        put(t, 8, 2, SNOW_SHADE)
    return t


def bridge(water, horizontal, mask):
    """Wooden planks across the water. Bridges wider than a cell join up: the
    edges (and the shadow on the water) only go where the next cell isn't bridge."""
    t = water.copy()
    if horizontal:   # walked left-right: its edges are at the top and bottom
        near, far = not mask & N_, not mask & S_
    else:
        near, far = not mask & W_, not mask & E_
    lo = 1 if near else 0
    hi = T - 3 if far else T - 1
    for y in range(T):
        for x in range(T):
            along, across = (x, y) if horizontal else (y, x)
            if lo <= across <= hi:
                k = along % 4
                col = WOOD[1] if k == 3 else WOOD[2] if k == 2 else WOOD[3]
                if near and across == lo or far and across == hi:
                    col = OUTLINE
                elif near and across == lo + 1:
                    col = WOOD[4] if k != 3 else WOOD[2]
                t.putpixel((x, y), col)
            elif far and across == hi + 1:
                t.putpixel((x, y), pal.darker(t.getpixel((x, y))))
    return t


def floor_tile(seed):
    """Wooden floorboards: rows of boards 4 px wide with a dark gap between
    rows, one joint per row (staggered) and a short lit streak of grain.
    Seeds put the joints and grain in different places; every variant tiles
    with every other."""
    rnd = random.Random(seed)
    t = Image.new('RGBA', (T, T), WOOD[2])
    joints = [(row + seed) % 2 == 0 for row in range(T // 4)]   # boards run across two tiles
    for row in range(T // 4):
        y0 = row * 4
        for x in range(T):
            put(t, x, y0 + 3, WOOD[1])
        if joints[row]:
            joint = (row * 5 + seed * 7 + rnd.randrange(4)) % T
            for y in range(y0, y0 + 3):
                put(t, joint, y, WOOD[1])
        if rnd.random() < 0.3:   # now and then a lit streak of grain
            gx = rnd.randrange(T)
            put(t, gx, y0 + 1, WOOD[3])
            put(t, (gx + 1) % T, y0 + 1, WOOD[3])
    return t


WALLPAPER, WALLPAPER_D = C('cream'), C('sand')


def wall(window=False, snowy=False):
    """The back wall, face on: a dark cornice, striped wallpaper and a wooden
    wainscot. The window has curtains; in winter it shows a pale sky with
    snow falling, and snow banked along the bottom of the panes and the sill."""
    t = Image.new('RGBA', (T, T))
    for y in range(T):
        for x in range(T):
            col = WALLPAPER_D if x % 4 == 1 else WALLPAPER
            if y <= 1:
                col = WOOD[1]
            elif y == 2:
                col = WOOD[2]
            elif y >= 11:
                col = WOOD[3] if y == 11 else WOOD[0] if y == 15 else WOOD[2]
                if y in (13, 14) and x % 8 == 3:
                    col = WOOD[1]
            t.putpixel((x, y), col)
    if window:
        glass, glass_d = (C('mint'), C('teal')) if not snowy else (C('cream'), C('mint'))
        for y in range(3, 11):
            for x in range(3, 13):
                frame = x in (3, 12) or y in (3, 10) or x == 7 or y == 6
                col = WOOD[3] if frame else glass_d if (x + y) % 5 == 0 and not snowy else glass
                t.putpixel((x, y), col)
        for x in range(2, 14):   # the sill
            t.putpixel((x, 10), WOOD[3])
            t.putpixel((x, 11), WOOD[1])
        if snowy:
            for x, y in ((5, 4), (10, 5), (4, 8), (9, 8)):
                t.putpixel((x, y), C('mint'))       # flakes against the pale sky
            for x in range(2, 14):
                t.putpixel((x, 10), SNOW)
        for x0 in (1, 12):   # curtains
            for y in range(3, 10):
                for x in range(x0, x0 + 3):
                    t.putpixel((x, y), C('pink') if x == x0 else C('red'))
    return t


def stairs(down):
    t = Image.new('RGBA', (T, T), WOOD[1] if down else WOOD[2])
    for step in range(4):
        y = step * 4
        lit = WOOD[[1, 2, 2, 3][step]] if down else WOOD[[3, 3, 2, 2][step]]
        for x in range(1, T - 1):
            t.putpixel((x, y), WOOD[4] if not down and step == 0 else lit)
            t.putpixel((x, y + 1), lit)
            t.putpixel((x, y + 2), WOOD[1] if lit != WOOD[1] else WOOD[0])
            t.putpixel((x, y + 3), WOOD[0])
    for y in range(T):
        for x in (0, T - 1):
            t.putpixel((x, y), WOOD[0])
    return t


def doormat(floor, mask):
    """A coir doormat; side by side, mats join into one long one."""
    t = floor.copy()
    x0 = 0 if mask & W_ else 2
    x1 = T - 1 if mask & E_ else T - 3
    for y in range(4, 13):
        for x in range(x0, x1 + 1):
            edge = y in (4, 12) or (x == x0 and not mask & W_) or (x == x1 and not mask & E_)
            t.putpixel((x, y), C('plum') if edge else (C('sand') if x % 2 else C('rose')))
    for x in range(x0 + 1, min(T, x1 + 2)):   # its shadow on the boards
        t.putpixel((x, 13), WOOD[1])
    return t


# ---------------------------------------------------------------------------
# water: one seamless surface under the PixelLab banks, in two frames
# ---------------------------------------------------------------------------
# PixelLab's water differs from tile to tile, so cut into blob quarters it
# shows seams. So only the banks come from PixelLab: every pixel of water is
# replaced by one seamless surface drawn here, the same in every tile, and
# the water along every bank gets the same shadow. The second frame moves the
# little wave crests a pixel, so the water ripples in place.
WATER_LOOK = {
    'grass_water': {'deep': 'indigo', 'base': 'blue', 'crest': 'mint', 'glint': 'cream', 'rim': 'navy'},
    'snow_water': {'deep': 'navy', 'base': 'deep_teal', 'crest': 'teal', 'glint': 'mint', 'rim': 'ink'},
}
# Little waves (x, y, width): a darker trough with a lit crest above it,
# scattered unevenly so the repeat doesn't show as a grid; and glints (x, y).
# They wrap round the tile's edges, so it stays seamless.
WAVES = [(1, 3, 4), (9, 1, 3), (5, 7, 3), (12, 8, 4), (2, 12, 4), (10, 14, 3)]
GLINTS = [(13, 4), (6, 11)]


def water_surface(look, frame):
    """Open water that tiles with itself. On the second frame each crest has
    slid a pixel along its trough (alternate waves each way) and the glints
    have moved, so the water ripples in place."""
    L = {k: C(v) for k, v in look.items()}
    t = Image.new('RGBA', (T, T), L['base'])
    p = t.load()
    for i, (x, y, w) in enumerate(WAVES):
        for k in range(w):
            p[(x + k) % T, y] = L['deep']
        shift = (1 if i % 2 == 0 else -1) if frame else 0
        for k in range(1, w - 1):
            p[(x + k + shift) % T, (y - 1) % T] = L['crest']
    for i, (x, y) in enumerate(GLINTS):
        if (i + frame) % 2 == 0:   # glints come and go
            p[x, y] = L['glint']
    return t


def water_mask(tile, name):
    """Which pixels of a tile cut from a water tileset are water: closer to the
    plain water tile's colours than to the bank's ground, and bluish (so the
    brown bank and the snow never count)."""
    wpal = {c[:3] for c in plain(name, 'L').getdata()}
    gpal = {c[:3] for c in plain(name, 'U').getdata()}
    near = lambda c, pal_: min(sum((a - b) ** 2 for a, b in zip(c, q)) for q in pal_) ** 0.5
    p = tile.load()
    out = set()
    for y in range(T):
        for x in range(T):
            c = p[x, y]
            if not c[3]:
                continue
            h, s, v = rc.hsv(c)
            dw = near(c[:3], wpal)
            if (dw < 75 and dw < near(c[:3], gpal) and 175 <= h <= 255) or \
               (190 <= h <= 255 and s > 0.35 and v < 0.75):   # the dark water PixelLab draws under a bank
                out.add((x, y))
    return out


def water_tiles(name, margin=2):
    """The 47 blob tiles of water, as (first frame, second frame): PixelLab's
    banks around the surface drawn here, with a one-pixel shadow along them."""
    look = WATER_LOOK[name]
    surface = [water_surface(look, f).load() for f in (0, 1)]
    frames = ([], [])
    for m, tile in zip(BLOB_MASKS, blob_tiles(name, margin, 'L')):
        wet = water_mask(tile, name)

        def dry(x, y):
            if 0 <= x < T and 0 <= y < T:
                return (x, y) not in wet
            if y < 0:
                return not m & N_
            if y >= T:
                return not m & S_
            return not m & (W_ if x < 0 else E_)
        rim = {(x, y) for x, y in wet if any(dry(x + dx, y + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))}
        for f in (0, 1):
            t = tile.copy()
            q = t.load()
            for x, y in wet:
                q[x, y] = C(look['rim']) if (x, y) in rim else surface[f][x, y]
            frames[f].append(t)
    return frames


# ---------------------------------------------------------------------------
# all ground tiles for a theme, in atlas order
# ---------------------------------------------------------------------------
def snowy_rock(rock):
    """The rock sits in a hollow of snow instead of on a dark patch of earth."""
    def earth(c, x, y):
        h, s, v = rc.hsv(c)
        return y >= rock.height // 2 and (h >= 275 or h <= 45) and s < 0.5 and v < 0.7
    return pal.snap(rc.to_snow(rock, earth))


def tile_groups(theme='summer'):
    th = THEMES[theme]
    snowy = th.get('snow', False)
    grass = plain(th['path'], 'U')
    if snowy:
        grass4 = snow_tiles(grass)
        tufts = grass4                 # no tufts in the snow: the patches are plain snow
    else:
        # the lawn (two or three tufts a tile, as the anniversary game had),
        # and the tufty patches a little thicker
        grass4 = [lawn(70 + i, 2 + i % 2) for i in range(8)]
        tufts = [lawn(80 + i, 3 + i % 2) for i in range(8)]
    meadow = [frosty_meadow(grass, 60 + i) for i in range(6)] if snowy else         blob_tiles(th['meadow'], margin=0, region='L')
    water, water2 = water_tiles(th['water'], margin=2)
    wl = water_surface(WATER_LOOK[th['water']], 0)   # under the bridges
    floor_tiles = [floor_tile(i) for i in range(3)]
    planter = obj(th['flowerbed'])
    if snowy:
        flowers = [snow_decor(grass, i) for i in range(3)]
        wildflowers = [rosehips(t, 40 + i, 1) for i, t in enumerate(meadow)]
        rock = stand(grass, snowy_rock(obj(th['rock'])), shadow=False)
    else:
        flowers = [flower_tile(lawn(90 + i, 1), 10 + i, th['flowers']) for i in range(3)]
        wildflowers = [flower_tile(t, 40 + i, th['meadow_flowers'], 1) for i, t in enumerate(meadow)]
        rock = stand(grass, obj(th['rock']))
    return [
        ('GRASS', grass4),
        ('TUFTS', tufts),
        ('FLOWERS', flowers),
        ('LONG_GRASS', meadow),
        ('WILDFLOWERS', wildflowers),
        ('PATH', blob_tiles(th['path'], margin=2, region='L')),
        ('WATER', water),
        ('WATER2', water2),
        ('BRIDGE_H', [bridge(wl, True, m) for m in range(16)]),
        ('BRIDGE_V', [bridge(wl, False, m) for m in range(16)]),
        ('FENCE', [fence(grass, m, snowy) for m in range(16)]),
        ('HEDGE', blob_tiles(th['hedge'], margin=1, region='U')),
        ('ROCK', [rock]),
        ('FLOWERBED', [stand(g, planter, shadow=True) for g in (grass4[:3] if snowy else [grass] * 3)]),
        ('FLOOR', floor_tiles),
        ('WALL', [wall()]),
        ('WALL_WINDOW', [wall(True, snowy)]),
        ('STAIRS_DOWN', [stairs(True)]),
        ('STAIRS_UP', [stairs(False)]),
        ('DOORMAT', [doormat(floor_tiles[0], m) for m in range(16)]),
    ]


def ground(theme):
    """GROUND for a theme: in the snow the meadow has no edges, so its tiles
    are picked at random (see frosty_meadow)."""
    if not THEMES[theme].get('snow'):
        return GROUND
    return [(ch, group, 'random' if ch in 'lw' else draw, flags) for ch, group, draw, flags in GROUND]


# What each ground character means (make_art.py writes it to assets/ground.txt):
# (char, group, fixed|random|auto, flags), as ground.txt describes them.
GROUND = [
    (',', 'GRASS', 'random', ''),
    ("'", 'TUFTS', 'random', ''),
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
