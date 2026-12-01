"""People: the hero and the partner, put together from parts like a paper doll.

Every person is one base body (art-src/pixellab/people/Idle: bald, white
t-shirt, grey shorts). PixelLab drew each outfit, hairstyle and extra as a
"state" of that body, so all of them share its head, and each outfit's poses
were animated on its own skeleton. A person is built from:

  1. an outfit's frames: body, clothes and a bald head, in every pose;
  2. the base's head, pasted over each frame's own head, so the face, hair and
     extras line up in every frame (one head per direction: front, side, back);
  3. a face on that head: neutral, blink, happy (eyes closed) or surprised;
  4. a hairstyle and extras (beard, glasses below the hair, hats above it), cut
     from their states as the pixels that differ from the bald base;
  5. new colours: skin, hair, top and trousers each move onto the buyer's
     ramp of palette colours, keeping PixelLab's shading (palette.ramp_fn);
     everything else (outline, eyes, shoes) snaps to the nearest palette
     colour.

Everything here is at art scale (16 px to a tile); make_art.py doubles it.

Adding a hairstyle or an extra is one PixelLab state of the base (no poses
needed); an outfit is a state plus its poses. See art-src/pixellab/sources.json.
Outfits are drawn green on top and blue below, hair medium brown, so their
colours can be told apart; everything else keeps its colour.
"""
import functools
import os
from PIL import Image

import palette as pal
import recolour as rc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'art-src', 'pixellab', 'people')
CLEAR = (0, 0, 0, 0)
OUTLINE = pal.INK
DIRS = ('south', 'east', 'north')
CHIN = {'south': 13, 'east': 13, 'north': 13}   # last head row in the base's rotations
SCALP = {'south': 9, 'east': 9, 'north': 14}    # rows above this are scalp (the eyes start at 9)
BW = 32                                         # the base's canvas width

# Every sprite a person gets is drawn on this canvas, feet on the bottom row.
FW, FH = 24, 32

# name -> PixelLab state folder
OUTFITS = {
    'jumper': 'outfit_jumper_jeans',
    'dress': 'outfit_dress',
    'hoodie': 'outfit_hoodie',
    'shirt': 'outfit_shirt',
    'coat': 'outfit_coat',
    'christmas jumper': 'outfit_xmas_jumper',
}
HAIRSTYLES = {
    'bald': None,
    'short': 'hair_short_neat',
    'long wavy': 'hair_long_wavy',
    'long straight': 'hair_long_straight',
    'bob': 'hair_bob',
    'ponytail': 'hair_ponytail',
    'bun': 'hair_bun',
    'pixie': 'hair_pixie',
    'messy': 'hair_messy',
    'buzz': 'hair_buzz',
    'short curls': 'hair_curly_short',
    'afro': 'hair_afro',
    'braids': 'hair_braids',
}
# name -> (state folder, layer): 'face' layers sit under the hair, 'hat' over it
EXTRAS = {
    'beard': ('extra_beard', 'face'),
    'glasses': ('extra_glasses', 'face'),
    'beanie': ('extra_beanie', 'hat'),
    'santa hat': ('extra_santa_hat', 'hat'),
}
# extras whose colour follows the hair
HAIR_COLOURED = {'beard'}
# hairstyles that go right under a hat instead of showing round it
TUCK_UNDER_HATS = {'afro'}


def available(table):
    """The entries of OUTFITS/HAIRSTYLES/EXTRAS whose art is in art-src (an
    outfit needs its walk too)."""
    out = []
    for name, v in table.items():
        folder = v[0] if isinstance(v, tuple) else v
        need = os.path.join(folder, 'animations', 'walk') if table is OUTFITS else folder
        if folder is None or os.path.isdir(os.path.join(SRC, need)):
            out.append(name)
    return out


# ---------------------------------------------------------------------------
# loading
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=None)
def load(*parts):
    return Image.open(os.path.join(SRC, *parts)).convert('RGBA')


