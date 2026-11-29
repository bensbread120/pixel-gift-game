"""The village, generated for each gift from its stops and a seed.

    import village
    v = village.generate(['fountain', 'ducks', 'stall'], seed=1234, theme='summer')
    v.ground, v.props, v.markers      # for make_maps.write()

The same stops and seed always give the same village, so a gift can be
rebuilt; another seed gives another layout. How it's made:

1. Sites. Home first, then each stop's landmark in order, then the field, each
   a short walk from the one before in a direction that keeps changing (never
   straight back), with room between every pair. Each site takes one of its
   layouts (landmarks.py), or the layout's mirror image, whose way in faces
   the site before it, where it can.
2. The trail. Each stretch, from one site's way out to the next one's way in,
   is the cheapest route across a field of smooth noise, so it wanders. It
   runs at least two cells before it turns, and keeps clear of the other
   sites and of every other stretch, so trees always stand between two bits
   of trail and the pet never finds a shortcut through the grass.
3. Ground: forest everywhere, grass either side of the trail, and each site's
   own ground and props.
4. A stream, in some villages: it crosses the trail once, straight across a
   straight stretch (where the trail becomes a bridge), and wanders off to the
   map's edge on both sides. A landmark that takes the stream (the ducks) has
   it run into its pond instead, so the pond is fed by the stream.
5. Decoration: flowers, patches of tufty grass, wildflowers in the field.
6. A check that the pet's route between stops (found as the game finds it)
   keeps to the trail. A village that fails is laid out again, from where the
   random numbers have got to, so the result still only depends on the seed.

Python's random.Random gives the same numbers for a seed on every machine and
version, so a gift's village doesn't change between builds.
"""
import heapq
import random
from dataclasses import dataclass, field

import landmarks as lm
import make_maps
import tiles

# --- sizes, in cells -----------------------------------------------------------
BORDER = 7           # forest round the map's edge (the camera shows 6 cells either side)
MARGIN = 2           # grass either side of the trail
TRAIL_GAP = 7        # nearest two stretches of trail may come (2 grass, 3 trees, 2 grass)
SITE_GAP = 5         # nearest a stretch may come to a site it doesn't serve
EDGE = 3             # nearest the trail may come to the map's edge
WALK = (7, 11)       # cells between one site and the next, when placing them
SPACE = 7            # nearest two sites may be
STUB = 3             # brush steps kept clear in front of every port...
STUB_GAP = 5         # ... by this much (2 grass, a tree, 2 grass)
MAX_SIZE = (90, 70)  # largest map, so the village doesn't become one long strip

# --- how the trail wanders -----------------------------------------------------
NOISE_SIZE = 3.0     # cells across a bump in the cost field
NOISE_WEIGHT = 8.0   # how much the bumps matter against distance
TURN = 0.5           # extra cost of a turn
MIN_RUN = 2          # cells the trail runs before it may turn
LONG_RUN = 4         # cells it runs straight before each more costs extra...
STRAIGHT = 2.5       # ... this much, so it winds instead of running straight

# --- the stream ------------------------------------------------------------------
STREAM_CHANCE = 0.6        # villages with a stream (more when a landmark takes it)
STREAM_CHANCE_TAKEN = 0.9
STREAM_RUN = 6             # brush steps of straight trail a crossing needs

DIRS = {'N': (0, -1), 'S': (0, 1), 'W': (-1, 0), 'E': (1, 0)}
TURNS = {'N': 'WE', 'S': 'WE', 'W': 'NS', 'E': 'NS'}
SOLID_GROUND = {ch for ch, _, _, flags in tiles.GROUND if 'solid' in flags.split()}
ROAD_GROUND = {ch for ch, _, _, flags in tiles.GROUND if 'road' in flags.split()}


class Failed(Exception):
    """This attempt at a layout didn't work out; try the next."""


