"""Landmarks and set pieces: what a gift's village is made of.

    content/landmarks/<id>.txt   a stop the buyer can pick (the fountain, the
                                 ducks, ...): one per memory
    content/places/<id>.txt      the set pieces every village has: `home`,
                                 where the walk starts, and `field`, where it
                                 ends with the picnic

village.py lays them out along a generated trail, and story.py writes each
chosen landmark's lines into the story. A new landmark is a new file here
(plus its art, if it needs new props): nothing else changes.

How many stops a gift has, and whether a landmark may come twice, is STOPS.

File format (one directive per line; # starts a comment):

    label | The fountain                 what the order form calls it
    label winter | The frozen fountain   ... in one theme (else the plain one)
    say | Ooh, WATER.                    the pet's line on arriving
    say winter | ...                     ... in one theme
    after | Right! This way!             the pet's line after the memory card
    look | A fountain.                   what looking at its main prop says
                                         (optional; the main prop is the first
                                         one in the layout's props grid)
    takes stream                         the village's stream may run into its
                                         water, so it joins the stream (ducks)
    decor winter snowman 9 3             a prop only one theme adds, at a cell
                                         of the layout (set pieces)
    layout                               a way of laying it out; several give
    ground                               the village more ways to fit it in.
    ,,,,,,,,,                            Then the ground, one character per
    =========                            cell as in tiles.GROUND, and below it
    props                                the props grid, the same size. A grid
    ...F.....                            ends at a blank line or the next
                                         ground, props or layout line.
    ....+....

Ground: ',' grass, '=' the trail, '~' water, 'h' hedge, 'o' rock, '*'
flowerbed, 'f' fence, 'l' long grass, 'T' forest, and so on. The trail drawn
in a layout must reach its edge: each 2-wide stretch of '=' on an edge is a
"port", where the trail between places joins it (a longer stretch is the
trail running along that edge). A landmark has two ports (the
trail passes by it), home and field one each (the trail starts at home's door
and ends at the picnic).

Props: '.' nothing, a prop's letter (make_maps.PROP_CHARS) on the top-left
cell of its footprint, and markers: '+' the pet's spot (a landmark's stop;
the field's picnic spot), '@' the hero, '&' the pet, 'b' the partner.

Every layout may also be used mirrored left to right (props keep their
footprints), unless the file says `no mirror`.
"""
import os
from dataclasses import dataclass, field

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LANDMARKS = os.path.join(ROOT, 'content', 'landmarks')
PLACES = os.path.join(ROOT, 'content', 'places')

# How many stops (memories) a gift may have, and whether a landmark may be
# used twice. With repeats off, `max` can't be more than there are landmarks.
STOPS = {'min': 3, 'max': 6, 'repeats': False}

# The walk an order gets if it doesn't choose (orders from before landmarks
# could be chosen): the old village's six, in its order.
CLASSIC = ['fountain', 'tree', 'dragon', 'ducks', 'stall', 'critter']

MARKERS = {'+': 'spot', '@': 'hero', '&': 'pet', 'b': 'partner'}
SIDES = {'W': (-1, 0), 'E': (1, 0), 'N': (0, -1), 'S': (0, 1)}
OPPOSITE = {'W': 'E', 'E': 'W', 'N': 'S', 'S': 'N'}


@dataclass
class Layout:
    ground: list            # rows of ground characters
    props: list             # rows of prop letters and markers, same size

    @property
    def w(self):
        return len(self.ground[0])

    @property
    def h(self):
        return len(self.ground)

    def ports(self):
        """[(side, (x, y) of the port's first cell)]: each 2-cell stretch of
        trail on an edge, its cells going left to right or top to bottom."""
        out = []
        edges = {'N': [(x, 0) for x in range(self.w)], 'S': [(x, self.h - 1) for x in range(self.w)],
                 'W': [(0, y) for y in range(self.h)], 'E': [(self.w - 1, y) for y in range(self.h)]}
        for side, cells in edges.items():
            run = []
            for cell in cells + [None]:
                if cell is not None and self.ground[cell[1]][cell[0]] == '=':
                    run.append(cell)
                    continue
                if len(run) == 1:
                    raise ValueError(f'the trail meets the {side} edge 1 cell wide, not 2')
                if len(run) == 2:
                    out.append((side, run[0]))
                run = []   # longer: the trail runs along this edge, not out of it
        return out

    def mirrored(self, prop_sizes):
        """Left to right. A prop keeps its footprint, so its letter moves to
        the footprint's new top-left cell."""
        ground = [row[::-1] for row in self.ground]
        props = [['.'] * self.w for _ in range(self.h)]
        for y, row in enumerate(self.props):
            for x, ch in enumerate(row):
                if ch == '.':
                    continue
                fw = prop_sizes.get(ch, (1, 1))[0]
                props[y][self.w - x - fw] = ch
        return Layout(ground, [''.join(r) for r in props])

    def items(self, prop_chars):
        """(props [(name, x, y)], markers {name: (x, y)}) of this layout."""
        props, markers = [], {}
        for y, row in enumerate(self.props):
            for x, ch in enumerate(row):
                if ch == '.':
                    continue
                if ch in MARKERS:
                    markers[MARKERS[ch]] = (x, y)
                elif ch in prop_chars:
                    props.append((prop_chars[ch], x, y))
                else:
                    raise ValueError(f'no prop or marker for {ch!r} at {x},{y}')
        return props, markers