def frames(state, anim, d):
    folder = os.path.join(SRC, state, 'animations', anim, d)
    return [load(state, 'animations', anim, d, f) for f in sorted(os.listdir(folder))]


def blit(dst, src, dx, dy):
    p, q = src.load(), dst.load()
    for y in range(src.height):
        for x in range(src.width):
            c = p[x, y]
            if c[3] and 0 <= x + dx < dst.width and 0 <= y + dy < dst.height:
                q[x + dx, y + dy] = c


# ---------------------------------------------------------------------------
# heads and faces
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=None)
def head(d):
    """The base's head in direction d (its rotation, cut at the chin)."""
    rot = load('Idle', 'rotations', d + '.png')
    out = Image.new('RGBA', rot.size, CLEAR)
    p, q = rot.load(), out.load()
    for y in range(CHIN[d] + 1):
        for x in range(rot.width):
            q[x, y] = p[x, y]
    return out


# Face pixels on the front head (base rotation coordinates): the eyes and
# mouth, for drawing expressions, and the blush on the cheeks.
EYES_S = (13, 18)               # each eye is one pixel wide...
EYE_ROWS_S = (9, 10)            # ...and two tall
MOUTH_S = ((15, 12), (16, 12))
BLUSH = {'south': {(12, 11), (19, 11)}, 'east': set()}
FOREHEAD_S = (15, 6)            # a plain skin pixel


def face(d, expr):
    """The head with an expression: neutral, blink, happy or surprised."""
    h = head(d).copy()
    if expr == 'neutral' or d != 'south':
        return h
    q = h.load()
    skin = q[FOREHEAD_S]
    if expr in ('blink', 'happy'):
        for x in EYES_S:
            for y in EYE_ROWS_S:
                q[x, y] = skin
            if expr == 'blink':   # half shut: just the lower pixel
                q[x, EYE_ROWS_S[1]] = OUTLINE
            else:                 # shut in a happy curve: ^ ^
                q[x, EYE_ROWS_S[0]] = OUTLINE
                q[x - 1, EYE_ROWS_S[1]] = OUTLINE
                q[x + 1, EYE_ROWS_S[1]] = OUTLINE
    if expr == 'surprised':       # a little round open mouth
        for xy in MOUTH_S:
            q[xy] = OUTLINE
    return h


_heads_found = {}


def find_head(frame, d):
    """Where the base's head sits in an outfit's frame: the offset (dx, dy) from
    the base rotation's coordinates to the frame's, and how well it fits.
    Frames come from load()'s cache, so the same frame is the same object."""
    key = (id(frame), d)
    if key not in _heads_found:
        _heads_found[key] = (_find_head(frame, d), frame)   # keep the frame alive with its key
    return _heads_found[key][0]


def _find_head(frame, d):
    hd = head(d)
    hb = hd.getbbox()
    fb = frame.getbbox()
    hp, fp = hd.load(), frame.load()
    pts = [(x, y) for y in range(hb[1], hb[3]) for x in range(hb[0], hb[2]) if hp[x, y][3]]
    ring = [(x, y) for y in range(hb[1], hb[3] - 3) for x in range(hb[0] - 2, hb[2] + 2)
            if 0 <= x < hd.width and not hp[x, y][3]]
    cx = (fb[0] + fb[2]) // 2 - (hb[0] + hb[2]) // 2
    cy = fb[1] - hb[1]
    best = None
    for dy in range(cy - 4, cy + 7):
        for dx in range(cx - 6, cx + 7):
            cost = 0
            for x, y in pts:
                xx, yy = x + dx, y + dy
                b = fp[xx, yy] if 0 <= xx < frame.width and 0 <= yy < frame.height else CLEAR
                cost += 60 if not b[3] else min(60, rc.dist(hp[x, y], b))
            for x, y in ring:
                xx, yy = x + dx, y + dy
                if 0 <= xx < frame.width and 0 <= yy < frame.height and fp[xx, yy][3]:
                    cost += 30
            if best is None or cost < best[0]:
                best = (cost, dx, dy)
    return best[1], best[2], best[0] / max(1, len(pts))