@dataclass
class Site:
    place: lm.Place
    layout: lm.Layout
    x: int = 0
    y: int = 0
    entry: tuple = None    # (side, (x, y) of the port's first cell, in the layout)
    exit: tuple = None
    number: int = 0        # a landmark's stop number

    @property
    def rect(self):
        return (self.x, self.y, self.x + self.layout.w, self.y + self.layout.h)


@dataclass
class Village:
    ground: list
    props: list            # (name, column, row)
    markers: list          # (name, column, row)
    seed: int
    attempts: int
    stream: bool
    trail: list = field(default_factory=list)   # the stretches, as brush positions


def prop_sizes():
    """Prop letter -> footprint (w, h), for mirroring layouts."""
    by_name = {name: (w, h) for name, _, w, h, _ in make_maps.PROPS}
    return {ch: by_name[name] for ch, name in make_maps.PROP_CHARS.items()}


def variants(place):
    """Every layout of a place, and its mirror image where allowed."""
    sizes = prop_sizes()
    out = []
    for l in place.layouts:
        out.append(l)
        if place.mirror:
            m = l.mirrored(sizes)
            if (m.ground, m.props) != (l.ground, l.props):
                out.append(m)
    return out


class Noise:
    """Smooth value noise between 0 and 1, `size` cells across, over a W x H
    map: random values at the corners of a coarse grid, blended smoothly.
    Worked out once per village (cells outside the map take the edge's)."""

    def __init__(self, seed, size, W, H):
        rnd = random.Random(seed)
        cw, ch = int(W / size) + 2, int(H / size) + 2
        corner = [[rnd.random() for _ in range(cw)] for _ in range(ch)]
        self.W, self.H = W, H
        self.v = []
        for y in range(H):
            row = []
            for x in range(W):
                fx, fy = x / size, y / size
                i, j = int(fx), int(fy)
                u, v = fx - i, fy - j
                u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
                p, q = corner[j][i], corner[j][i + 1]
                r, t = corner[j + 1][i], corner[j + 1][i + 1]
                row.append(p + (q - p) * u + (r - p) * v + (p - q - r + t) * u * v)
            self.v.append(row)

    def __call__(self, x, y):
        return self.v[min(max(y, 0), self.H - 1)][min(max(x, 0), self.W - 1)]


# ---------------------------------------------------------------------------
# 1. sites
# ---------------------------------------------------------------------------
def overlaps(a, b, space=0):
    return a[0] - space < b[2] and b[0] - space < a[2] and a[1] - space < b[3] and b[1] - space < a[3]


def choose_layout(place, entry_side, rnd):
    """(layout, entry port, exit port) for a site entered from `entry_side`
    (None for home): a layout with a port on that side if there is one."""
    options = []
    for lay in variants(place):
        ports = lay.ports()
        if entry_side is None:              # home: its one port is the way out
            options.append((lay, None, ports[0]))
            continue
        for k, p in enumerate(ports):
            if p[0] == entry_side:
                other = ports[1 - k] if len(ports) == 2 else None
                options.append((lay, p, other))
    if not options:                         # no port that way: the trail comes round
        for lay in variants(place):
            ports = lay.ports()
            options.append((lay, ports[0], ports[1] if len(ports) == 2 else None))
    return rnd.choice(options)


