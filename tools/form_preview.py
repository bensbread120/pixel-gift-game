"""The order form's live preview: each person drawn as the buyer picks their
looks, and everyone together outside the player's cottage at the end.

The form can't run the art code, so gift.py deploy hands it everything
already worked out (order_site.write_options puts it in options.js):

  parts()        every part of a person (each outfit's walk, the hair under
                 each hat, the beard, glasses and hats) with each pixel's
                 colour, or its class and ramp step (see CODES), which
                 web/order/preview.js stacks and colours the way
                 people.sprites() does
  render()       the same stacking here, as the browser does it
  check()        draws sample looks both ways and fails if one pixel differs,
                 so a change to people.py can't leave the form showing
                 something the build won't make (deploy runs it)
  scene(theme)   the backdrop for everyone together: the start of the walk
                 (content/places/home.txt) in the theme, drawn as the game
                 draws it, split into what stands behind the people and what
                 stands in front of them

    tools/.venv/Scripts/python tools/form_preview.py check [--all]
        --all: every hairstyle under every hat (about two minutes), not just
        the few samples deploy checks

How a part's pixel is coded (one byte each):
    0                       clear
    1 .. len(colours)       colours[code - 1]: a fixed colour (outline, eyes,
                            shoes, glasses, hats), already on the palette
    CODES[k] + step         class k (skin, hair, top, bottom): the buyer's
                            ramp for it, `step` colours from the ramp's main
                            one (clamped to the ramp's ends)
    BLUSH                   the cheeks: a colour that suits the skin
    HOLE                    clears what's under it (a see-through pixel: the
                            build's palette snap drops it)
"""
import base64
import math
import os
import sys

from PIL import Image

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)

import looks      # noqa: E402
import palette as pal   # noqa: E402
import people     # noqa: E402
import recolour as rc   # noqa: E402

STEPS = 16                                    # a step is within (-STEPS, STEPS)
CLASSES = ('skin', 'hair', 'top', 'bottom')
CODES = {k: 64 + 2 * STEPS * i + STEPS for i, k in enumerate(CLASSES)}   # 80, 112, 144, 176
BLUSH, HOLE = 224, 255
# the order form's name for each class's colour, and its ramps (looks.py)
CHOICE = {'skin': 'skin', 'hair': 'hair', 'top': 'outfit', 'bottom': 'trousers'}
RAMPS = {'skin': looks.SKIN, 'hair': looks.HAIR, 'top': looks.OUTFIT, 'bottom': looks.TROUSERS}
# A ramp whose colours say their own place on it: run through people's
# recolouring, a pixel comes out as its step from the ramp's main colour.
_PROBE = (tuple((i, 0, 0, 255) for i in range(2 * STEPS + 1)), STEPS)
DIRS = people.DIRS                            # south, east, north; west is east mirrored


def _hex(c):
    return '%02x%02x%02x' % tuple(c[:3])


def _fixed():
    return list(pal.people_colours())


def _code(c, k, fns, colours):
    """A visible pixel's code from its colour and class, the way
    people.finish() colours it."""
    f = fns.get(k)
    if k == 'blush' and f:
        return BLUSH
    if k in CODES and f:
        step = f(c)[0] - STEPS
        if abs(step) >= STEPS:
            raise ValueError(f'a {k} pixel {step} steps from its ramp\'s main colour')
        return CODES[k] + step
    return 1 + colours.index(pal.nearest(c[:3], people=True))


def _codes(img, class_of, fns, colours, layer):
    """Every pixel's code. A layer's see-through pixel still covers what's
    under it (people.blit copies it), then the snap clears it: a HOLE."""
    W, H = img.size
    p = img.load()
    grid = bytearray(W * H)
    for y in range(H):
        for x in range(W):
            c = p[x, y]
            if not c[3]:
                continue
            if c[3] < 128:
                grid[y * W + x] = HOLE if layer else 0
            else:
                grid[y * W + x] = _code(c, class_of(x, y, c), fns, colours)
    return grid


