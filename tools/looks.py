"""The looks a buyer can choose on the order form, for the two people and the pet.

People (see people.py): a hairstyle, clothes and extras, plus colours for
skin, hair, top and trousers. Any look works for either person, so the form
never asks about gender. Pets (see pets.py): the kind of animal and its coat.

Every pixel of a gift is one of the palette's 17 colours (palette.py), so
each colour choice is a RAMP: a few palette colours from light to dark, and
the index of the main one. people.py and pets.py move each part's shading
along its ramp. Skin has three tones (people alone may use one brown outside
the palette, 'umber'); the palette has no neutral grey, so grey hair is
silver-white and the blue-grey coats are called turquoise.

A new colour is one line here (and one in the order form,
web/order/index.html); a new hairstyle, outfit or extra is art first (see
art-src/pixellab/sources.json) and then one line in people.py.

Order files from before hairstyles and clothes existed still build: a person
without them gets their role's defaults (HERO_DEFAULTS, PARTNER_DEFAULTS).
Colour names from before the palette (and any '#rrggbb' colour) map to the
nearest choice.
"""
import palette as pal
import people
import pets
import recolour as rc

R = pal.ramp

SKIN = {
    'light': R(['cream', 'sand', 'rose', 'plum'], 1),
    'brown': R(['sand', 'rose', 'umber', 'plum'], 1),
    'deep': R(['rose', 'umber', 'plum', 'ink'], 1),
}

HAIR = {
    'blonde': R(['cream', 'gold', 'orange', 'red'], 1),
    'ginger': R(['gold', 'orange', 'red', 'plum'], 1),
    'light brown': R(['sand', 'rose', 'plum', 'ink'], 1),
    'dark brown': R(['rose', 'plum', 'ink'], 1),
    'black': R(['indigo', 'navy', 'ink'], 1),
    'grey': R(['cream', 'mint', 'teal', 'deep_teal'], 0),
    'pink': R(['cream', 'pink', 'red', 'plum'], 1),
    'blue': R(['mint', 'blue', 'indigo', 'navy'], 1),
}

OUTFIT = {
    'pink': R(['cream', 'pink', 'red', 'plum'], 1),
    'red': R(['pink', 'red', 'plum', 'ink'], 1),
    'orange': R(['gold', 'orange', 'red', 'plum'], 1),
    'yellow': R(['cream', 'gold', 'orange', 'red'], 1),
    'green': R(['lime', 'green', 'deep_teal', 'navy'], 1),
    'teal': R(['mint', 'teal', 'deep_teal', 'navy'], 1),
    'blue': R(['mint', 'blue', 'indigo', 'navy'], 1),
    'purple': R(['blue', 'indigo', 'navy', 'ink'], 1),
    'black': R(['indigo', 'navy', 'ink'], 1),
    'white': R(['cream', 'sand', 'rose'], 0),
}

TROUSERS = {
    'navy': R(['indigo', 'navy', 'ink'], 1),
    'denim': R(['mint', 'blue', 'indigo', 'navy'], 1),
    'beige': R(['cream', 'sand', 'rose', 'plum'], 1),
    'brown': R(['rose', 'plum', 'ink'], 1),
    'black': R(['navy', 'ink'], 1),
}

_WHITE_FUR = R(['cream', 'sand', 'rose'], 0)
_BLACK_FUR = R(['indigo', 'navy', 'ink'], 1)
_BLUE_GREY = R(['cream', 'mint', 'teal', 'deep_teal'], 1)

# coat, then ears and patches
DOG = {
    'white and orange': (_WHITE_FUR, R(['gold', 'orange', 'red', 'plum'], 1)),
    'white and brown': (_WHITE_FUR, R(['rose', 'plum', 'ink'], 1)),
    'white and black': (_WHITE_FUR, _BLACK_FUR),
    'golden': (R(['cream', 'gold', 'orange', 'red'], 1), R(['gold', 'orange', 'red'], 1)),
    'cream': (_WHITE_FUR, R(['cream', 'sand', 'rose'], 1)),
    'chocolate': (R(['rose', 'plum', 'ink'], 1), R(['rose', 'plum', 'ink'], 1)),
    'black': (_BLACK_FUR, _BLACK_FUR),
    'turquoise': (_BLUE_GREY, _BLUE_GREY),
}

