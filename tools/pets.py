"""Pets: the animal that wakes the hero and leads the way.

Each kind of pet is a PixelLab character (art-src/pixellab/<kind>/) drawn in
one coat and animated walking (front, back, side), sitting and curling up
asleep. A gift's coat is a recolour: each pixel is sorted into the main coat,
the patches (ears, chest, paws) or something that keeps its colour (eyes,
nose, tongue, outline), and each class moves to the buyer's colour.

Sprites, all on a PW x PH canvas with the feet on the bottom row:
    pet_walk_down / _up / _right / _left   4 frames
    pet_stand_down / _up / _right / _left  1 frame: standing still (the
                                           character's own rotations), so a
                                           pet that stops isn't frozen mid-step
    pet_sit                                sitting, mouth shut, then open: the
                                           dog pants, the cat gives a little mew
    pet_lying                              1 frame: curled up asleep

The open mouth comes from a PixelLab animation that starts from the seated
frame (dog 'pant', cat 'meow'), but only its mouth is used (MOUTH), pasted
onto the seated frame: PixelLab redraws the whole animal on every frame, and
the head drifts a few pixels, so the rest would wobble.
"""
import functools
import os
from PIL import Image

import recolour as rc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'art-src', 'pixellab')
CLEAR = (0, 0, 0, 0)
PW, PH = 48, 48


def dog_class(c):
    """The spaniel is white with orange-brown ears and patches."""
    h, s, v = rc.hsv(c)
    if v < 0.2:
        return 'outline'
    if s < 0.4 and v > 0.45:
        return 'coat'               # white fur, its cool shadows and warm creamy ones
    if 8 <= h < 50 and s >= 0.4:
        return 'patch'
    if (h >= 330 or h < 8) and s > 0.3 and v > 0.6:
        return 'fixed'              # tongue
    return 'fixed'


def cat_class(c):
    """The cat is a ginger tabby with a white chest and paws, green eyes, pink nose."""
    h, s, v = rc.hsv(c)
    if v < 0.2:
        return 'outline'
    if 12 <= h < 50 and s >= 0.3:
        return 'coat'               # orange fur and its darker stripes
    if s < 0.22 and v > 0.5:
        return 'patch'              # white chest, paws and tail tip
    return 'fixed'                  # green eyes, pink nose and ears


# mouth: the open mouth (see the docstring): which animation and frame it's
# in, how far that frame's head sits above the seated one, and the box
# (x0, y0, x1, y1, inclusive, on the seated frame) that's pasted. shut: how
# many frames the mouth stays shut before it opens for one (at the game's
# 2.5 frames a second the dog pants; the cat mews now and then).
KINDS = {
    'dog': {'folder': 'dog', 'classify': dog_class,
            'mouth': {'anim': 'pant', 'frame': 2, 'drift': 3, 'box': (25, 31, 34, 35)}, 'shut': 1},
    'cat': {'folder': 'cat', 'classify': cat_class,
            'mouth': {'anim': 'meow', 'frame': 2, 'drift': 3, 'box': (26, 34, 33, 36)}, 'shut': 5},
}


def available():
    return [k for k, v in KINDS.items() if os.path.isdir(os.path.join(SRC, v['folder']))]


@functools.lru_cache(maxsize=None)
def load(*parts):
    return Image.open(os.path.join(SRC, *parts)).convert('RGBA')


def frames(kind, anim, d):
    folder = os.path.join(SRC, KINDS[kind]['folder'], 'Idle', 'animations', anim, d)
    return [load(KINDS[kind]['folder'], 'Idle', 'animations', anim, d, f) for f in sorted(os.listdir(folder))]


def classify(img, kind):
    """Class per pixel; a light pixel boxed in by dark ones is an eye's glint, not fur."""
    fn = KINDS[kind]['classify']
    p = img.load()
    W, H = img.size
    out = {}
    for y in range(H):
        for x in range(W):
            c = p[x, y]
            if not c[3]:
                continue
            k = fn(c)
            if k in ('coat', 'patch'):
                dark = 0
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    xx, yy = x + dx, y + dy
                    if 0 <= xx < W and 0 <= yy < H and p[xx, yy][3] and rc.hsv(p[xx, yy])[2] < 0.25:
                        dark += 1
                if dark >= 3:
                    k = 'fixed'
            out[(x, y)] = k
    return out


@functools.lru_cache(maxsize=None)
def bases(kind):
    """Each class's main colour, from the walk frames."""
    counts = {}
    for d in ('south', 'east', 'north'):
        for f in frames(kind, 'walk', d):
            p = f.load()
            for (x, y), k in classify(f, kind).items():
                counts.setdefault(k, {})
                counts[k][p[x, y][:3] + (255,)] = counts[k].get(p[x, y][:3] + (255,), 0) + 1
    return {k: rc.most_common(v) for k, v in counts.items()}


def colour_fns(kind, coat):
    """coat = (main colour, patch colour) as RGBA, or None to keep the drawn coat."""
    if coat is None:
        return {}
    b = bases(kind)
    return {'coat': rc.transfer(b['coat'], coat[0]), 'patch': rc.transfer(b['patch'], coat[1])}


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
    """The seated frame with the open mouth pasted in (see MOUTH in KINDS)."""
    m = KINDS[kind]['mouth']
    src = frames(kind, m['anim'], 'south')[m['frame']]
    out = seated.copy()
    x0, y0, x1, y1 = m['box']
    out.alpha_composite(src.crop((x0, y0 - m['drift'], x1 + 1, y1 + 1 - m['drift'])), (x0, y0))
    return out


def strip(imgs):
    out = Image.new('RGBA', (imgs[0].width * len(imgs), imgs[0].height), CLEAR)
    for i, im in enumerate(imgs):
        out.alpha_composite(im, (i * im.width, 0))
    return out


def sprites(kind='dog', coat=None):
    """name -> (strip, frame count) for a pet of this kind and coat."""
    fns = colour_fns(kind, coat)
    paint = lambda img: rc.recolour(img, classify(img, kind), fns) if fns else img
    out = {}
    raw = {d: [paint(f) for f in frames(kind, 'walk', d)] for d in ('south', 'north', 'east')}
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