def candidates(sites, place, last, rnd):
    """Ways to put `place` a short walk on from the last site: (weight, site)."""
    prev = sites[-1]
    heading = prev.exit[0]
    recent = [s.exit[0] for s in sites[-2:]]
    taken = [s.rect for s in sites]
    starts = [stub(s, p) for s in sites for p in (s.entry, s.exit) if p and (s, p) != (prev, prev.exit)]
    options = []
    for d in [heading] + list(TURNS[heading]):
        if last and lm.OPPOSITE[d] not in {sd for l in variants(place) for sd, _ in l.ports()}:
            continue                        # the field must be entered by a port it has
        lay, entry, exit_ = choose_layout(place, lm.OPPOSITE[d], rnd)
        for _ in range(10):
            gap = rnd.randint(*WALK)
            px0, py0, px1, py1 = prev.rect
            if d in 'EW':
                y = rnd.randint(py0 - lay.h + 3, py1 - 3)
                x = px1 + gap if d == 'E' else px0 - gap - lay.w
            else:
                x = rnd.randint(px0 - lay.w + 3, px1 - 3)
                y = py1 + gap if d == 'S' else py0 - gap - lay.h
            site = Site(place, lay, x, y, entry, exit_)
            if any(overlaps(site.rect, r, SPACE) for r in taken):
                continue
            # its ports' stubs clear of the other sites and their stubs
            mine = [stub(site, p) for p in (entry, exit_) if p]
            if any(overlaps(box(c), r, STUB_GAP) for cells in mine for c in (cells,) for r in taken[:-1]):
                continue
            if any(near(m, o, STUB_GAP) for m in mine for o in starts):
                continue
            xs = [r for s in sites + [site] for r in (s.rect[0], s.rect[2])]
            ys = [r for s in sites + [site] for r in (s.rect[1], s.rect[3])]
            w, h = max(xs) - min(xs), max(ys) - min(ys)
            if w + 2 * BORDER > MAX_SIZE[0] or h + 2 * BORDER > MAX_SIZE[1]:
                continue
            # prefer turning (three the same way in a row reads as a corridor)
            # and a compact village
            weight = (0.4 if recent.count(d) == 2 else 1.0) * (1.3 if d != heading else 1.0)
            options.append((weight / (w * h) ** 0.5, site))
            break
    return options


def box(cells):
    xs, ys = [x for x, _ in cells], [y for _, y in cells]
    return (min(xs), min(ys), max(xs) + 1, max(ys) + 1)


def near(a, b, gap):
    return any(max(abs(x - u), abs(y - v)) < gap for x, y in a for u, v in b)


def place_sites(places, rnd, budget=60):
    """Sites with positions and their ports chosen, home first. When a site
    has nowhere to go, the one before it is placed again (up to `budget` times)."""
    lay, _, out = choose_layout(places[0], None, rnd)
    sites = [Site(places[0], lay, 0, 0, None, out)]
    while len(sites) < len(places):
        k = len(sites)
        options = candidates(sites, places[k], k == len(places) - 1, rnd)
        if not options:
            budget -= 1
            if budget <= 0 or k == 1:
                raise Failed(f'no room for {places[k].id}')
            sites.pop()
            continue
        total = sum(wt for wt, _ in options)
        r, acc = rnd.random() * total, 0
        for wt, site in options:
            acc += wt
            if r <= acc:
                break
        if places[k].kind == 'landmark':
            site.number = k
        sites.append(site)
    # move everything inside the map, with forest round it
    x0 = min(s.rect[0] for s in sites) - BORDER
    y0 = min(s.rect[1] for s in sites) - BORDER
    for s in sites:
        s.x -= x0
        s.y -= y0
    W = max(s.rect[2] for s in sites) + BORDER
    H = max(s.rect[3] for s in sites) + BORDER
    return sites, W, H


# ---------------------------------------------------------------------------
# 2. the trail
# ---------------------------------------------------------------------------
def port_brush(site, port):
    """The brush position (top-left of a 2x2) just outside a port, and the
    direction from the port outwards."""
    side, (px, py) = port
    gx, gy = site.x + px, site.y + py
    if side == 'W':
        return (gx - 2, gy), side
    if side == 'E':
        return (gx + 1, gy), side
    if side == 'N':
        return (gx, gy - 2), side
    return (gx, gy + 1), side


def brush_cells(p):
    x, y = p
    return ((x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1))


