"""Build the game's maps into assets/maps/*.txt, and assets/props.txt.

    tools/.venv/Scripts/python tools/make_maps.py

The maps are drawn below as two grids of the same size: ground (one
character per cell; GROUND in tiles.py says what each means) and objects
(props and markers, from PROP_CHARS and MARKER_CHARS). The interiors are
drawn by hand; the village is laid out with a few helpers so the route, its
grassy margins (Hero can wander a little) and the forest boundary stay
consistent. Each map file lists its flags, the ground, every prop by name
(a tree on each forest cell) and the named markers; the game reads them at
startup, so a new map or prop never needs the game rebuilt. The format is
described in sdl3-demo/world.h.

Every theme shares these maps; a theme can add a few props of its own
(DECOR, such as the snowy village's snowman). This script writes the
template's maps (summer); make_art.generate() writes each gift's for its theme.
"""
import os
import random

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, 'assets')

# ---------------------------------------------------------------------------
# Props: what maps can place. Written to assets/props.txt for the game.
#   (name, sprite, width, height in tiles, flags)
#   Flags: solid; flat (drawn on the ground, under characters); scenery (can't
#   be looked at); anim <seconds per frame>; shadow <width, as a fraction of
#   the footprint>; asleep <sprite> (shown while the hero sleeps in it);
#   overlay <sprite> <dx> <dy> <seconds per frame> (drawn on top of everything)
# ---------------------------------------------------------------------------
PROPS = [
    ('bed', 'bed', 1, 2, 'solid shadow 0.95 asleep bed_sleeping'),
    ('bookshelf', 'bookshelf', 1, 1, 'solid shadow 1.0'),
    ('plant', 'plant', 1, 1, 'solid shadow 0.8'),
    ('sofa', 'sofa', 2, 1, 'solid shadow 1.0'),
    ('table', 'table', 2, 1, 'solid shadow 0.95'),
    ('cottage_red', 'cottage_red', 3, 2, 'solid shadow 1.08'),
    ('cottage_blue', 'cottage_blue', 3, 2, 'solid shadow 1.08'),
    ('cottage_green', 'cottage_green', 3, 2, 'solid shadow 1.08'),
    ('fountain', 'fountain', 3, 2, 'solid anim 0.35 shadow 1.0'),
    ('bigtree', 'bigtree', 2, 1, 'solid shadow 1.7'),
    ('dragon', 'dragon', 4, 2, 'solid anim 0.55 shadow 1.0 overlay zzz 4 -14 0.8'),
    ('stall', 'stall', 3, 2, 'solid shadow 1.04'),
    ('picnic_mat', 'picnic_mat', 3, 3, 'flat'),
    ('rug', 'rug', 4, 3, 'flat'),
    ('basket', 'basket', 1, 1, 'solid shadow 0.9'),
    ('signpost', 'signpost', 1, 1, 'solid shadow 0.6'),
    ('lamppost', 'lamppost', 1, 1, 'solid shadow 0.55'),
    ('duck', 'duck', 1, 1, 'anim 0.7'),
    ('critter', 'critter', 1, 1, 'solid shadow 0.9'),   # the animal in the hedge
    ('tree0', 'tree0', 1, 1, 'solid shadow 1.1 scenery'),
    ('tree1', 'tree1', 1, 1, 'solid shadow 1.1 scenery'),
    ('tree2', 'tree2', 1, 1, 'solid shadow 1.1 scenery'),
    ('snowman', 'snowman', 1, 1, 'solid shadow 0.8'),
]

# The characters the object grids below use. A prop's character sits on the
# top-left cell of its footprint.
PROP_CHARS = {
    'B': 'bed', 'K': 'bookshelf', 'p': 'plant', 'S': 'sofa', 'A': 'table',
    'C': 'cottage_red', 'D': 'cottage_blue', 'G': 'cottage_green',
    'F': 'fountain', 'Y': 'bigtree', 'R': 'dragon', 'M': 'stall',
    'm': 'picnic_mat', 'k': 'basket', 'n': 'signpost', 'L': 'lamppost',
    'd': 'duck', 'q': 'critter',
}
MARKER_CHARS = {
    '@': 'hero', '&': 'pet', 'b': 'partner',
    '1': 'stop1', '2': 'stop2', '3': 'stop3', '4': 'stop4', '5': 'stop5', '6': 'stop6',
    '7': 'picnic',   # where the pet stops at the end, by the picnic mat
}