def paste_head(frame, h, d, dx, dy):
    """Replace the frame's own head with h: clear what's left of the old head
    around it (only skin and outline, so hands and collars stay), then draw h."""
    out = frame.copy()
    hp, q = h.load(), out.load()
    hb = head(d).getbbox()
    mask = {(x + dx, y + dy) for y in range(hb[1], hb[3]) for x in range(hb[0], hb[2]) if hp[x, y][3]}
    for y in range(hb[1] + dy - 2, hb[3] + dy - 2):
        for x in range(hb[0] + dx - 3, hb[2] + dx + 3):
            if (x, y) in mask or not (0 <= x < out.width and 0 <= y < out.height):
                continue
            c = q[x, y]
            if c[3] and body_class(c) in ('skin', 'outline', 'fixed'):
                q[x, y] = CLEAR
    blit(out, h, dx, dy)
    return out


# ---------------------------------------------------------------------------
# hair and extras: what a state adds to the bald base
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=None)
def layer(state, d):
    """The pixels where `state` differs from the bald base in direction d."""
    base = load('Idle', 'rotations', d + '.png')
    st = load(state, 'rotations', d + '.png')
    out = Image.new('RGBA', base.size, CLEAR)
    p, s, q = base.load(), st.load(), out.load()
    W, H = base.size
    scalp = SCALP[d]
    for y in range(H):
        for x in range(W):
            a, b = p[x, y], s[x, y]
            # on the scalp any real change is hair; on the face only a big one
            # (states redraw the face with small colour drift)
            if b[3] and (not a[3] or rc.dist(a, b) > (12 if y < scalp else 40)):
                q[x, y] = b
    # fill holes: a pixel that barely changed (dark hair over a dark ear) but is
    # mostly surrounded by the layer belongs to it too
    for _ in range(2):
        add = []
        for y in range(1, H - 1):
            for x in range(1, W - 1):
                if q[x, y][3] or not s[x, y][3] or body_class(s[x, y]) == 'skin':
                    continue
                n = sum(1 for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))
                        if q[x + dx, y + dy][3])
                if n >= 5:
                    add.append((x, y))
        for x, y in add:
            q[x, y] = s[x, y]
    return out


@functools.lru_cache(maxsize=None)
def erased(state, d):
    """Head pixels a state takes away: where the bald base has head and the state
    has nothing (a hairstyle drawn a pixel inside the bald head's outline)."""
    base = load('Idle', 'rotations', d + '.png').load()
    st = load(state, 'rotations', d + '.png').load()
    return frozenset((x, y) for y in range(CHIN[d] + 1) for x in range(BW)
                     if base[x, y][3] and not st[x, y][3])


def hat_brim(hat, d):
    """The last row of a hat's band round the head: the lowest row where the
    hat covers at least half the head's width. Not the hat's lowest pixel,
    since a Santa hat's bobble hangs down to the shoulders (taking that as the
    brim wiped out long hair above it)."""
    hp, hd = hat.load(), head(d).load()
    brim = None
    for y in range(CHIN[d] + 1):
        width = [x for x in range(hat.width) if hd[x, y][3]]
        if width and sum(1 for x in width if hp[x, y][3]) * 2 >= len(width):
            brim = y
    return brim if brim is not None else hat.getbbox()[3] - 1


