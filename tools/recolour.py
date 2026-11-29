"""Recolouring drawn art for each gift: skin, hair, clothes and coats.

PixelLab draws every part in its own colours (hair brown, tops green,
trousers blue, a dog white and orange). To give a gift its buyer's colours,
each pixel is sorted into a class (skin, hair, top...) and every colour of
that class moves to the new colour in LCh space: the class's most common
colour lands exactly on the new colour, and every other shade keeps its
offset from it in lightness, chroma and hue. So the art keeps its own
shading and hue shifts (cool shadows, warm highlights) in any colour, with
the contrast eased near black and white so dark shades don't vanish into
the outline.
"""
import colorsys
import math


def hexc(s):
    s = s.lstrip('#')
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16), 255)


def mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3)) + (255,)


def hsv(c):
    h, s, v = colorsys.rgb_to_hsv(c[0] / 255, c[1] / 255, c[2] / 255)
    return h * 360, s, v


def dist(a, b):
    return max(abs(a[i] - b[i]) for i in range(3))


# --- CIE Lab / LCh -----------------------------------------------------------
def _lin(c):
    c /= 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _srgb(c):
    c = 12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1 / 2.4)) - 0.055
    return max(0, min(255, round(c * 255)))


def to_lab(c):
    r, g, b = (_lin(v) for v in c[:3])
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883
    f = lambda t: t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def from_lab(L, a, b):
    fy = (L + 16) / 116
    fx, fz = fy + a / 500, fy - b / 200
    inv = lambda t: t ** 3 if t ** 3 > 0.008856 else (t - 16 / 116) / 7.787
    x, y, z = inv(fx) * 0.95047, inv(fy), inv(fz) * 1.08883
    r = 3.2406 * x - 1.5372 * y - 0.4986 * z
    g = -0.9689 * x + 1.8758 * y + 0.0415 * z
    bb = 0.0557 * x - 0.2040 * y + 1.0570 * z
    return (_srgb(max(0, r)), _srgb(max(0, g)), _srgb(max(0, bb)), 255)


def to_lch(c):
    L, a, b = to_lab(c)
    return L, math.hypot(a, b), math.atan2(b, a)


def from_lch(L, C, h):
    return from_lab(L, C * math.cos(h), C * math.sin(h))


def lightness(c):
    return to_lab(c)[0]


# --- moving a class to a new colour ------------------------------------------
def transfer(src_base, dst):
    """A function taking any colour of a class whose main colour is `src_base`
    to the matching shade of `dst`."""
    Lb, Cb, hb = to_lch(src_base)
    Ld, Cd, hd = to_lch(dst)
    cache = {}

    def f(c):
        key = c[:3]
        if key in cache:
            return cache[key]
        L, C, h = to_lch(c)
        dL = L - Lb
        if dL < 0:   # shadows: squeeze them when the new colour is darker than the old
            dL *= min(1.0, max(0.45, (Ld - 8) / max(1e-3, Lb - 8)))
        else:        # highlights: squeeze them when it's lighter
            dL *= min(1.0, max(0.35, (97 - Ld) / max(1e-3, 97 - Lb)))
        if Cb <= 6:
            Cn = Cd + (C - Cb)
        elif C <= Cb:
            Cn = C * (Cd / Cb)
        else:   # shades more colourful than the base: add the difference, never multiply it
            Cn = Cd + (C - Cb) * min(1.0, Cd / Cb)
        if Cd < 8:   # greys, black and white: keep the shading, not the hue
            Cn = min(Cn, Cd + 4)
        hn = hd + (h - hb) if Cb > 6 else hd
        out = from_lch(max(2, min(98, Ld + dL)), max(0, Cn), hn)
        cache[key] = out
        return out
    return f


def most_common(counts):
    """The most common colour in a {colour: count} dict."""
    return max(counts.items(), key=lambda kv: kv[1])[0]


# Snow's own shades (shadow, mid, lit), from the winter tilesets' snow.
SNOW = [(190, 210, 238), (213, 228, 247), (236, 244, 254)]


def to_snow(img, select):
    """Turn the pixels `select(colour, x, y)` picks into snow, keeping their
    light and dark: a summer grass patch or dirt shadow under a winter prop."""
    out = img.copy()
    p = out.load()
    for y in range(img.height):
        for x in range(img.width):
            c = p[x, y]
            if c[3] and select(c, x, y):
                v = hsv(c)[2]
                p[x, y] = SNOW[0 if v < 0.47 else 1 if v < 0.62 else 2] + (c[3],)
    return out


def recolour(img, classes, fns):
    """Apply fns[class] to every pixel whose class has one. `classes` maps
    (x, y) -> class name; pixels of other classes keep their colour."""
    out = img.copy()
    p = out.load()
    for (x, y), k in classes.items():
        f = fns.get(k)
        if f:
            c = p[x, y]
            p[x, y] = f(c)[:3] + (c[3],)
    return out