# Props placed by position rather than in the object grids (a rug lies under
# whatever stands on it): map -> [(prop, column, row of its top-left cell)].
RUGS = {'bedroom': [('rug', 2, 2)], 'living': [('rug', 2, 2)]}

# Extra props a theme adds, by position: theme -> map -> [(prop, column, row)].
# Keep them off the route and the stops (they're solid). Their sprites come
# from the same theme (props.THEMES).
DECOR = {
    'winter': {'village': [('snowman', 9, 5)]},   # by the hero's front door
}

# Each map's flags (see sdl3-demo/world.h).
FLAGS = {
    'bedroom': ['background 44 27 46', 'hero_asleep', 'pet_facing left'],
    'living': ['background 44 27 46'],
    'village': ['outdoors', 'background 44 27 46', 'ambient bird'],
}

# ---------------------------------------------------------------------------
# Interiors (ground, objects)
# ---------------------------------------------------------------------------
BEDROOM = ([
    "#W###W####",
    "........v.",
    "..........",
    "..........",
    "..........",
    "..........",
    "..........",
], [
    "..........",
    "B...K.....",
    ".@&.......",
    "..........",
    "..........",
    "..........",
    "p........p",
])
# B bed, K bookshelf, p plant, & Pet. Hero starts asleep in the bed and
# gets up at the cell to its right. Each room's rug is a flat prop (RUGS),
# since a character can stand on its corner cell.

LIVING = ([
    "##W####W##",
    "........^.",
    "..........",
    "..........",
    "..........",
    "..........",
    "....ee....",
], [
    "..........",
    "pS.....@.p",
    "..........",
    "..A.......",
    "..........",
    ".....&....",
    "..........",
])

# ---------------------------------------------------------------------------
# Village
# ---------------------------------------------------------------------------
W, H = 62, 44


class Grid:
    def __init__(self):
        self.g = [['T'] * W for _ in range(H)]   # forest everywhere to start
        self.o = [['.'] * W for _ in range(H)]

    def ground(self, x, y, ch):
        if 0 <= x < W and 0 <= y < H:
            self.g[y][x] = ch

    def obj(self, x, y, ch):
        self.o[y][x] = ch

    def rect(self, x0, y0, x1, y1, ch=',', only=None):
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                if only is None or self.g[y][x] in only:
                    self.ground(x, y, ch)

    def ellipse(self, cx, cy, rx, ry, ch=',', only=None):
        for y in range(int(cy - ry), int(cy + ry) + 1):
            for x in range(int(cx - rx), int(cx + rx) + 1):
                if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1.0:
                    if 0 <= x < W and 0 <= y < H and (only is None or self.g[y][x] in only):
                        self.ground(x, y, ch)

    def route(self, pts, margin=2):
        """A 2-wide path along axis-aligned segments, with grass either side."""
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            lx, hx = min(x0, x1), max(x0, x1)
            ly, hy = min(y0, y1), max(y0, y1)
            self.rect(lx - margin, ly - margin, hx + 1 + margin, hy + 1 + margin, ',', only='T')
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            lx, hx = min(x0, x1), max(x0, x1)
            ly, hy = min(y0, y1), max(y0, y1)
            for y in range(ly, hy + 2):
                for x in range(lx, hx + 2):
                    if self.g[y][x] == '~':
                        self.ground(x, y, 'H' if y0 == y1 else 'I')  # bridge
                    elif self.g[y][x] not in 'HI':
                        self.ground(x, y, '=')

    def text(self, layer):
        return [''.join(r) for r in layer]