def squash_under_hat(hair, hat, d, tuck=False):
    """Hair under a hat: drop the hair that would poke out above its brim, and
    keep the rest close to the head (within 2 px of the bald head's outline
    beside it). Big hair (`tuck`, an afro) goes right under the hat: only what
    lies over the head stays, so it doesn't stick out like wings."""
    hb = hat.getbbox()
    if not hb:
        return hair
    hp, q = hat.load(), hair.copy()
    qq = q.load()
    brim = hat_brim(hat, d)
    for y in range(0, brim):
        for x in range(hair.width):
            if qq[x, y][3] and not hp[x, y][3]:
                qq[x, y] = CLEAR
    hd = head(d).load()
    margin = 1 if tuck else 2
    for y in range(brim, hair.height):
        xs = [x for x in range(hair.width) if y <= CHIN[d] and hd[x, y][3]]
        if not xs:
            if tuck:   # below the chin: tucked hair is all under the hat
                for x in range(hair.width):
                    qq[x, y] = CLEAR
            continue
        lo, hi = xs[0] - margin, xs[-1] + margin
        for x in range(hair.width):
            if qq[x, y][3] and not lo <= x <= hi:
                qq[x, y] = CLEAR
    return q


# ---------------------------------------------------------------------------
# classes, for recolouring
# ---------------------------------------------------------------------------
def body_class(c):
    """A body pixel's class by its colour: the outfits are drawn green on top and
    blue below, so the buyer's colours can go on each."""
    if not c[3]:
        return None
    h, s, v = rc.hsv(c)
    if v < 0.18:
        return 'outline'
    if 65 <= h < 175 and s > 0.15:
        return 'top'
    if 185 <= h < 265 and s > 0.15:
        return 'bottom'
    if s < 0.12:
        return 'fixed'          # whites and greys: shirts' collars, socks, soles
    if (h < 40 or h > 340) and v >= 0.62 and s >= 0.2:
        return 'skin'           # shoes are darker (v under 0.6) and stay 'fixed'
    return 'fixed'              # shoes, belts and the like keep their colour


def head_class(c, x, y, d):
    """A head pixel's class: skin, blush, brow (follows the hair) or fixed (eyes, mouth)."""
    if not c[3]:
        return None
    h, s, v = rc.hsv(c)
    if v < 0.18:
        return 'outline'
    if (x, y) in BLUSH.get(d, ()):
        return 'blush'
    if s < 0.25 and v > 0.8:
        return 'skin'           # the shine on the bald head
    if (h < 50 or h > 330) and v > 0.35:
        return 'skin'           # every shade of the face, down to the dark edge by the outline
    return 'fixed'


def classify(img, d, offset, layers):
    """Class per pixel of a finished frame. `layers` is [(layer image, class)],
    topmost last; a pixel showing a layer's colour takes that layer's class."""
    p = img.load()
    hp = head(d).load()
    dx, dy = offset
    out = {}
    for y in range(img.height):
        for x in range(img.width):
            c = p[x, y]
            if not c[3]:
                continue
            lx, ly = x - dx, y - dy
            k = None
            for lay, cls in reversed(layers):
                if 0 <= lx < lay.width and 0 <= ly < lay.height:
                    lc = lay.getpixel((lx, ly))
                    if lc[3] and lc[:3] == c[:3]:
                        k = 'outline' if rc.hsv(c)[2] < 0.18 else cls
                        break
            if k is None and 0 <= lx < BW and 0 <= ly <= CHIN[d] and hp[lx, ly][3]:
                k = head_class(c, lx, ly, d)
            if k is None:
                k = body_class(c)
            out[(x, y)] = k
    return out


@functools.lru_cache(maxsize=None)
def outfit_bases(outfit):
    """Each class's main colour in an outfit (from its bald walk frames and the
    base head), which is what lands exactly on the buyer's colour."""
    state = OUTFITS[outfit]
    counts = {}
    for d in DIRS:
        for f in frames(state, 'walk', d):
            dx, dy, _ = find_head(f, d)
            img = paste_head(f, head(d), d, dx, dy)
            p = img.load()
            for (x, y), k in classify(img, d, (dx, dy), []).items():
                counts.setdefault(k, {})
                c = p[x, y][:3] + (255,)
                counts[k][c] = counts[k].get(c, 0) + 1
    return {k: rc.most_common(v) for k, v in counts.items()}