# coat, then chest and paws
CAT = {
    'ginger': (R(['gold', 'orange', 'red', 'plum'], 1), _WHITE_FUR),
    'turquoise tabby': (_BLUE_GREY, _WHITE_FUR),
    'brown tabby': (R(['sand', 'rose', 'plum', 'ink'], 1), _WHITE_FUR),
    'black and white': (_BLACK_FUR, _WHITE_FUR),
    'black': (_BLACK_FUR, _BLACK_FUR),
    'white': (_WHITE_FUR, _WHITE_FUR),
    'cream': (R(['cream', 'sand', 'rose', 'plum'], 1), _WHITE_FUR),
}
COATS = {'dog': DOG, 'cat': CAT}

# names from before the palette (orders from November 2026) -> today's
# choice, by table (hair keeps 'grey', which is silver-white)
ALIASES = {
    id(SKIN): {'fair': 'light', 'porcelain': 'light', 'medium': 'light', 'tan': 'brown'},
    id(TROUSERS): {'grey': 'beige'},
    id(DOG): {'grey': 'turquoise'},
    id(CAT): {'grey tabby': 'turquoise tabby', 'grey': 'turquoise tabby'},
}

HAIRSTYLES = people.available(people.HAIRSTYLES)
CLOTHES = people.available(people.OUTFITS)
EXTRAS = people.available(people.EXTRAS)
PETS = pets.available()

# what each role wears when the order doesn't say (orders from before v2)
HERO_DEFAULTS = {'hairstyle': 'long wavy', 'clothes': 'dress', 'trousers': 'navy'}
PARTNER_DEFAULTS = {'hairstyle': 'short', 'clothes': 'jumper', 'trousers': 'navy'}


def _base(r):
    """A ramp's main colour, or the main colour of a pet's (coat, patch) pair."""
    cols, i = r
    if isinstance(i, int):
        return cols[i]
    return _base(r[0])


def colour(table, choice, what):
    """A preset name (or an old name, or '#rrggbb') -> its ramp (or a pet's pair of ramps)."""
    key = str(choice).strip().lower()
    if key in table:
        return table[key]
    alias = ALIASES.get(id(table), {}).get(key)
    if alias in table:
        return table[alias]
    if key.startswith('#') and len(key) == 7:   # the choice nearest by main colour
        want = rc.to_lab(rc.hexc(key))
        return min(table.values(), key=lambda r: sum((a - b) ** 2 for a, b in zip(want, rc.to_lab(_base(r)))))
    raise ValueError(f'{what}: {choice!r} is not one of {", ".join(table)}')


def choice(options, value, what):
    key = str(value).strip().lower()
    if key not in options:
        raise ValueError(f'{what}: {value!r} is not one of {", ".join(options)}')
    return key


def person(look, who, defaults):
    """An order's person -> a look for people.sprites(). Raises ValueError for
    anything that isn't a known choice."""
    look = {**defaults, **{k: v for k, v in look.items() if v not in (None, '')}}
    extras = look.get('extras', [])
    if isinstance(extras, str):
        extras = [e.strip() for e in extras.split(',') if e.strip()]
    return {
        'skin': colour(SKIN, look.get('skin', 'light'), f'{who} skin'),
        'hair': colour(HAIR, look.get('hair', 'light brown'), f'{who} hair'),
        'top': colour(OUTFIT, look.get('outfit', 'blue'), f'{who} outfit'),
        'bottom': colour(TROUSERS, look.get('trousers', 'navy'), f'{who} trousers'),
        'hairstyle': choice(HAIRSTYLES, look['hairstyle'], f'{who} hairstyle'),
        'outfit': choice(CLOTHES, look['clothes'], f'{who} clothes'),
        'extras': [choice(EXTRAS, e, f'{who} extras') for e in extras],
    }


def pet(look):
    """An order's pet -> {'kind', 'coat': (coat ramp, patch ramp)} for pets.sprites()."""
    kind = choice(PETS, look.get('kind', 'dog'), 'pet')
    coats = COATS[kind]
    return {'kind': kind, 'coat': colour(coats, look.get('coat') or next(iter(coats)), f'{kind} coat')}