def village():
    g = Grid()
    rnd = random.Random(7)

    # --- clearings -----------------------------------------------------------
    g.rect(2, 2, 21, 15)                    # home + village square
    g.ellipse(31, 8, 8, 6.5)                # big tree glade
    g.ellipse(38, 21, 8, 5)                 # dragon's hollow
    g.rect(3, 26, 15, 37)                   # market corner
    g.rect(26, 29, 37, 39)                  # flower garden
    g.ellipse(50, 33, 10, 8)                # the field (kept apart from the
    g.rect(44, 27, 57, 39, only='T')        # hollow so there's no shortcut)

    # --- the stream and the duck pond ----------------------------------------
    for y in range(16, H - 2):
        g.ground(23, y, '~'); g.ground(24, y, '~')
    g.ellipse(20, 29, 4.5, 3, '~')

    # --- the route Pet takes ------------------------------------------------
    g.route([(7, 6), (7, 11), (16, 11), (16, 10), (29, 10), (33, 10), (33, 23), (21, 23), (9, 23), (9, 33),
             (21, 33), (31, 33), (45, 33), (45, 30)])

    # --- long grass and wildflowers in the field -------------------------------
    for y in range(H):
        for x in range(40, W):
            if g.g[y][x] == ',' and y >= 27:
                g.ground(x, y, 'w' if rnd.random() < 0.18 else 'l')

    # --- decoration: flowers in the grass, a few rocks and lone trees ---------
    for y in range(H):
        for x in range(W):
            if g.g[y][x] == ',' and rnd.random() < 0.08:
                g.ground(x, y, ';')

    # --- buildings and landmarks (objects anchor at their footprint's top-left)
    g.obj(6, 4, 'C')     # Hero's cottage (door at 7,5)
    g.obj(14, 3, 'D')
    g.obj(17, 6, 'G')
    g.obj(3, 9, 'G')
    g.obj(12, 7, 'F')    # stop 1: the fountain (footprint 12..14, 7..8)
    g.obj(30, 6, 'Y')    # stop 2: the big tree (trunk 30..31, 6)
    g.obj(37, 19, 'R')   # stop 3: the dragon (37..40, 19..20)
    g.obj(17, 29, 'd'); g.obj(20, 28, 'd'); g.obj(19, 31, 'd')  # stop 4: ducks
    g.obj(5, 29, 'M')    # stop 5: the bakery stall (5..7, 29..30)
    g.obj(31, 31, 'q')   # stop 6: an animal in a gap in the hedge (a possum; a deer in the snow)
    g.obj(47, 31, 'm')   # stop 7: the picnic mat (47..49, 31..33)
    g.obj(48, 32, 'b')   # Partner, sitting in the middle of the mat
    g.obj(50, 31, 'k')   # picnic basket

    # the hedge either side of it, flowerbeds in the garden
    for x in range(28, 36):
        if x != 31:
            g.ground(x, 31, 'h')
    for (x0, y0) in ((27, 36), (31, 36), (35, 36)):
        g.rect(x0, y0, x0 + 1, y0 + 1, '*')
    for (x0, y0) in ((27, 29), (34, 29)):
        g.rect(x0, y0, x0 + 1, y0, '*')
    # rocks round the dragon's hollow
    for (x, y) in ((32, 18), (43, 18), (44, 22), (31, 25), (42, 25)):
        g.ground(x, y, 'o')
    # lamp posts and a signpost in the village
    g.obj(5, 12, 'L'); g.obj(18, 12, 'L'); g.obj(11, 6, 'n')
    # fences along the market corner
    for x in range(3, 8):
        g.ground(x, 26, 'f')
    for y in range(26, 29):
        g.ground(3, y, 'f')

    # --- patches of tufty grass, so the lawn isn't one flat green (plain snow in
    # winter): smooth noise a few tiles across, so they come in clumps
    for y in range(H):
        for x in range(W):
            if g.g[y][x] == ',' and patchiness(x, y) > 0.58:
                g.ground(x, y, "'")

    # --- markers -----------------------------------------------------------------
    g.obj(7, 6, '@')     # Hero steps out of the front door
    g.obj(8, 7, '&')     # Pet waits for her
    g.obj(14, 10, '1')   # Pet's spot at each stop
    g.obj(31, 8, '2')
    g.obj(35, 21, '3')
    g.obj(20, 25, '4')
    g.obj(7, 31, '5')
    g.obj(31, 32, '6')
    g.obj(46, 32, '7')
    return g.text(g.g), g.text(g.o)


