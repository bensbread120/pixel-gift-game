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
  5. new colours: skin, hair, top and trousers each move to the buyer's
     colour, keeping PixelLab's shading (see recolour.py).

Adding a hairstyle or an extra is one PixelLab state of the base (no poses
needed); an outfit is a state plus its poses. See art-src/pixellab/sources.json.
Outfits are drawn green on top and blue below, hair medium brown, so their
colours can be told apart; everything else keeps its colour.
"""
import functools
import os
from PIL import Image

import recolour as rc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'art-src', 'pixellab', 'people')
CLEAR = (0, 0, 0, 0)
OUTLINE = (0, 0, 0, 255)
DIRS = ('south', 'east', 'north')
CHIN = {'south': 25, 'east': 25, 'north': 24}   # last head row in the base's rotations
SCALP = {'south': 14, 'east': 14, 'north': 25}  # rows above this are scalp (the brows start at 14)

# Every sprite a person gets is drawn on this canvas, feet on the bottom row.
FW, FH = 48, 56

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
    """The entries of OUTFITS/HAIRSTYLES/EXTRAS whose art is in art-src."""
    out = []
    for name, v in table.items():
        folder = v[0] if isinstance(v, tuple) else v
        if folder is None or os.path.isdir(os.path.join(SRC, folder)):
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


# Face pixels on the front head (base rotation coordinates): the eyes, brows
# and mouth, for drawing expressions.
EYES_S = ((18, 22), (29, 33))   # x ranges of the two eyes
EYE_ROWS_S = range(15, 21)


def face(d, expr):
    """The head with an expression: neutral, blink, happy or surprised."""
    h = head(d).copy()
    if expr == 'neutral' or d != 'south':
        return h
    q = h.load()
    skin = q[25, 12]
    if expr in ('blink', 'happy'):
        for x0, x1 in EYES_S:
            for y in EYE_ROWS_S:
                for x in range(x0, x1 + 1):
                    q[x, y] = skin
            if expr == 'blink':
                for x in range(x0, x1 + 1):
                    q[x, 18] = OUTLINE
            else:   # eyes closed in a happy curve: ^ ^
                for x in range(x0 + 1, x1):
                    q[x, 17] = OUTLINE
                q[x0, 18] = OUTLINE
                q[x1, 18] = OUTLINE
    if expr == 'surprised':
        mouth = q[24, 23]
        for y in (22, 23):
            for x in range(23, 29):
                q[x, y] = skin
        for x, y in ((25, 22), (26, 22), (24, 23), (27, 23), (25, 24), (26, 24)):
            q[x, y] = mouth
        q[25, 23] = q[26, 23] = (150, 60, 70, 255)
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
    return frozenset((x, y) for y in range(CHIN[d] + 1) for x in range(52)
                     if base[x, y][3] and not st[x, y][3])


def squash_under_hat(hair, hat, d, tuck=False):
    """Hair under a hat: drop the hair that would poke out above its brim, and
    keep the rest close to the head (within 4 px of the bald head's outline
    beside it). Big hair (`tuck`, an afro) goes right under the hat: only what
    lies over the head stays, so it doesn't stick out like wings."""
    hb = hat.getbbox()
    if not hb:
        return hair
    hp, q = hat.load(), hair.copy()
    qq = q.load()
    brim = hb[3] - 1
    for y in range(0, brim):
        for x in range(hair.width):
            if qq[x, y][3] and not hp[x, y][3]:
                qq[x, y] = CLEAR
    hd = head(d).load()
    margin = 1 if tuck else 4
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
    if (h < 50 or h > 330) and v > 0.6 and s < 0.65:
        return 'skin'
    return 'fixed'              # shoes, belts and the like keep their colour


def head_class(c, x, y, d):
    """A head pixel's class: skin, blush, brow (follows the hair) or fixed (eyes, mouth)."""
    if not c[3]:
        return None
    h, s, v = rc.hsv(c)
    if v < 0.18:
        return 'outline'
    if s < 0.1 and v > 0.8:
        return 'skin'           # the shine on the bald head
    if d in ('south', 'east') and y in (14, 15) and (h < 20 or h > 330) and v < 0.6:
        return 'brow'
    if d in ('south', 'east') and 18 <= y <= 23 and (h < 15 or h > 345) and s >= 0.45 and v >= 0.8:
        return 'blush'
    if (h < 50 or h > 330) and v > 0.55:
        return 'skin'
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
            if k is None and 0 <= lx < 52 and 0 <= ly <= CHIN[d] and hp[lx, ly][3]:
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


@functools.lru_cache(maxsize=None)
def hair_base(state):
    counts = {}
    for d in DIRS:
        lay = layer(state, d)
        for c in lay.getdata():
            if c[3] and rc.hsv(c)[2] >= 0.18:
                counts[c] = counts.get(c, 0) + 1
    return rc.most_common(counts) if counts else None


# ---------------------------------------------------------------------------
# a whole person
# ---------------------------------------------------------------------------
DEFAULT_LOOK = {'skin': 'fcd6bc', 'hair': 'c49a58', 'top': '3f86de', 'bottom': '4c5274',
                'hairstyle': 'short', 'outfit': 'jumper', 'extras': []}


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


def colour_fns(look):
    """recolour functions per class for this look."""
    outfit = look.get('outfit', 'jumper')
    bases = outfit_bases(outfit)
    fns = {}
    for k, key in (('skin', 'skin'), ('top', 'top'), ('bottom', 'bottom')):
        if k in bases:
            fns[k] = rc.transfer(bases[k], rc.hexc(look[key]))
    hs = HAIRSTYLES.get(look.get('hairstyle'))
    hb = hair_base(hs) if hs else None
    beard = 'beard' in look.get('extras', []) and os.path.isdir(os.path.join(SRC, EXTRAS['beard'][0]))
    if not hb and beard:
        hb = hair_base(EXTRAS['beard'][0])
    hair_to = rc.hexc(look['hair'])
    if hb:
        fns['hair'] = rc.transfer(hb, hair_to)
    if 'brow' in bases:
        # brows follow the hair: a dark shade of it
        fns['brow'] = rc.transfer(bases['brow'], rc.mix(hair_to, (40, 24, 30, 255), 0.45))
    skin = rc.hexc(look['skin'])
    blush = rc.mix(skin, rc.hexc('ee5a6e'), 0.32 if rc.lightness(skin) > 65 else 0.22)
    fns['blush'] = lambda c: blush
    return fns


def finish(img, d, offset, layers, fns):
    return rc.recolour(img, classify(img, d, offset, layers), fns)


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
    seated = frames(state, 'sit', 'south')[-1]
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
    cell = Image.new('RGBA', (FW * len(hairs), FH * len(outfits)), (143, 211, 90, 255))
    for r, o in enumerate(outfits):
        for c, h in enumerate(hairs):
            spr = sprites({'outfit': o, 'hairstyle': h, 'hair': '6e4630', 'top': 'd9534f'}, 'x')
            cell.alpha_composite(spr['x_walk_down'][0].crop((0, 0, FW, FH)), (c * FW, r * FH))
    cell.resize((cell.width * scale, cell.height * scale), Image.NEAREST).save(path)