# Each hairstyle's shades by share of its pixels, lightest first: the lightest
# fifth is the highlight (one step lighter than the buyer's colour), most is
# the buyer's colour, the darkest is the shadow. By share rather than by how
# light each shade is, so every hairstyle in "dark brown" is equally dark
# brown (some came out a shade lighter, as their shading is spread differently).
HAIR_BANDS = ((0.2, -1), (0.85, 0), (1.0, 1))


@functools.lru_cache(maxsize=None)
def hair_shades(state):
    """rgb -> steps from the buyer's colour, for each colour of a hair state."""
    counts = {}
    for d in DIRS:
        for c in layer(state, d).getdata():
            if c[3] and rc.hsv(c)[2] >= 0.18:
                counts[c[:3]] = counts.get(c[:3], 0) + 1
    total, seen, out = sum(counts.values()), 0, {}
    for c, n in sorted(counts.items(), key=lambda kv: -rc.lightness(kv[0])):
        mid = (seen + n / 2) / total
        seen += n
        out[c] = next(k for limit, k in HAIR_BANDS if mid <= limit)
    return out


def hair_fn(state, rmp):
    """Hair (and a beard) onto the buyer's ramp by HAIR_BANDS. A colour the
    state doesn't have (a beard's, under a hairstyle) takes the step of the
    state's colour nearest it in lightness."""
    shades = hair_shades(state)
    cols, base = rmp
    keys = sorted(shades, key=lambda c: rc.lightness(c))

    def f(col):
        k = shades.get(col[:3])
        if k is None:
            L = rc.lightness(col)
            k = shades[min(keys, key=lambda c: abs(rc.lightness(c) - L))]
        return cols[max(0, min(len(cols) - 1, base + k))]
    return f


# ---------------------------------------------------------------------------
# a whole person
# ---------------------------------------------------------------------------
DEFAULT_LOOK = {'skin': pal.ramp(['cream', 'sand', 'rose', 'plum'], 1),
                'hair': pal.ramp(['sand', 'rose', 'plum', 'ink'], 1),
                'top': pal.ramp(['mint', 'blue', 'indigo', 'navy'], 1),
                'bottom': pal.ramp(['indigo', 'navy', 'ink'], 1),
                'hairstyle': 'short', 'outfit': 'jumper', 'extras': []}
# The blush on the cheeks, by the skin ramp's base colour: a palette colour
# that reads as rosy on it.
BLUSH_ON = {'sand': 'pink', 'rose': 'red', 'umber': 'red'}


def compose(body, d, look, expr='neutral'):
    """One frame: the outfit's body with the base head, a face, hair and extras.
    Returns the image, the head offset and the layers drawn (for classify)."""
    dx, dy, _ = find_head(body, d)
    img = paste_head(body, face(d, expr), d, dx, dy)
    layers = []
    extras = [EXTRAS[e] for e in look.get('extras', []) if e in EXTRAS]
    hats = [layer(s, d) for s, kind in extras if kind == 'hat']
    for s, kind in extras:
        if kind == 'face':
            lay = layer(s, d)
            name = [k for k, v in EXTRAS.items() if v[0] == s][0]
            layers.append((lay, 'hair' if name in HAIR_COLOURED else 'fixed'))
    hs = HAIRSTYLES.get(look.get('hairstyle'))
    if hs:
        hair = layer(hs, d)
        for hat in hats:
            hair = squash_under_hat(hair, hat, d, tuck=look.get('hairstyle') in TUCK_UNDER_HATS)
        layers.append((hair, 'hair'))
        q = img.load()
        for x, y in erased(hs, d):
            if 0 <= x + dx < img.width and 0 <= y + dy < img.height:
                q[x + dx, y + dy] = CLEAR
    for hat in hats:
        layers.append((hat, 'fixed'))
    for lay, _ in layers:
        blit(img, lay, dx, dy)
    return img, (dx, dy), layers


