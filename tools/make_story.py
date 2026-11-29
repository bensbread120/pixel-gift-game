"""Write assets/story.txt for the placeholder gift: the story template with
the names from assets/gift.txt filled in.

    tools/.venv/Scripts/python tools/make_story.py

tools/gift.py does the same for each real gift, with its names and pronouns.
"""
import os

import story

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, 'assets')
TEMPLATE = os.path.join(ROOT, 'content', 'stories', 'picnic.txt')


def gift_names(path):
    """hero, partner and pet from a gift.txt."""
    names = {}
    with open(path, encoding='ascii') as f:
        for line in f:
            key, sep, value = line.partition(':')
            if sep and key in story.ROLES:
                names[key] = value.strip()
    return names


def main():
    names = gift_names(os.path.join(ASSETS, 'gift.txt'))
    with open(TEMPLATE, encoding='ascii') as f:
        text = story.expand(f.read(), names)
    with open(os.path.join(ASSETS, 'story.txt'), 'w', encoding='ascii', newline='\n') as f:
        f.write(text)
    print(f'wrote assets/story.txt for {names["hero"]}, {names["partner"]} and {names["pet"]}')


if __name__ == '__main__':
    main()
