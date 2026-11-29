"""Build the game's maps into assets/maps/*.txt, and assets/props.txt.

    tools/.venv/Scripts/python tools/make_maps.py

The interiors (bedroom, living room) are drawn below by hand as two grids of
the same size: ground (one character per cell; GROUND in tiles.py says what
each means) and objects (props and markers, from PROP_CHARS and
MARKER_CHARS). The village is generated for each gift by village.py, from
the stops the buyer picked (landmarks.py) and a seed. Each map file lists its
flags, the ground, every prop by name (a tree on each forest cell) and the
named markers; the game reads them at startup, so a new map or prop never
needs the game rebuilt. The format is described in sdl3-demo/world.h.

This script writes the template's maps (summer, the classic six stops);
make_art.generate() writes each gift's for its theme and stops.
"""
import os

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
MARKER_CHARS = {'@': 'hero', '&': 'pet'}   # in the interiors' grids

# Props placed by position rather than in the object grids (a rug lies under
# whatever stands on it): map -> [(prop, column, row of its top-left cell)].
RUGS = {'bedroom': [('rug', 2, 2)], 'living': [('rug', 2, 2)]}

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

# The village's seed and stops for the template's own assets/ (the placeholder gift).
TEMPLATE_SEED = 1


def tree_kind(c, r):
    """Which tree stands on a forest cell: mostly leafy, some pines, the odd
    one turning orange. A hash of the cell, so the forest never shuffles."""
    h = ((c * 73856093) & 0xFFFFFFFF) ^ ((r * 19349663) & 0xFFFFFFFF)
    mixed = ((h ^ (h >> 15)) * 2246822519) & 0xFFFFFFFF
    mixed ^= mixed >> 13
    return 'tree1' if h % 5 == 0 else 'tree2' if mixed % 7 == 0 else 'tree0'


def from_grids(ground, objects):
    """An interior's grids -> (ground rows, props, markers)."""
    assert len(ground) == len(objects)
    props, markers = [], []
    for r, (grow, orow) in enumerate(zip(ground, objects)):
        assert len(grow) == len(orow) == len(ground[0]), (grow, orow)
        for c, o in enumerate(orow):
            if o in PROP_CHARS:
                props.append((PROP_CHARS[o], c, r))
            elif o in MARKER_CHARS:
                markers.append((MARKER_CHARS[o], c, r))
            elif o not in '. ':
                raise SystemExit(f'no prop or marker for {o!r} at {c},{r}')
    return ground, props, markers


def write(name, ground, props, markers, assets=ASSETS):
    """One map file: its flags, the ground, every prop (a tree on each forest
    cell first, then the rest by row: characters on the same row are drawn in
    this order) and its markers."""
    order = list(RUGS.get(name, []))
    by_row = {}
    for p, c, r in props:
        by_row.setdefault(r, []).append((c, 1, p))
    for r, row in enumerate(ground):
        here = by_row.get(r, []) + [(c, 0, tree_kind(c, r)) for c, g in enumerate(row) if g == 'T']
        order += [(p, c, r) for c, _, p in sorted(here)]
    lines = [f'# {name} map -- written by tools/make_maps.py; the format is described in sdl3-demo/world.h']
    lines += FLAGS.get(name, [])
    lines += ['ground'] + list(ground)
    lines += ['props'] + [f'{p} {c} {r}' for p, c, r in order]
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


def generate(assets=ASSETS, theme='summer', stops=None, seed=TEMPLATE_SEED, keep=None):
    """props.txt and every map: the interiors, and the village generated for
    these stops (landmark ids in walking order; the classic six if None) and
    seed. make_art.generate() calls this, so each gift gets its own village.

    keep: a file to keep the village in (a gift's orders/<id>/village.json).
    The first build writes it; later builds use it again while the stops, seed
    and theme are the same, so a gift's map never changes when the generator
    or a landmark's layout does. Delete it (or change the seed) for a new one.

    Returns (the village (village.Village), whether it was kept from before)."""
    import json
    import landmarks
    import village
    stops = list(stops or landmarks.CLASSIC)
    write_props(assets)
    write('bedroom', *from_grids(*BEDROOM), assets)
    write('living', *from_grids(*LIVING), assets)
    v, kept = None, False
    if keep and os.path.exists(keep):
        with open(keep, encoding='utf-8') as f:
            saved = json.load(f)
        if (saved.get('stops'), saved.get('seed'), saved.get('theme')) == (stops, seed, theme):
            v = village.Village(saved['ground'], [tuple(p) for p in saved['props']],
                                [tuple(m) for m in saved['markers']], seed, 0, saved.get('stream', False))
            kept = True
    if v is None:
        v = village.generate(stops, seed, theme)
        if keep:
            with open(keep, 'w', encoding='utf-8', newline='\n') as f:
                json.dump({'stops': stops, 'seed': seed, 'theme': theme, 'stream': v.stream,
                           'ground': v.ground, 'props': v.props, 'markers': v.markers}, f)
    write('village', v.ground, v.props, v.markers, assets)
    return v, kept


if __name__ == '__main__':
    v, _ = generate()
    print(f'props and maps written to {ASSETS} (village {len(v.ground[0])}x{len(v.ground)}, seed {v.seed})')
