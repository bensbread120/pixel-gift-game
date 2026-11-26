"""The looks a buyer can choose on the order form, for the two people and the pet.

People (see people.py): a hairstyle, clothes and extras, plus colours for
skin, hair, top and trousers. Any look works for either person, so the form
never asks about gender. Pets (see pets.py): the kind of animal and its coat.

Every colour choice is one base colour; people.py and pets.py work out the
shades from it, so a custom hex colour ('#7a4fd0') works anywhere a preset
name does. A new colour is one line here (and one in the order form,
web/order/index.html); a new hairstyle, outfit or extra is art first (see
art-src/pixellab/sources.json) and then one line in people.py.

Order files from before hairstyles and clothes existed still build: a person
without them gets their role's defaults (HERO_DEFAULTS, PARTNER_DEFAULTS).
"""
import people
import pets
from recolour import hexc

SKIN = {
    'porcelain': 'fcd6bc',
    'light': 'f3c3a0',
    'medium': 'd9a07a',
    'tan': 'bf855e',
    'brown': '96603f',
    'deep': '6b412c',
}

HAIR = {
    'blonde': 'ecc66c',
    'ginger': 'e29a56',
    'light brown': 'c49a58',
    'dark brown': '6e4630',
    'black': '3b2d36',
    'grey': 'b9b5bd',
    'pink': 'f29ac0',
    'blue': '6aa8e8',
}

OUTFIT = {
    'pink': 'f09aa8',
    'red': 'd9534f',
    'orange': 'ee8f45',
    'yellow': 'f2c14e',
    'green': '5fae6a',
    'teal': '3fb8a8',
    'blue': '3f86de',
    'purple': '9a72d0',
    'black': '4a4458',
}

TROUSERS = {
    'navy': '4c5274',
    'denim': '4a6fa5',
    'grey': '7a7a88',
    'brown': '7a5a44',
    'black': '3a3646',
}

# coat, then ears and patches
DOG = {
    'white and orange': ('fffaf0', 'e47e36'),
    'white and brown': ('fffaf0', '7a4a32'),
    'white and black': ('fffaf0', '3d3640'),
    'golden': ('e9b860', 'c98a3a'),
    'cream': ('f6e6c4', 'e0bd88'),
    'chocolate': ('8a5a3e', '5e3a28'),
    'black': ('4a4450', '332e3a'),
    'grey': ('bcbcc8', '8a8a9c'),
}

# coat, then chest and paws
CAT = {
    'ginger': ('e8913a', 'fff6e8'),
    'grey tabby': ('9a9aa8', 'f4f4f4'),
    'brown tabby': ('8a6a4e', 'f0e6d8'),
    'black and white': ('3a3640', 'f8f8f8'),
    'black': ('3a3640', '3a3640'),
    'white': ('f4f0ea', 'f4f0ea'),
    'cream': ('ecd2a8', 'fff8ee'),
}
COATS = {'dog': DOG, 'cat': CAT}

HAIRSTYLES = people.available(people.HAIRSTYLES)
CLOTHES = people.available(people.OUTFITS)
EXTRAS = people.available(people.EXTRAS)
PETS = pets.available()

# what each role wears when the order doesn't say (orders from before v2)
HERO_DEFAULTS = {'hairstyle': 'long wavy', 'clothes': 'dress', 'trousers': 'navy'}
PARTNER_DEFAULTS = {'hairstyle': 'short', 'clothes': 'jumper', 'trousers': 'navy'}


def colour(table, choice, what):
    """A preset name or '#rrggbb' -> hex string (or a tuple of them)."""
    key = str(choice).strip().lower()
    if key in table:
        return table[key]
    if key.startswith('#') and len(key) == 7:
        return key[1:]
    raise ValueError(f'{what}: {choice!r} is not one of {", ".join(table)} (or a #rrggbb colour)')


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
        'skin': colour(SKIN, look.get('skin', 'porcelain'), f'{who} skin'),
        'hair': colour(HAIR, look.get('hair', 'light brown'), f'{who} hair'),
        'top': colour(OUTFIT, look.get('outfit', 'blue'), f'{who} outfit'),
        'bottom': colour(TROUSERS, look.get('trousers', 'navy'), f'{who} trousers'),
        'hairstyle': choice(HAIRSTYLES, look['hairstyle'], f'{who} hairstyle'),
        'outfit': choice(CLOTHES, look['clothes'], f'{who} clothes'),
        'extras': [choice(EXTRAS, e, f'{who} extras') for e in extras],
    }


def pet(look):
    """An order's pet -> {'kind', 'coat': (RGBA, RGBA)} for pets.sprites()."""
    kind = choice(PETS, look.get('kind', 'dog'), 'pet')
    coats = COATS[kind]
    c = colour(coats, look.get('coat') or next(iter(coats)), f'{kind} coat')
    a, b = (c, c) if isinstance(c, str) else c    # a custom colour: one colour all over
    return {'kind': kind, 'coat': (hexc(a), hexc(b))}