def astar(start, start_dir, goal_test, h, ok, cost, min_run=MIN_RUN, turn=TURN, long_run=None, straight=0):
    """Cheapest brush route from `start` (already moving `start_dir`), turning
    only after `min_run` steps, to a state goal_test(pos, dir, run) accepts.
    ok(pos) says whether the brush may stand there; cost(pos) is the price of
    stepping onto it; each step straight on after `long_run` costs `straight`
    more. Returns the brush positions, start first, or None."""
    begin = (start, start_dir, 1)
    best = {begin: 0}
    prev = {begin: None}
    heap = [(h(start), 0, 0, begin)]
    tick = 0
    while heap:
        _, g, _, state = heapq.heappop(heap)
        if g > best.get(state, float('inf')):
            continue
        pos, d, run = state
        if goal_test(pos, d, run):
            out = []
            while state:
                out.append(state[0])
                state = prev[state]
            return out[::-1]
        cap = max(min_run, long_run or 0)
        moves = [d] + (list(TURNS[d]) if run >= min_run else [])
        for nd in moves:
            dx, dy = DIRS[nd]
            np_ = (pos[0] + dx, pos[1] + dy)
            if not ok(np_):
                continue
            nrun = min(run + 1, cap) if nd == d else 1
            ng = g + cost(np_) + (turn if nd != d else 0)
            if long_run and nd == d and run >= long_run:
                ng += straight
            ns = (np_, nd, nrun)
            if ng < best.get(ns, float('inf')):
                best[ns] = ng
                prev[ns] = state
                tick += 1
                heapq.heappush(heap, (ng + h(np_), ng, tick, ns))
    return None


def distance_field(cells, W, H, limit):
    """Chebyshev distance from the nearest of `cells`, up to `limit` (beyond: limit):
    a breadth-first spread over the eight neighbours, `limit` rings deep."""
    dist = [[limit] * W for _ in range(H)]
    frontier = []
    for x, y in cells:
        if 0 <= x < W and 0 <= y < H and dist[y][x]:
            dist[y][x] = 0
            frontier.append((x, y))
    for d in range(1, limit):
        nxt = []
        for x, y in frontier:
            for yy in (y - 1, y, y + 1):
                if 0 <= yy < H:
                    row = dist[yy]
                    for xx in (x - 1, x, x + 1):
                        if 0 <= xx < W and row[xx] > d:
                            row[xx] = d
                            nxt.append((xx, yy))
        frontier = nxt
    return dist


def stub(site, port):
    """The cells just outside a port that its stretch of trail will start
    with: kept clear of every other stretch, so no port gets boxed in."""
    (x, y), side = port_brush(site, port)
    dx, dy = DIRS[side]
    return {c for k in range(STUB) for c in brush_cells((x + dx * k, y + dy * k))}


def route_trail(sites, W, H, seed):
    """Each stretch of trail, as brush positions, start to finish."""
    rect_cells = {}
    for i, s in enumerate(sites):
        x0, y0, x1, y1 = s.rect
        rect_cells[i] = [(x, y) for y in range(y0, y1) for x in range(x0, x1)]
    inside = set(c for cells in rect_cells.values() for c in cells)
    stubs = {}                                  # (site index, 'in'/'out') -> cells
    for i, s in enumerate(sites):
        if s.entry:
            stubs[(i, 'in')] = stub(s, s.entry)
        if s.exit:
            stubs[(i, 'out')] = stub(s, s.exit)
    legs, trail_cells = [], set()
    wander = Noise(seed, NOISE_SIZE, W, H)
    for i in range(len(sites) - 1):
        a, b = sites[i], sites[i + 1]
        start, out_dir = port_brush(a, a.exit)
        goal, in_side = port_brush(b, b.entry)
        in_dir = lm.OPPOSITE[in_side]           # moving into b's port
        others = [c for j, cells in rect_cells.items() if j not in (i, i + 1) for c in cells]
        near_site = distance_field(others, W, H, SITE_GAP)
        reserved = set().union(*(cells for key, cells in stubs.items()
                                 if key not in ((i, 'out'), (i + 1, 'in')) and key[0] > i))
        near_trail = distance_field(trail_cells, W, H, TRAIL_GAP)
        near_stub = distance_field(reserved, W, H, STUB_GAP)
        sx, sy = start
        gx, gy = goal

        def why_not(p):
            for x, y in brush_cells(p):
                if not (EDGE <= x < W - EDGE and EDGE <= y < H - EDGE):
                    return 'edge'
                if (x, y) in inside:
                    return 'inside a site'
                if near_site[y][x] < SITE_GAP:
                    return 'near a site'
                gap = STUB_GAP if min(max(abs(x - sx), abs(y - sy)), max(abs(x - gx), abs(y - gy))) <= 3 else TRAIL_GAP
                if near_trail[y][x] < gap:
                    return 'near the trail'
                if near_stub[y][x] < STUB_GAP:
                    return "near another stretch's start"
            return None

        def ok(p):
            return why_not(p) is None

        for end, p in (('start', start), ('end', goal)):
            if why_not(p):
                raise Failed(f'boxed: the {end} of the trail from {a.place.id} is {why_not(p)}')
        leg = astar(start, out_dir,
                    lambda p, d, run: p == goal and d == in_dir and run >= MIN_RUN,
                    lambda p: abs(p[0] - goal[0]) + abs(p[1] - goal[1]),
                    ok, lambda p: 1 + NOISE_WEIGHT * wander(p[0], p[1]),
                    long_run=LONG_RUN, straight=STRAIGHT)
        if leg is None:
            raise Failed(f'no trail from {a.place.id} to {b.place.id}')
        legs.append(leg)
        for p in leg:
            trail_cells.update(brush_cells(p))
    return legs, trail_cells