RAMP_STEP = 18   # people's shading is softer than a prop's: shades this far apart move one colour


def colour_fns(look):
    """Recolour functions per class for this look: each class onto its ramp."""
    outfit = look.get('outfit', 'jumper')
    bases = outfit_bases(outfit)
    fns = {}
    for k in ('skin', 'top', 'bottom'):
        if k in bases:
            fns[k] = pal.ramp_fn(bases[k], look[k], RAMP_STEP)
    hs = HAIRSTYLES.get(look.get('hairstyle'))
    beard = 'beard' in look.get('extras', []) and os.path.isdir(os.path.join(SRC, EXTRAS['beard'][0]))
    src = hs or (EXTRAS['beard'][0] if beard else None)
    if src:
        fns['hair'] = hair_fn(src, look['hair'])
    skin_cols, skin_base = look['skin']
    names = {pal.c(n)[:3]: n for n in list(pal.NAMES) + list(pal.PEOPLE_ONLY)}
    blush = pal.c(BLUSH_ON.get(names.get(skin_cols[skin_base][:3]), 'pink'))
    fns['blush'] = lambda c: blush
    return fns


def finish(img, d, offset, layers, fns):
    """Recolour each class onto its ramp, and everything else onto the palette."""
    return pal.snap(rc.recolour(img, classify(img, d, offset, layers), fns), people=True)