def _pack(grid, W, H):
    """A part cropped to what it draws: {x, y, w, h, px: base64 codes}, or None."""
    on = [i for i, v in enumerate(grid) if v]
    if not on:
        return None
    xs, ys = [i % W for i in on], [i // W for i in on]
    x0, x1, y0, y1 = min(xs), max(xs) + 1, min(ys), max(ys) + 1
    out = bytearray()
    for y in range(y0, y1):
        out += grid[y * W + x0:y * W + x1]
    return {'x': x0, 'y': y0, 'w': x1 - x0, 'h': y1 - y0, 'px': base64.b64encode(bytes(out)).decode('ascii')}


def _layer_class(cls):
    return lambda x, y, c: 'outline' if rc.hsv(c)[2] < 0.18 else cls


def _hair_fns(state):
    return {'hair': people.hair_fn(state, _PROBE)} if state else {}


def parts():
    """Everything web/order/preview.js needs to draw any look (see the top)."""
    colours = _fixed()
    hats = [e for e in looks.EXTRAS if people.EXTRAS[e][1] == 'hat']
    out = {
        'frame': [people.FW, people.FH],
        'colours': [_hex(c) for c in colours],
        'codes': {**CODES, 'blush': BLUSH, 'hole': HOLE, 'steps': STEPS},
        'ramps': {CHOICE[k]: {name: [[_hex(c) for c in cols], base] for name, (cols, base) in RAMPS[k].items()}
                  for k in CLASSES},
        'blush': {},
        'outfits': {},
        'hairstyles': {},
        'extras': {},
    }
    for name, rmp in looks.SKIN.items():
        out['blush'][name] = _hex(people.colour_fns({**people.DEFAULT_LOOK, 'skin': rmp})['blush'](None))

    # outfits: each walk frame with the base head pasted on, bald
    for outfit in looks.CLOTHES:
        state = people.OUTFITS[outfit]
        bases = people.outfit_bases(outfit)
        fns = {k: pal.ramp_fn(bases[k], _PROBE, people.RAMP_STEP) for k in ('skin', 'top', 'bottom') if k in bases}
        fns['blush'] = True
        entry = {}
        for d in DIRS:
            frames = []
            for body in people.frames(state, 'walk', d):
                img, off, _ = people.compose(body, d, {'hairstyle': 'bald', 'extras': []})
                classes = people.classify(img, d, off, [])
                grid = _codes(img, lambda x, y, c: classes.get((x, y)), fns, colours, layer=False)
                part = _pack(grid, *img.size)
                part['head'] = list(off)
                frames.append(part)
            entry[d] = frames
            entry['size'] = list(body.size)
        out['outfits'][outfit] = entry

    # hairstyles: what each takes away from the bald head, and its hair as is
    # and squashed under each hat
    for hs in looks.HAIRSTYLES:
        state = people.HAIRSTYLES[hs]
        if not state:
            out['hairstyles'][hs] = {}
            continue
        fns = _hair_fns(state)
        tuck = hs in people.TUCK_UNDER_HATS
        hair, erase = {}, {}
        for hat in [''] + hats:
            hair[hat] = {}
            for d in DIRS:
                lay = people.layer(state, d)
                if hat:
                    lay = people.squash_under_hat(lay, people.layer(people.EXTRAS[hat][0], d), d, tuck=tuck)
                hair[hat][d] = _pack(_codes(lay, _layer_class('hair'), fns, colours, layer=True), *lay.size)
        for d in DIRS:
            erase[d] = [v for xy in sorted(people.erased(state, d)) for v in xy]
        out['hairstyles'][hs] = {'hair': hair, 'erase': erase}

    # extras: face ones go under the hair, hats over it; a hair-coloured one
    # (the beard) takes its shades from the hairstyle, so it has one per hairstyle
    for name in looks.EXTRAS:
        state, kind = people.EXTRAS[name]
        by_hair = name in people.HAIR_COLOURED
        keys = looks.HAIRSTYLES if by_hair else ['*']
        cls = 'hair' if by_hair else 'fixed'
        dirs = {}
        for key in keys:
            fns = _hair_fns(people.HAIRSTYLES.get(key) or state) if by_hair else {}
            dirs[key] = {}
            for d in DIRS:
                lay = people.layer(state, d)
                dirs[key][d] = _pack(_codes(lay, _layer_class(cls), fns, colours, layer=True), *lay.size)
        out['extras'][name] = {'hat': kind == 'hat', 'by_hair': by_hair, 'parts': dirs}
    return out


# ---------------------------------------------------------------------------
# drawing from the parts, as web/order/preview.js does
# ---------------------------------------------------------------------------
def _blit(grid, W, H, part, dx, dy):
    if not part:
        return
    px = base64.b64decode(part['px'])
    for y in range(part['h']):
        for x in range(part['w']):
            v = px[y * part['w'] + x]
            X, Y = part['x'] + x + dx, part['y'] + y + dy
            if v and 0 <= X < W and 0 <= Y < H:
                grid[Y * W + X] = 0 if v == HOLE else v


def _colour(prev, look, v):
    cols = prev['colours']
    if v <= len(cols):
        return cols[v - 1]
    if v == BLUSH:
        return prev['blush'][look['skin']]
    k = min(CLASSES, key=lambda c: abs(v - CODES[c]))
    ramp, base = prev['ramps'][CHOICE[k]][look[CHOICE[k]]]
    return ramp[max(0, min(len(ramp) - 1, base + v - CODES[k]))]


def render(prev, look, d):
    """The four walk frames the form draws for `look` (the form's names:
    hairstyle, clothes, extras, skin, hair, outfit, trousers) facing d
    ('south', 'east', 'north' or 'west'), each FW x FH RGBA."""
    if d == 'west':
        return [f.transpose(Image.FLIP_LEFT_RIGHT) for f in render(prev, look, 'east')]
    outfit = prev['outfits'][look['clothes']]
    W, H = outfit['size']
    hs = prev['hairstyles'][look['hairstyle']]
    extras = [e for e in prev['extras'] if e in look.get('extras', [])]
    face = [e for e in extras if not prev['extras'][e]['hat']]
    hats = [e for e in extras if prev['extras'][e]['hat']]
    grids = []
    for body in outfit[d]:
        g = bytearray(W * H)
        _blit(g, W, H, body, 0, 0)
        dx, dy = body['head']
        er = hs.get('erase', {}).get(d, [])
        for i in range(0, len(er), 2):
            X, Y = er[i] + dx, er[i + 1] + dy
            if 0 <= X < W and 0 <= Y < H:
                g[Y * W + X] = 0
        for e in face:
            x = prev['extras'][e]
            _blit(g, W, H, x['parts'][look['hairstyle'] if x['by_hair'] else '*'][d], dx, dy)
        if 'hair' in hs:
            _blit(g, W, H, hs['hair'][hats[0] if hats else ''][d], dx, dy)
        for e in hats:
            _blit(g, W, H, prev['extras'][e]['parts']['*'][d], dx, dy)
        grids.append(g)
    # people.place(): cropped together, centred, feet on the bottom row
    on = [(i % W, i // W) for g in grids for i, v in enumerate(g) if v]
    x0, y0 = min(p[0] for p in on), min(p[1] for p in on)
    x1, y1 = max(p[0] for p in on) + 1, max(p[1] for p in on) + 1
    FW, FH = prev['frame']
    ox, oy = (FW - (x1 - x0)) // 2, FH - (y1 - y0)
    out = []
    for g in grids:
        img = Image.new('RGBA', (FW, FH), (0, 0, 0, 0))
        q = img.load()
        for y in range(y0, y1):
            for x in range(x0, x1):
                v = g[y * W + x]
                if v:
                    q[x - x0 + ox, y - y0 + oy] = rc.hexc(_colour(prev, look, v))
        out.append(img)
    return out


# Looks deploy checks: between them every hat, the beard on a hairstyle and
# on a bald head, glasses, the afro tucked under a hat, long hair under the
# Santa hat, ramps clamped at both ends, and every outfit and skin.
SAMPLES = [
    {'hairstyle': 'afro', 'clothes': 'dress', 'extras': ['beard', 'glasses', 'santa hat'],
     'skin': 'deep', 'hair': 'grey', 'outfit': 'white', 'trousers': 'black'},
    {'hairstyle': 'long wavy', 'clothes': 'coat', 'extras': ['santa hat'],
     'skin': 'light', 'hair': 'ginger', 'outfit': 'pink', 'trousers': 'beige'},
    {'hairstyle': 'bald', 'clothes': 'christmas jumper', 'extras': ['beard', 'glasses'],
     'skin': 'brown', 'hair': 'black', 'outfit': 'green', 'trousers': 'denim'},
    {'hairstyle': 'braids', 'clothes': 'hoodie', 'extras': ['beanie'],
     'skin': 'light', 'hair': 'blue', 'outfit': 'black', 'trousers': 'brown'},
    {'hairstyle': 'short', 'clothes': 'jumper', 'extras': [],
     'skin': 'deep', 'hair': 'blonde', 'outfit': 'yellow', 'trousers': 'navy'},
    {'hairstyle': 'ponytail', 'clothes': 'shirt', 'extras': ['glasses', 'beanie'],
     'skin': 'brown', 'hair': 'pink', 'outfit': 'purple', 'trousers': 'black'},
]


def all_samples():
    """Every hairstyle under every hat state, with outfits, colours and face
    extras going round, so each appears many times."""
    hats = [[]] + [[e] for e in looks.EXTRAS if people.EXTRAS[e][1] == 'hat']
    face = [[], ['beard'], ['glasses'], ['beard', 'glasses']]
    names = {k: list(RAMPS[k]) for k in CLASSES}
    out, i = [], 0
    for hs in looks.HAIRSTYLES:
        for hat in hats:
            out.append({'hairstyle': hs, 'clothes': looks.CLOTHES[i % len(looks.CLOTHES)],
                        'extras': face[(i // 3) % len(face)] + hat,
                        **{CHOICE[k]: names[k][(i * (j + 3)) % len(names[k])] for j, k in enumerate(CLASSES)}})
            i += 1
    return out


def check(prev, samples=SAMPLES, say=print):
    """Each sample drawn from the parts against people.sprites(): every walk
    frame in every direction. Returns the looks that differ."""
    sides = {'south': 'down', 'north': 'up', 'east': 'right', 'west': 'left'}
    bad = []
    for look in samples:
        spr = people.sprites(looks.person(look, 'check', looks.HERO_DEFAULTS), 'p')
        for d, side in sides.items():
            strip, n = spr['p_walk_' + side]
            want = [strip.crop((i * people.FW, 0, (i + 1) * people.FW, people.FH)) for i in range(n)]
            got = render(prev, look, d)
            if len(got) != n or any(a.tobytes() != b.tobytes() for a, b in zip(got, want)):
                say(f'  preview differs from the build: {look} facing {d}')
                bad.append((look, d))
                break
    return bad


# ---------------------------------------------------------------------------
# the scene: the start of the walk, behind and in front of everyone
# ---------------------------------------------------------------------------
T = 16
# The part of home's first layout shown, in tiles: columns 1 to 14 (the door
# is in the middle) and the top seven rows, plus a few pixels for the
# lampposts' shadows.
SCENE_COLS, SCENE_ROWS, SCENE_EXTRA = (1, 15), (0, 7), 4
INK_SHADOW = pal.INK[:3] + (80,)     # the engine's drop shadow (sdl3-demo.cpp, drawShadow)


def _snap_art(v):
    return math.floor(v / 2 + 0.5) * 2


def shadow(img, cx, cy, rx, ry):
    """The engine's drop shadow (drawShadow), in its game pixels (2 to an art
    pixel), onto an art-scale image: see-through ink rows."""
    cx, cy = _snap_art(cx), _snap_art(cy)
    over = Image.new('RGBA', img.size, (0, 0, 0, 0))
    y = -ry
    while y < ry:
        t = (y + 1) / ry
        half = math.floor(rx * math.sqrt(max(0.0, 1 - t * t)) / 2) * 2
        if half > 0:
            x0, y0 = math.floor((cx - half) / 2), math.floor((cy + y) / 2)
            for x in range(x0, x0 + half):
                if 0 <= x < img.width and 0 <= y0 < img.height:
                    over.putpixel((x, y0), INK_SHADOW)
        y += 2
    img.alpha_composite(over)


def _tile_for(layout, groups, kinds, c, r):
    ch = layout.ground[r][c]
    group, draw, flags = kinds[ch]
    tiles_ = groups[group]
    joins = flags.split('joins ')[1].split()[0] if 'joins ' in flags else ch

    def same(cc, rr):
        if not (0 <= cc < layout.w and 0 <= rr < layout.h):
            return True       # continues off the edge
        return layout.ground[rr][cc] in joins
    m = (same(c, r - 1) and 1) | (same(c + 1, r) and 2) | (same(c, r + 1) and 4) | (same(c - 1, r) and 8)
    if draw == 'auto8':
        import tiles
        m |= (same(c + 1, r - 1) and 16) | (same(c + 1, r + 1) and 32) | (same(c - 1, r + 1) and 64) | \
             (same(c - 1, r - 1) and 128)
        return tiles_[min(tiles.BLOB_MASKS.index(tiles.blob_mask(m)), len(tiles_) - 1)]
    if draw == 'auto':
        return tiles_[min(m, len(tiles_) - 1)]
    if draw == 'random':
        h = ((c * 73856093) ^ (r * 19349663)) & 0xffffffff
        return tiles_[h % len(tiles_)]
    return tiles_[0]


def scene(theme):
    """(behind, in front, actors, ground patch) for a theme. behind and in
    front are art-scale images of the shown part of home; actors is where the
    hero, partner and pet stand, as the engine's actor positions (the top-left
    of the cell they stand in) in that image; the ground patch is a few tiles
    of plain ground, for behind each person on the form."""
    import landmarks
    import make_maps
    import props
    import tiles
    home = landmarks.get('home', 'place')
    layout = home.layouts[0]
    groups = dict(tiles.tile_groups(theme))
    kinds = {ch: (group, draw, flags) for ch, group, draw, flags in tiles.ground(theme)}
    W, H = layout.w * T, layout.h * T
    back = Image.new('RGBA', (W, H), (0, 0, 0, 255))
    for r in range(layout.h):
        for c in range(layout.w):
            back.alpha_composite(_tile_for(layout, groups, kinds, c, r).convert('RGBA'), (c * T, r * T))

    defs = {name: (sprite, fw, fh, flags) for name, sprite, fw, fh, flags in make_maps.PROPS}
    placed, markers = layout.items(make_maps.PROP_CHARS)
    placed = placed + [(name, x, y) for th, name, x, y in home.decor if th == theme]
    art = props.sprites(theme)
    hx, hy = markers['hero']
    # the player and the partner side by side on the doorstep, the pet in front
    actors = {'hero': (hx * T - 4, hy * T), 'partner': (hx * T + 20, hy * T), 'pet': (hx * T + 8, hy * T + T)}
    people_sort = hy * T + T                  # the engine's sortY for the two people

    front = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    drawn = []
    for name, x, y in placed:
        sprite, fw, fh, flags = defs[name]
        if sprite not in art:
            continue
        strip, n = art[sprite]
        img = strip.crop((0, 0, strip.width // n, strip.height))
        words = flags.split()
        if 'shadow' in words:
            w = fw * 2 * T * float(words[words.index('shadow') + 1])
            ry = min(18.0, max(6.0, w * 0.18))
            lean = img.height * 2 * 0.12
            shadow(back, x * 2 * T + fw * T + lean, (y + fh) * 2 * T - ry * 0.4, w / 2, ry)
        drawn.append(((y + fh) * T, 'flat' in words, img, x, y, fw, fh))
    for sort_y, flat, img, x, y, fw, fh in sorted(drawn, key=lambda d: (not d[1], d[0])):
        at = (x * T + (fw * T - img.width) // 2, (y + fh) * T - img.height)
        (back if flat or sort_y <= people_sort else front).alpha_composite(img, at)

    box = (SCENE_COLS[0] * T, SCENE_ROWS[0] * T, SCENE_COLS[1] * T, SCENE_ROWS[1] * T + SCENE_EXTRA)
    actors = {k: (x - box[0], y - box[1]) for k, (x, y) in actors.items()}
    patch = Image.new('RGBA', (3 * T, 3 * T))
    for i in range(9):
        patch.alpha_composite(groups['GRASS'][(i * 5 + 2) % len(groups['GRASS'])].convert('RGBA'),
                              ((i % 3) * T, (i // 3) * T))
    return back.crop(box), front.crop(box), actors, patch


def write_scenes(img_dir, themes):
    """The scene's pictures into img_dir, and what the form needs to know of them."""
    out = {'themes': {}}
    for t in themes:
        back, front, actors, patch = scene(t)
        back.save(os.path.join(img_dir, f'scene-{t}.png'))
        front.save(os.path.join(img_dir, f'scene-{t}-front.png'))
        patch.save(os.path.join(img_dir, f'ground-{t}.png'))
        out['themes'][t] = {'back': f'img/scene-{t}.png', 'front': f'img/scene-{t}-front.png',
                            'ground': f'img/ground-{t}.png'}
        out.update({'w': back.width, 'h': back.height, 'actors': actors, 'tile': T})
    return out


if __name__ == '__main__':
    if len(sys.argv) < 2 or sys.argv[1] != 'check':
        sys.exit(__doc__)
    samples = all_samples() if '--all' in sys.argv else SAMPLES
    bad = check(parts(), samples)
    print(f'{len(samples) - len({str(b[0]) for b in bad})} of {len(samples)} looks match the build')
    sys.exit(1 if bad else 0)