def patchiness(x, y, size=3.0, seed=11):
    """Smooth value noise between 0 and 1, `size` cells across: where the lawn
    gets its patches of tufty grass."""
    def corner(i, j):
        return random.Random(i * 7919 + j * 104729 + seed).random()
    fx, fy = x / size, y / size
    i, j = int(fx // 1), int(fy // 1)
    u, v = fx - i, fy - j
    u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    a, b, c, d = corner(i, j), corner(i + 1, j), corner(i, j + 1), corner(i + 1, j + 1)
    return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v


def tree_kind(c, r):
    """Which tree stands on a forest cell: mostly leafy, some pines, the odd
    one turning orange. A hash of the cell, so the forest never shuffles."""
    h = ((c * 73856093) & 0xFFFFFFFF) ^ ((r * 19349663) & 0xFFFFFFFF)
    mixed = ((h ^ (h >> 15)) * 2246822519) & 0xFFFFFFFF
    mixed ^= mixed >> 13
    return 'tree1' if h % 5 == 0 else 'tree2' if mixed % 7 == 0 else 'tree0'


def write(name, layers, assets=ASSETS, theme='summer'):
    ground, objects = layers
    assert len(ground) == len(objects), name
    for a, b in zip(ground, objects):
        assert len(a) == len(b) == len(ground[0]), (name, a, b)
    # props in reading order, a forest cell's tree first: characters standing
    # on the same row are drawn in this order
    props, markers = list(RUGS.get(name, [])), []
    for prop, c, r in DECOR.get(theme, {}).get(name, []):
        if ground[r][c] not in ",;'" or objects[r][c] != '.':
            raise SystemExit(f'DECOR {theme}/{name}: {prop} at {c},{r} is not on open ground')
        props.append((prop, c, r))
    for r, (grow, orow) in enumerate(zip(ground, objects)):
        for c, (g, o) in enumerate(zip(grow, orow)):
            if g == 'T':
                props.append((tree_kind(c, r), c, r))
            if o in PROP_CHARS:
                props.append((PROP_CHARS[o], c, r))
            elif o in MARKER_CHARS:
                markers.append((MARKER_CHARS[o], c, r))
            elif o not in '. ':
                raise SystemExit(f'{name}: no prop or marker for {o!r} at {c},{r}')
    lines = [f'# {name} map -- written by tools/make_maps.py; the format is described in sdl3-demo/world.h']
    lines += FLAGS.get(name, [])
    lines += ['ground'] + ground
    lines += ['props'] + [f'{p} {c} {r}' for p, c, r in props]
    lines += ['markers'] + [f'{m} {c} {r}' for m, c, r in markers]
    out = os.path.join(assets, 'maps')
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, name + '.txt'), 'w', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')


def write_props(assets=ASSETS):
    lines = [
        '# Props: what maps can place. Written by tools/make_maps.py from PROPS: edit that instead.',
        '#   prop <name> <sprite> <width> <height> [flags]',
        '#   flags: solid, flat, scenery, anim <s per frame>, shadow <fraction of width>,',
        '#          asleep <sprite>, overlay <sprite> <dx> <dy> <s per frame>',
    ]
    lines += [f'prop {name} {sprite} {w} {h} {flags}'.rstrip() for name, sprite, w, h, flags in PROPS]
    with open(os.path.join(assets, 'props.txt'), 'w', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')


def generate(assets=ASSETS, theme='summer'):
    """props.txt and every map, with the theme's extra props (DECOR).
    make_art.generate() calls this, so each gift gets its theme's maps."""
    write_props(assets)
    write('bedroom', BEDROOM, assets, theme)
    write('living', LIVING, assets, theme)
    write('village', village(), assets, theme)


if __name__ == '__main__':
    generate()
    print('props and maps written to', ASSETS)
