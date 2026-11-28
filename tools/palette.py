"""The game's palette: every pixel of every gift is one of these 17 colours.

The palette is art-src/palette.png (one swatch per colour). Art comes from
PixelLab in its own colours and is put on the palette here, two ways:

  snap(img)        every pixel to the nearest palette colour (in Lab, so
                   it's the nearest to the eye); for props, tiles, outlines,
                   eyes, anything that keeps its colour.
  ramp_fn(...)     a class of pixels (a person's hair, top, skin; a pet's
                   coat) onto a RAMP: a few palette colours from light to
                   dark. The class's most common colour lands on the ramp's
                   base and every other shade steps along the ramp by how
                   much lighter or darker it was, so the art keeps its own
                   shading in any colour a buyer picks.

A buyer's colour choice is a ramp (see looks.py). The palette has no neutral
grey, so grey hair is cream with mint shading (silver-white). People alone
may also use PEOPLE_ONLY (one more brown, for skin); everything else keeps
strictly to the 17.
"""
import functools
import os
from PIL import Image

import recolour as rc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PALETTE_PNG = os.path.join(ROOT, 'art-src', 'palette.png')


@functools.lru_cache(maxsize=None)
def colours():
    """The palette as RGBA tuples, in the order of palette.png."""
    im = Image.open(PALETTE_PNG).convert('RGB')
    out = []
    for c in im.getdata():
        if c + (255,) not in out:
            out.append(c + (255,))
    return tuple(out)


# Names for the palette's colours, so ramps and drawn art read as words.
NAMES = {
    'cream': 'fff4e0', 'mint': '8fcccb', 'teal': '449489', 'deep_teal': '285763',
    'navy': '2f2b5c', 'indigo': '4b3b9c', 'blue': '457cd6', 'gold': 'f2b63d',
    'orange': 'd46e33', 'pink': 'e34262', 'red': '94353d', 'plum': '57253b',
    'rose': '9c656c', 'sand': 'd1b48c', 'lime': 'b4ba47', 'green': '6d8c32',
    'ink': '2c1b2e',
}


# Colours only people may use, on top of the palette (decided Nov 28): the
# palette alone has a plum for the deepest skin, on which dark eyes vanish.
PEOPLE_ONLY = {'umber': '7d4a40'}


def c(name):
    """A palette colour (or a people-only colour) by name, as RGBA."""
    return rc.hexc(NAMES[name] if name in NAMES else PEOPLE_ONLY[name])


@functools.lru_cache(maxsize=None)
def people_colours():
    """What people's sprites may use: the palette plus PEOPLE_ONLY."""
    return colours() + tuple(rc.hexc(h) for h in PEOPLE_ONLY.values())


def check_names():
    have = {x[:3] for x in colours()}
    for name, h in NAMES.items():
        if rc.hexc(h)[:3] not in have:
            raise SystemExit(f'palette.py: {name} #{h} is not in {PALETTE_PNG}')


INK = c('ink')         # outlines and the darkest dark
CREAM = c('cream')     # the lightest light

# One step darker / lighter within a colour's family, for shadows and
# highlights drawn in code (a see-through shadow would mix new colours).
_DARKER = {
    'cream': 'sand', 'sand': 'rose', 'rose': 'plum', 'plum': 'ink',
    'mint': 'teal', 'teal': 'deep_teal', 'deep_teal': 'navy', 'navy': 'ink',
    'lime': 'green', 'green': 'deep_teal', 'gold': 'orange', 'orange': 'red',
    'pink': 'red', 'red': 'plum', 'blue': 'indigo', 'indigo': 'navy', 'ink': 'ink',
}
_LIGHTER = {
    'sand': 'cream', 'rose': 'sand', 'plum': 'rose', 'ink': 'plum',
    'teal': 'mint', 'deep_teal': 'teal', 'navy': 'indigo', 'mint': 'cream',
    'green': 'lime', 'lime': 'cream', 'orange': 'gold', 'gold': 'cream',
    'red': 'pink', 'pink': 'gold', 'indigo': 'blue', 'blue': 'mint', 'cream': 'cream',
}


def _by_rgb(table):
    return {rc.hexc(NAMES[a])[:3]: rc.hexc(NAMES[b]) for a, b in table.items()}


_DARK_RGB, _LIGHT_RGB = None, None


def darker(col):
    """The palette colour one step darker than col (snapped to the palette first)."""
    global _DARK_RGB
    if _DARK_RGB is None:
        _DARK_RGB = _by_rgb(_DARKER)
    return _DARK_RGB[nearest(col[:3])[:3]]


def lighter(col):
    global _LIGHT_RGB
    if _LIGHT_RGB is None:
        _LIGHT_RGB = _by_rgb(_LIGHTER)
    return _LIGHT_RGB[nearest(col[:3])[:3]]


@functools.lru_cache(maxsize=None)
def _labs(people=False):
    return tuple(rc.to_lab(p) for p in (people_colours() if people else colours()))


@functools.lru_cache(maxsize=65536)
def nearest(rgb, people=False):
    """The palette colour nearest to rgb (an (r, g, b) tuple), by Lab distance.
    people=True also allows the people-only colours."""
    L = rc.to_lab(rgb)
    labs = _labs(people)
    i = min(range(len(labs)), key=lambda k: (L[0] - labs[k][0]) ** 2 + (L[1] - labs[k][1]) ** 2 + (L[2] - labs[k][2]) ** 2)
    return (people_colours() if people else colours())[i]


def snap(img, alpha_cut=128, people=False):
    """Every pixel onto the palette (people=True: plus the people-only
    colours). Half-transparent pixels become fully opaque or clear (the
    palette has no see-through colours)."""
    out = img.convert('RGBA').copy()
    p = out.load()
    for y in range(out.height):
        for x in range(out.width):
            q = p[x, y]
            if q[3] < alpha_cut:
                p[x, y] = (0, 0, 0, 0)
            else:
                p[x, y] = nearest(q[:3], people)
    return out


def on_palette(img, people=False):
    """True when every visible pixel is a palette colour (for checks)."""
    pal = {x[:3] for x in (people_colours() if people else colours())}
    return all(q[3] == 0 or (q[3] == 255 and q[:3] in pal) for q in img.convert('RGBA').getdata())


# --- ramps -----------------------------------------------------------------
# A ramp is (colour names from light to dark, index of the base colour).
STEP = 14   # Lab lightness per ramp step: shades this much apart move one colour along


def ramp(names, base):
    return (tuple(c(n) for n in names), base)


def ramp_fn(src_base, rmp, step=STEP):
    """A function taking any colour of a class whose main colour is src_base
    onto the ramp: src_base -> the ramp's base, lighter shades towards the
    ramp's light end, darker ones towards its dark end."""
    cols, base = rmp
    Lb = rc.lightness(src_base)
    cache = {}

    def f(col):
        key = col[:3]
        if key not in cache:
            k = round((rc.lightness(col) - Lb) / step)
            cache[key] = cols[max(0, min(len(cols) - 1, base - k))]
        return cache[key]
    return f


check_names()