@dataclass
class Place:
    id: str
    kind: str                                   # 'landmark' or 'place'
    labels: dict = field(default_factory=dict)  # theme (or None) -> text
    lines: dict = field(default_factory=dict)   # 'say'/'after'/'look' -> {theme or None: text}
    layouts: list = field(default_factory=list)
    takes_stream: bool = False
    mirror: bool = True
    decor: list = field(default_factory=list)   # (theme, prop, x, y)

    def label(self, theme=None):
        return self.labels.get(theme) or self.labels.get(None) or self.id

    def line(self, kind, theme=None):
        """The pet's `say` or `after` line (or the `look` text) in a theme, or ''."""
        by_theme = self.lines.get(kind, {})
        return by_theme.get(theme) or by_theme.get(None) or ''


def parse(path, kind):
    pid = os.path.splitext(os.path.basename(path))[0]
    place = Place(pid, kind)
    with open(path, encoding='ascii') as f:
        lines = f.read().splitlines()
    i = 0

    def fail(msg):
        raise ValueError(f'{os.path.relpath(path, ROOT)}, line {i + 1}: {msg}')

    def grid():
        nonlocal i
        rows = []
        i += 1
        while i < len(lines) and lines[i].strip() and lines[i].strip() not in ('ground', 'props', 'layout'):
            rows.append(lines[i].strip())
            i += 1
        if not rows or len({len(r) for r in rows}) != 1:
            fail('a grid needs rows, all the same length')
        return rows

    layout = None
    while i < len(lines):
        line = lines[i].strip()
        if not line or line.startswith('#'):
            i += 1
            continue
        if '|' in line:
            head, text = (s.strip() for s in line.split('|', 1))
            words = head.split()
            if words[0] not in ('label', 'say', 'after', 'look') or len(words) > 2:
                fail(f'unknown line {head!r}')
            theme = words[1] if len(words) == 2 else None
            if words[0] == 'label':
                place.labels[theme] = text
            else:
                place.lines.setdefault(words[0], {})[theme] = text
            i += 1
            continue
        words = line.split()
        if words == ['takes', 'stream']:
            place.takes_stream = True
        elif words == ['no', 'mirror']:
            place.mirror = False
        elif words[0] == 'decor' and len(words) == 5:
            place.decor.append((words[1], words[2], int(words[3]), int(words[4])))
        elif words == ['layout']:
            layout = {}
            place.layouts.append(layout)
        elif words[0] in ('ground', 'props') and len(words) == 1:
            if layout is None:
                fail(f'{words[0]} before a layout line')
            layout[words[0]] = grid()
            continue
        else:
            fail(f'unknown line {line!r}')
        i += 1

    done = []
    for n, l in enumerate(place.layouts, 1):
        if set(l) != {'ground', 'props'}:
            raise ValueError(f'{pid}: layout {n} needs a ground grid and a props grid')
        if (len(l['ground']), len(l['ground'][0])) != (len(l['props']), len(l['props'][0])):
            raise ValueError(f'{pid}: layout {n}: the ground and props grids differ in size')
        lay = Layout(l['ground'], l['props'])
        ports = lay.ports()
        want = 2 if kind == 'landmark' else 1
        if len(ports) != want:
            raise ValueError(f'{pid}: layout {n} has {len(ports)} ports (trail on its edges); it needs {want}')
        done.append(lay)
    if not done:
        raise ValueError(f'{pid}: no layout')
    place.layouts = done
    return place


_cache = {}


def get(pid, kind='landmark'):
    key = (pid, kind)
    if key not in _cache:
        folder = LANDMARKS if kind == 'landmark' else PLACES
        path = os.path.join(folder, pid + '.txt')
        if not os.path.exists(path):
            raise KeyError(pid)
        _cache[key] = parse(path, kind)
    return _cache[key]


def available():
    """Every landmark id, in a steady order (the classic walk's first)."""
    ids = sorted(f[:-4] for f in os.listdir(LANDMARKS) if f.endswith('.txt'))
    return [i for i in CLASSIC if i in ids] + [i for i in ids if i not in CLASSIC]


def check(stops):
    """Errors in a gift's list of stops (landmark ids), as strings."""
    errors = []
    if not STOPS['min'] <= len(stops) <= STOPS['max']:
        errors.append(f'a gift has {STOPS["min"]} to {STOPS["max"]} stops, not {len(stops)}')
    have = available()
    for s in stops:
        if s not in have:
            errors.append(f'no landmark called {s!r} (there are {", ".join(have)})')
    if not STOPS['repeats']:
        twice = sorted({s for s in stops if stops.count(s) > 1})
        if twice:
            errors.append(f'each landmark can only be used once: {", ".join(twice)}')
    return errors


if __name__ == '__main__':
    for pid in available():
        p = get(pid)
        print(f'{pid}: {p.label()} / {p.label("winter")}, {len(p.layouts)} layouts, '
              f'ports {[ [s for s, _ in l.ports()] for l in p.layouts ]}')
    for pid in ('home', 'field'):
        p = get(pid, 'place')
        print(f'{pid}: ports {[ [s for s, _ in l.ports()] for l in p.layouts ]}')
