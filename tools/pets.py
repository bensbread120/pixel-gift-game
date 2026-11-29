"""Pets: the animal that wakes the hero and leads the way.

Each kind of pet is a PixelLab character (art-src/pixellab/<kind>/) drawn in
one coat, in the palette, and animated walking (front, back, side), sitting
and curling up asleep. A gift's coat is a recolour: the palette colours of
the main coat and of the patches (ears, chest, paws) are each a little ramp
(COAT in KINDS), and each moves step for step onto the buyer's ramp
(looks.py); everything else (eyes, nose, collar, outline) keeps its colour.
Everything is at art scale (16 px to a tile); make_art.py doubles it.

Sprites, all on a PW x PH canvas with the feet on the bottom row:
    pet_walk_down / _up / _right / _left   4 frames
    pet_stand_down / _up / _right / _left  1 frame: standing still (the
                                           character's own rotations), so a
                                           pet that stops isn't frozen mid-step
    pet_sit                                sitting, mouth shut, then open: the
                                           dog pants, the cat gives a little mew
    pet_lying                              1 frame: curled up asleep

The open mouth is drawn onto the seated frame here (a few pixels at this
size: MOUTH in KINDS), so nothing else in the frame moves.
"""
import functools
import os
from PIL import Image

import palette as pal
import recolour as rc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'art-src', 'pixellab')
CLEAR = (0, 0, 0, 0)
PW, PH = 30, 24


# mouth: the open mouth, as pixels drawn on the last seated frame (its own
# coordinates): the dog's mouth opens with its tongue out, the cat's opens a
# little. shut: how many frames the mouth stays shut before it opens for one
# (at the game's 2.5 frames a second the dog pants; the cat mews now and then).
# scrub: palette colours painted over with fur (see scrub()).
# steps: a walk put together from chosen frames, by direction: (animation,
# frame, mirrored) per step. Walking towards the camera, PixelLab's dog
# spread its ears like wings on two of its four steps (in both tries), so it
# walks on the two good steps of the gentler one and their mirror images.
# coat: each class's palette colours from light to dark, and its main one.
KINDS = {
    # a white spaniel with orange-brown ears and patches
    'dog': {'folder': 'dog',
            'coat': {'coat': (['cream', 'sand', 'rose'], 'cream'),
                     'patch': (['gold', 'orange', 'red', 'plum'], 'orange')},
            'mouth': {(15, 19): 'ink', (15, 20): 'pink', (15, 21): 'pink'}, 'shut': 1,
            'scrub': ['teal', 'deep_teal'],
            'steps': {'south': [('walk_s', 1, False), ('walk_s', 2, False), ('walk_s', 1, True), ('walk_s', 2, True)]}},
    # a ginger tabby with a white chest and paws
    'cat': {'folder': 'cat',
            'coat': {'coat': (['gold', 'orange', 'red', 'plum'], 'orange'),
                     'patch': (['cream', 'sand', 'rose'], 'cream')},
            'mouth': {(15, 16): 'ink', (16, 16): 'pink'}, 'shut': 5},
}


def available():
    return [k for k, v in KINDS.items() if os.path.isdir(os.path.join(SRC, v['folder']))]


@functools.lru_cache(maxsize=None)
def load(*parts):
    return Image.open(os.path.join(SRC, *parts)).convert('RGBA')


def frames(kind, anim, d):
    folder = os.path.join(SRC, KINDS[kind]['folder'], 'Idle', 'animations', anim, d)
    return [load(KINDS[kind]['folder'], 'Idle', 'animations', anim, d, f) for f in sorted(os.listdir(folder))]


@functools.lru_cache(maxsize=None)
def _coat_steps(kind):
    """rgb -> (class, steps from its main colour) for each coat colour of a kind."""
    out = {}
    for cls, (names, main) in KINDS[kind]['coat'].items():
        for i, n in enumerate(names):
            out[pal.c(n)[:3]] = (cls, i - names.index(main))
    return out


def classify(img, kind):
    """Class per pixel: coat, patch, or None (keeps its colour). A light pixel
    boxed in by dark ones is an eye's glint, not fur."""
    steps = _coat_steps(kind)
    p = img.load()
    W, H = img.size
    out = {}
    for y in range(H):
        for x in range(W):
            c = p[x, y]
            if not c[3] or c[:3] not in steps:
                continue
            dark = 0
            _, sat, v = rc.hsv(c)
            if sat < 0.3 and v > 0.8:   # only a light pixel can be a glint
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    xx, yy = x + dx, y + dy
                    if 0 <= xx < W and 0 <= yy < H and p[xx, yy][3] and rc.hsv(p[xx, yy])[2] < 0.25:
                        dark += 1
            if dark < 3:
                out[(x, y)] = steps[c[:3]][0]
    return out


# Palette colours painted over with the fur around them: PixelLab gave the
# dog a teal collar, which from behind (walking away, as it mostly is) reads
# as a blue line across its head, and a teal glint on its crown.