def place(imgs):
    """Frames of one animation onto FW x FH canvases: cropped together (so the
    motion between frames survives), centred, feet on the bottom row."""
    box = None
    for im in imgs:
        b = im.getbbox()
        box = b if box is None else (min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3]))
    w, h = box[2] - box[0], box[3] - box[1]
    if w > FW or h > FH:
        raise ValueError(f'a {w}x{h} figure does not fit the {FW}x{FH} sprite canvas')
    out = []
    for im in imgs:
        c = Image.new('RGBA', (FW, FH), CLEAR)
        c.alpha_composite(im.crop(box), ((FW - w) // 2, FH - h))
        out.append(c)
    return out


def strip(imgs):
    out = Image.new('RGBA', (imgs[0].width * len(imgs), imgs[0].height), CLEAR)
    for i, im in enumerate(imgs):
        out.alpha_composite(im, (i * im.width, 0))
    return out


SEAT_CUT = 22   # the last row of the standing front view kept when seated: the belt, hands at the sides


@functools.lru_cache(maxsize=None)
def seated_body(state):
    """Sitting cross-legged on the ground, seen from the front, as the original
    game drew it: the standing front view down to the belt, sat on a short
    band of crossed legs in the trousers' (or skirt's) colour, with the feet
    poking out at each side and the hands resting on the knees. PixelLab's
    sitting poses read as crouching at this size, and this works for every
    outfit, since all of them share the base's skeleton."""
    rot = load(state, 'rotations', 'south.png')
    p = rot.load()
    W, H = rot.size
    out = Image.new('RGBA', rot.size, CLEAR)
    q = out.load()
    for y in range(SEAT_CUT + 1):
        for x in range(W):
            q[x, y] = p[x, y]

    def common(rows, x0=0, x1=W):
        cnt = {}
        for y in rows:
            for x in range(x0, x1):
                c = p[x, y]
                if c[3] and rc.hsv(c)[2] >= 0.18:
                    cnt[c] = cnt.get(c, 0) + 1
        return sorted(cnt, key=lambda c: -cnt[c])
    xs = [x for x in range(W) if any(p[x, y][3] for y in range(SEAT_CUT - 4, SEAT_CUT + 1))]
    x0, x1 = min(xs), max(xs)                  # the arms' outline on each side
    hips = common(range(SEAT_CUT + 1, SEAT_CUT + 3), x0 + 3, x1 - 2)
    lit = hips[0]
    dark = min(hips[:3], key=rc.lightness)
    feet = max(y for y in range(H) if any(p[x, y][3] for x in range(W)))
    shoes = common(range(feet - 2, feet + 1))
    shoe = shoes[0] if shoes else OUTLINE
    top, mid = SEAT_CUT + 1, (x0 + x1) // 2
    for y in range(top, top + 4):
        for x in range(x0, x1 + 1):
            if (x in (x0, x1) and y == top + 3):
                continue                       # rounded corners
            if x in (x0, x1) or y == top + 3:
                q[x, y] = OUTLINE
            elif x in (x0 + 1, x1 - 1) and y >= top + 1:
                q[x, y] = shoe                 # the feet
            elif y == top + 2 or (y == top and x in (mid, mid + 1)):
                q[x, y] = dark                 # shade under the knees, and where the legs cross
            else:
                q[x, y] = lit
    return out


def sprites(look, prefix):
    """Every sprite for one person: name -> (strip image, frame count)."""
    look = {**DEFAULT_LOOK, **look}
    state = OUTFITS[look['outfit']]
    fns = colour_fns(look)
    out = {}

    def make(d, bodies, expr='neutral'):
        res = []
        for b in bodies:
            img, off, layers = compose(b, d, look, expr)
            res.append(finish(img, d, off, layers, fns))
        return res

    walk = {d: place(make(d, frames(state, 'walk', d))) for d in DIRS}
    out[prefix + '_walk_down'] = (strip(walk['south']), 4)
    out[prefix + '_walk_up'] = (strip(walk['north']), 4)
    out[prefix + '_walk_right'] = (strip(walk['east']), 4)
    out[prefix + '_walk_left'] = (strip([f.transpose(Image.FLIP_LEFT_RIGHT) for f in walk['east']]), 4)
    seated = seated_body(state)
    sit = place(make('south', [seated]) + make('south', [seated], 'blink'))
    out[prefix + '_sit'] = (strip([sit[0], sit[0], sit[0], sit[1]]), 4)
    # lying on a mat or a bed, seen from above: the standing front view, eyes shut
    rot = load(state, 'rotations', 'south.png')
    out[prefix + '_lying'] = (strip(place(make('south', [rot], 'happy'))), 1)
    return out


def sleeping_head(look):
    """The head and hair as they lie on a pillow (eyes shut), cropped, for the bed."""
    look = {**DEFAULT_LOOK, **look}
    look = {**look, 'extras': [e for e in look.get('extras', []) if EXTRAS.get(e, ('', ''))[1] != 'hat']}
    rot = load(OUTFITS[look['outfit']], 'rotations', 'south.png')
    img, off, layers = compose(rot, 'south', look, 'happy')
    img = finish(img, 'south', off, layers, colour_fns(look))
    # keep the head and hair down to the chin
    hb = head('south').getbbox()
    cut = Image.new('RGBA', img.size, CLEAR)
    cut.alpha_composite(img.crop((0, 0, img.width, CHIN['south'] + off[1] + 1)), (0, 0))
    return cut.crop(cut.getbbox())


def contact_sheet(path, scale=4):
    """Every hairstyle on every outfit (front view), to catch clashes."""
    outfits, hairs = available(OUTFITS), available(HAIRSTYLES)
    cell = Image.new('RGBA', (FW * len(hairs), FH * len(outfits)), pal.c('green'))
    for r, o in enumerate(outfits):
        for c, h in enumerate(hairs):
            spr = sprites({'outfit': o, 'hairstyle': h, 'hair': pal.ramp(['rose', 'plum', 'ink'], 1),
                           'top': pal.ramp(['pink', 'red', 'plum', 'ink'], 1)}, 'x')
            cell.alpha_composite(spr['x_walk_down'][0].crop((0, 0, FW, FH)), (c * FW, r * FH))
    cell.resize((cell.width * scale, cell.height * scale), Image.NEAREST).save(path)