# ---------------------------------------------------------------------------
# 3-5. ground, stream, decoration
# ---------------------------------------------------------------------------
def stamp(grid, objects, site, theme):
    """A site's ground and props into the map. Returns its markers."""
    props, markers = site.layout.items(make_maps.PROP_CHARS)
    for y, row in enumerate(site.layout.ground):
        for x, ch in enumerate(row):
            grid[site.y + y][site.x + x] = ch
    for name, x, y in props:
        objects.append((name, site.x + x, site.y + y))
    for t, name, x, y in site.place.decor:
        if t == theme:
            objects.append((name, site.x + x, site.y + y))
    out = []
    for name, (x, y) in markers.items():
        if name == 'spot':
            name = f'stop{site.number}' if site.place.kind == 'landmark' else 'picnic'
        out.append((name, site.x + x, site.y + y))
    return out


def straight_runs(leg, length):
    """Middle positions of straight stretches at least `length` steps long, with
    the direction they run."""
    out = []
    i = 0
    while i < len(leg) - 1:
        dx, dy = leg[i + 1][0] - leg[i][0], leg[i + 1][1] - leg[i][1]
        j = i + 1
        while j < len(leg) - 1 and (leg[j + 1][0] - leg[j][0], leg[j + 1][1] - leg[j][1]) == (dx, dy):
            j += 1
        if j - i + 1 >= length:
            out.append((leg[(i + j) // 2], 'EW' if dx else 'NS'))
        i = j
    return out


def add_stream(grid, sites, legs, trail_cells, W, H, rnd, seed):
    """Maybe a stream across the trail (see the module's notes). Returns
    whether one was added."""
    takers = [s for s in sites if s.place.takes_stream]
    if rnd.random() >= (STREAM_CHANCE_TAKEN if takers else STREAM_CHANCE):
        return False
    crossings = [c for leg in legs[1:-1] or legs for c in straight_runs(leg, STREAM_RUN)]
    if not crossings:
        return False
    target = takers[0] if takers else None
    water = set()
    if target:
        x0, y0, x1, y1 = target.rect
        water = {(x, y) for y in range(y0, y1) for x in range(x0, x1) if grid[y][x] == '~'}
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        crossings.sort(key=lambda c: abs(c[0][0] - cx) + abs(c[0][1] - cy))
        crossings = crossings[:3]
    else:
        rnd.shuffle(crossings)
    near_trail = distance_field(trail_cells, W, H, 3)
    meander = Noise(seed + 17, 3.0, W, H)
    blocked = set()
    for s in sites:
        if s is target:
            continue
        x0, y0, x1, y1 = s.rect
        blocked.update((x, y) for y in range(y0 - 2, y1 + 2) for x in range(x0 - 2, x1 + 2))
    if target:
        x0, y0, x1, y1 = target.rect
        props, markers = target.layout.items(make_maps.PROP_CHARS)
        keep = {(target.x + x, target.y + y) for x, y in markers.values()}
        for y in range(y0, y1):
            for x in range(x0, x1):
                if grid[y][x] not in ',~' or (x, y) in keep:
                    blocked.add((x, y))
    for (bx, by), runs in crossings:
        # the crossing: two cells of stream across the two-wide trail
        if runs == 'EW':
            cross = [(bx, by), (bx + 1, by), (bx, by + 1), (bx + 1, by + 1)]
            ends = [((bx, by - 2), 'N'), ((bx, by + 2), 'S')]
        else:
            cross = [(bx, by), (bx, by + 1), (bx + 1, by), (bx + 1, by + 1)]
            ends = [((bx - 2, by), 'W'), ((bx + 2, by), 'E')]
        if target:   # the half nearer the pond runs into it
            ends.sort(key=lambda e: abs(e[0][0] - cx) + abs(e[0][1] - cy))
        corridor = {(x, y) for x, y in cross}
        for (sx, sy), d in ends:
            for k in range(1, 4):
                dx, dy = DIRS[d]
                corridor.update(brush_cells((sx + dx * (k - 1), sy + dy * (k - 1))))

        def ok(p):
            for x, y in brush_cells(p):
                if not (0 <= x < W and 0 <= y < H) or (x, y) in blocked:
                    return False
                if (x, y) not in corridor and (near_trail[y][x] < 3):
                    return False
            return True

        halves = []
        for n, ((sx, sy), d) in enumerate(ends):
            if not ok((sx, sy)):
                break
            if target and n == 0:
                goal = lambda p, dd, run: any(c in water for c in brush_cells(p))
                tx, ty = min(water, key=lambda c: abs(c[0] - sx) + abs(c[1] - sy))
                heur = lambda p: abs(p[0] - tx) + abs(p[1] - ty)
            else:
                goal = lambda p, dd, run: p[0] <= 0 or p[1] <= 0 or p[0] >= W - 2 or p[1] >= H - 2
                heur = lambda p: min(p[0], p[1], W - 2 - p[0], H - 2 - p[1])
            half = astar((sx, sy), d, goal, heur, ok,
                         lambda p: 1 + 3 * meander(p[0], p[1]), min_run=3, turn=0.5)
            if half is None:
                break
            halves.append(half)
        if len(halves) != 2:
            continue
        for half in halves:
            for p in half:
                for x, y in brush_cells(p):
                    if 0 <= x < W and 0 <= y < H and grid[y][x] not in '=HI':
                        grid[y][x] = '~'
        for x, y in cross:
            grid[y][x] = 'H' if runs == 'EW' else 'I'
        return True
    return False


def decorate(grid, rnd, seed, markers):
    """Wildflowers in the field, flowers and patches of tufty grass on the lawn."""
    H, W = len(grid), len(grid[0])
    spots = {(x, y) for _, x, y in markers}
    patches = Noise(seed + 31, 3.0, W, H)
    for y in range(H):
        for x in range(W):
            ch = grid[y][x]
            if ch == 'l' and rnd.random() < 0.18:
                grid[y][x] = 'w'
            elif ch == ',' and (x, y) not in spots:
                if rnd.random() < 0.08:
                    grid[y][x] = ';'
                elif patches(x, y) > 0.58:
                    grid[y][x] = "'"


# ---------------------------------------------------------------------------
# 6. the check
# ---------------------------------------------------------------------------
def solid_cells(grid, props):
    sizes = {name: (w, h, 'solid' in flags.split()) for name, _, w, h, flags in make_maps.PROPS}
    out = set()
    for y, row in enumerate(grid):
        for x, ch in enumerate(row):
            if ch in SOLID_GROUND:
                out.add((x, y))
    for name, x, y in props:
        w, h, solid = sizes[name]
        if solid:
            out.update((x + i, y + j) for i in range(w) for j in range(h))
    return out


def pet_route(grid, solid, start, goal):
    """The game's route-finding (world.h, route()): roads cost 1, other
    walkable ground 4, the goal may be solid. Returns the cells, or None."""
    H, W = len(grid), len(grid[0])
    best = {start: 0}
    prev = {start: None}
    heap = [(0, start)]
    while heap:
        g, p = heapq.heappop(heap)
        if p == goal:
            out = []
            while p:
                out.append(p)
                p = prev[p]
            return out[::-1]
        if g > best[p]:
            continue
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            n = (p[0] + dx, p[1] + dy)
            if not (0 <= n[0] < W and 0 <= n[1] < H) or (n in solid and n != goal):
                continue
            ng = g + (1 if grid[n[1]][n[0]] in ROAD_GROUND else 4)
            if ng < best.get(n, float('inf')):
                best[n] = ng
                prev[n] = p
                heapq.heappush(heap, (ng, n))
    return None


def check(grid, props, markers, stops):
    """The pet's walk, stop to stop, keeps to the trail: at most a few steps
    off it (onto each stop's spot), never a shortcut across the grass."""
    at = {name: (x, y) for name, x, y in markers}
    solid = solid_cells(grid, props)
    walk = ['pet'] + [f'stop{k}' for k in range(1, len(stops) + 1)] + ['picnic']
    for a, b in zip(walk, walk[1:]):
        if a not in at or b not in at:
            raise Failed(f'no marker {a if a not in at else b}')
        path = pet_route(grid, solid, at[a], at[b])
        if path is None:
            raise Failed(f'the pet cannot get from {a} to {b}')
        off = sum(1 for x, y in path if grid[y][x] not in ROAD_GROUND)
        if off > 4:
            raise Failed(f'the pet leaves the trail for {off} cells between {a} and {b}')


# ---------------------------------------------------------------------------
def generate(stops, seed, theme='summer', attempts=60):
    """The village for these stops (landmark ids, in walking order)."""
    errors = lm.check(stops)
    if errors:
        raise ValueError('; '.join(errors))
    places = [lm.get('home', 'place')] + [lm.get(s) for s in stops] + [lm.get('field', 'place')]
    rnd = random.Random(seed)
    last = None
    for attempt in range(1, attempts + 1):
        try:
            sites, W, H = place_sites(places, rnd)
            legs, trail_cells = route_trail(sites, W, H, seed)
            grid = [['T'] * W for _ in range(H)]
            for x, y in trail_cells:          # grass either side of the trail
                for yy in range(y - MARGIN, y + MARGIN + 1):
                    for xx in range(x - MARGIN, x + MARGIN + 1):
                        if 0 <= xx < W and 0 <= yy < H:
                            grid[yy][xx] = ','
            for x, y in trail_cells:
                grid[y][x] = '='
            objects, markers = [], []
            for s in sites:
                markers += stamp(grid, objects, s, theme)
            stream = add_stream(grid, sites, legs, trail_cells, W, H, rnd, seed)
            decorate(grid, rnd, seed, markers)
            check(grid, objects, markers, stops)
        except Failed as e:
            last = e
            continue
        return Village([''.join(r) for r in grid], objects, markers, seed, attempt, stream, legs)
    raise RuntimeError(f'no village for {stops} with seed {seed} after {attempts} tries: {last}')


# ---------------------------------------------------------------------------
# a quick look: a map of the village as coloured cells
# ---------------------------------------------------------------------------
COLOURS = {'T': (52, 88, 60), ',': (120, 160, 70), "'": (130, 168, 74), ';': (140, 170, 90),
           'l': (190, 180, 80), 'w': (200, 170, 100), '=': (214, 190, 140), '~': (70, 120, 210),
           'H': (150, 100, 60), 'I': (150, 100, 60), 'h': (30, 80, 70), 'o': (120, 120, 130),
           '*': (200, 90, 110), 'f': (120, 80, 50)}


def picture(v, scale=6):
    """The village as an image: ground colours, props as dark boxes, markers
    as dots (red: stops; white: home and picnic)."""
    from PIL import Image, ImageDraw
    H, W = len(v.ground), len(v.ground[0])
    img = Image.new('RGB', (W * scale, H * scale))
    d = ImageDraw.Draw(img)
    for y, row in enumerate(v.ground):
        for x, ch in enumerate(row):
            d.rectangle((x * scale, y * scale, x * scale + scale - 1, y * scale + scale - 1), fill=COLOURS.get(ch, (255, 0, 255)))
    sizes = {name: (w, h) for name, _, w, h, _ in make_maps.PROPS}
    for name, x, y in v.props:
        w, h = sizes[name]
        d.rectangle((x * scale + 1, y * scale + 1, (x + w) * scale - 2, (y + h) * scale - 2), outline=(20, 20, 20), width=2)
    for name, x, y in v.markers:
        c = (230, 40, 40) if name.startswith('stop') else (255, 255, 255)
        d.ellipse((x * scale + 1, y * scale + 1, x * scale + scale - 2, y * scale + scale - 2), fill=c)
    return img


def test(count, sheet=None):
    """Generate `count` villages with random stops (any number allowed, any
    landmarks) and seeds; report any that fail, the tries and time taken, and
    optionally save a sheet of the first twelve pictures."""
    import time
    rnd = random.Random(2026)
    failed, tries, sizes, pictures = [], [], [], []
    start = time.time()
    for n in range(count):
        k = rnd.randint(lm.STOPS['min'], lm.STOPS['max'])
        stops = rnd.sample(lm.available(), k) if not lm.STOPS['repeats'] else rnd.choices(lm.available(), k=k)
        seed = rnd.randrange(100000)
        try:
            v = generate(stops, seed)
        except RuntimeError as e:
            failed.append((stops, seed, str(e)))
            continue
        tries.append(v.attempts)
        sizes.append((len(v.ground[0]), len(v.ground)))
        if sheet and len(pictures) < 12:
            pictures.append(picture(v, 3))
    took = time.time() - start
    print(f'{count} villages: {len(failed)} failed, {took / count:.1f}s each, '
          f'tries mean {sum(tries) / max(1, len(tries)):.1f} max {max(tries, default=0)}, '
          f'largest {max(sizes, key=lambda s: s[0] * s[1], default=None)}')
    for f in failed:
        print('  FAILED', f)
    if sheet and pictures:
        from PIL import Image
        cw, ch = max(p.width for p in pictures), max(p.height for p in pictures)
        out = Image.new('RGB', (4 * (cw + 6), ((len(pictures) + 3) // 4) * (ch + 6)))
        for i, p in enumerate(pictures):
            out.paste(p, ((i % 4) * (cw + 6), (i // 4) * (ch + 6)))
        out.save(sheet)
        print('wrote', sheet)
    return failed


if __name__ == '__main__':
    import sys
    # village.py fountain,ducks,stall 42 out.png   one village, as a picture
    # village.py test 200 [sheet.png]              many villages, checked
    if len(sys.argv) > 1 and sys.argv[1] == 'test':
        sys.exit(1 if test(int(sys.argv[2]) if len(sys.argv) > 2 else 100,
                           sys.argv[3] if len(sys.argv) > 3 else None) else 0)
    stops = sys.argv[1].split(',') if len(sys.argv) > 1 else lm.CLASSIC
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    v = generate(stops, seed)
    print(f'{len(v.ground[0])}x{len(v.ground)}, {v.attempts} tries, stream: {v.stream}')
    out = sys.argv[3] if len(sys.argv) > 3 else 'village.png'
    picture(v).save(out)
    print('wrote', out)