def scrub(img, kind):
    names = KINDS[kind].get('scrub')
    bb = img.getbbox()
    if not names or not bb:
        return img
    bad = {pal.c(n)[:3] for n in names}
    fur = set(_coat_steps(kind))
    out = img.copy()
    p = out.load()
    W, H = out.size
    todo = [(x, y) for y in range(bb[1], bb[3]) for x in range(bb[0], bb[2])
            if p[x, y][3] and p[x, y][:3] in bad]
    for _ in range(6):   # from the edge of each patch inwards
        left = []
        for x, y in todo:
            cnt = {}
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                if 0 <= x + dx < W and 0 <= y + dy < H:
                    c = p[x + dx, y + dy]
                    if c[3] and c[:3] in fur:
                        cnt[c] = cnt.get(c, 0) + 1
            if cnt:
                p[x, y] = max(cnt, key=cnt.get)
            else:
                left.append((x, y))
        todo = left
    return out


def colour_fns(kind, coat):
    """coat = (coat ramp, patch ramp) from looks.py, or None to keep the drawn
    coat. Each coat colour moves as many steps along the buyer's ramp as it
    was from its class's main colour."""
    if coat is None:
        return {}
    steps = _coat_steps(kind)
    ramps = {'coat': coat[0], 'patch': coat[1]}

    def fn(col):
        cls, k = steps[col[:3]]
        cols, base = ramps[cls]
        return cols[max(0, min(len(cols) - 1, base + k))]
    return {'coat': fn, 'patch': fn}


def place(imgs, w=PW, h=PH):
    box = None
    for im in imgs:
        b = im.getbbox()
        box = b if box is None else (min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3]))
    bw, bh = box[2] - box[0], box[3] - box[1]
    if bw > w or bh > h:
        raise ValueError(f'a {bw}x{bh} pet does not fit the {w}x{h} canvas')
    out = []
    for im in imgs:
        c = Image.new('RGBA', (w, h), CLEAR)
        c.alpha_composite(im.crop(box), ((w - bw) // 2, h - bh))
        out.append(c)
    return out


def place_like(img, group, w=PW, h=PH):
    """img placed across as place(group) places those frames (img is on the
    same canvas as theirs), so switching between them doesn't jump sideways,
    with its own feet on the bottom row."""
    box = group[0].getbbox()
    for im in group[1:]:
        b = im.getbbox()
        box = (min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3]))
    shift = (w - (box[2] - box[0])) // 2 - box[0]
    b = img.getbbox()
    c = Image.new('RGBA', (w, h), CLEAR)
    c.alpha_composite(img.crop(b), (b[0] + shift, h - (b[3] - b[1])))
    return c


def standing(kind, d, canvas):
    """The character's rotation for direction d, centred on an animation's
    (bigger) canvas, as PixelLab centres both."""
    rot = load(KINDS[kind]['folder'], 'Idle', 'rotations', d + '.png')
    c = Image.new('RGBA', canvas, CLEAR)
    c.alpha_composite(rot, ((canvas[0] - rot.width) // 2, (canvas[1] - rot.height) // 2))
    return c


def open_mouth(kind, seated):
    """The seated frame with its mouth open (MOUTH in KINDS)."""
    out = seated.copy()
    p = out.load()
    for (x, y), colour in KINDS[kind]['mouth'].items():
        p[x, y] = pal.c(colour)
    return out


def walk_frames(kind, d):
    """The walk in direction d: PixelLab's, or the steps chosen in KINDS."""
    steps = KINDS[kind].get('steps', {}).get(d)
    if not steps:
        return frames(kind, 'walk', d)
    return [frames(kind, anim, d)[i].transpose(Image.FLIP_LEFT_RIGHT) if flip else frames(kind, anim, d)[i]
            for anim, i, flip in steps]


def strip(imgs):
    out = Image.new('RGBA', (imgs[0].width * len(imgs), imgs[0].height), CLEAR)
    for i, im in enumerate(imgs):
        out.alpha_composite(im, (i * im.width, 0))
    return out


def sprites(kind='dog', coat=None):
    """name -> (strip, frame count) for a pet of this kind and coat."""
    fns = colour_fns(kind, coat)
    def paint(img):
        img = scrub(img, kind)
        return pal.snap(rc.recolour(img, classify(img, kind), fns) if fns else img)
    out = {}
    raw = {d: [paint(f) for f in walk_frames(kind, d)] for d in ('south', 'north', 'east')}
    walk = {d: place(fs) for d, fs in raw.items()}
    stand = {d: place_like(paint(standing(kind, d, fs[0].size)), fs) for d, fs in raw.items()}
    for d, name in (('south', 'down'), ('north', 'up'), ('east', 'right')):
        out[f'pet_walk_{name}'] = (strip(walk[d]), 4)
        out[f'pet_stand_{name}'] = (stand[d], 1)
    out['pet_walk_left'] = (strip([f.transpose(Image.FLIP_LEFT_RIGHT) for f in walk['east']]), 4)
    out['pet_stand_left'] = (stand['east'].transpose(Image.FLIP_LEFT_RIGHT), 1)
    sit = frames(kind, 'sit', 'south')[-1]
    seated, mouth = place([paint(sit), paint(open_mouth(kind, sit))])
    shut = KINDS[kind]['shut']
    out['pet_sit'] = (strip([seated] * shut + [mouth]), shut + 1)
    out['pet_lying'] = (strip(place([paint(frames(kind, 'sleep', 'south')[-1])])), 1)
    return out
