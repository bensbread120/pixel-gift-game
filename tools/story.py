"""Fill in a story template (content/stories/*.txt) for one gift: the names,
and pronouns that follow each gift's choices. The game reads the result as
assets/story.txt. The template's format is described at its top.

    import story
    text = story.expand(template_text, {'hero': 'Alex', 'partner': 'Sam', 'pet': 'Biscuit'},
                        {'hero': 'she', 'partner': 'they'})

Pronouns for each of hero, partner and pet are 'she', 'he', 'they', 'name'
(use the name instead: "Sam's waiting" rather than "they're waiting"), or a
dict of custom forms: {'they': 'ze', 'them': 'zir', 'their': 'zir',
'theirs': 'zirs', 'themself': 'zirself', 'plural': False}. Missing means
'name', so a story reads correctly before anyone has chosen.
"""
import re

ROLES = ('hero', 'partner', 'pet')

PRONOUNS = {
    'she': {'they': 'she', 'them': 'her', 'their': 'her', 'theirs': 'hers', 'themself': 'herself', 'plural': False},
    'he': {'they': 'he', 'them': 'him', 'their': 'his', 'theirs': 'his', 'themself': 'himself', 'plural': False},
    'they': {'they': 'they', 'them': 'them', 'their': 'their', 'theirs': 'theirs', 'themself': 'themself', 'plural': True},
}
FORMS = ('they', 'them', 'their', 'theirs', 'themself')
# verbs that agree with the pronoun: (singular, plural)
VERBS = {'is': ('is', 'are'), 'was': ('was', 'were'), 'has': ('has', 'have'),
         'does': ('does', 'do'), 's': ('s', ''), 'es': ('es', '')}

TOKEN = re.compile(r'\{([a-z]+)(?:\.([A-Za-z]+))?\}')


def pronoun_set(name, choice):
    """The five forms plus 'plural' for one character."""
    if choice is None or str(choice).strip().lower() in ('', 'name', 'names', 'none'):
        return {'they': name, 'them': name, 'their': name + "'s", 'theirs': name + "'s",
                'themself': name, 'plural': False}
    if isinstance(choice, dict):
        missing = [f for f in FORMS if not choice.get(f)]
        if missing:
            raise ValueError(f'custom pronouns need every form; missing {", ".join(missing)}')
        return {**choice, 'plural': bool(choice.get('plural'))}
    key = str(choice).split('/')[0].strip().lower()   # 'she/her' -> 'she'
    if key not in PRONOUNS:
        raise ValueError(f'pronouns {choice!r} are not one of she, he, they or name')
    return PRONOUNS[key]


def values(name, choice):
    """Every token's value for one character, keyed by form."""
    p = pronoun_set(name, choice)
    out = {form: p[form] for form in FORMS}
    for verb, (one, many) in VERBS.items():
        out[verb] = many if p['plural'] else one
    return out


def expand(template, names, pronouns=None):
    """Template text -> story.txt text: tokens filled in, comments and blank
    lines dropped. Raises ValueError, naming the line, on an unknown token."""
    pronouns = pronouns or {}
    table = {role: values(names[role], pronouns.get(role)) for role in ROLES}
    out = ['# Written by tools/gift.py (or tools/make_story.py) from a story template',
           '# in content/stories/: edit that and rebuild instead.']
    for number, line in enumerate(template.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith('#'):
            continue

        def fill(m):
            role, form = m.group(1), m.group(2)
            if role not in table:
                raise ValueError(f'line {number}: unknown name {m.group(0)}')
            if form is None:
                return names[role]
            value = table[role].get(form.lower())
            if value is None:
                raise ValueError(f'line {number}: unknown form {m.group(0)}; '
                                 f'use one of {", ".join(list(FORMS) + list(VERBS))}')
            return value[:1].upper() + value[1:] if form[0].isupper() else value

        out.append(TOKEN.sub(fill, line.rstrip()))
    return '\n'.join(out) + '\n'
