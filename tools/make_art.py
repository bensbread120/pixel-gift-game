"""Generate all of the game's art into assets/: tiles.png, sprites/,
memories/, and the two files that tell the game about them, ground.txt (how
each map character is drawn) and sprites.txt (each sprite's frame count).

    tools/.venv/Scripts/python tools/make_art.py      (Windows)
    tools/.venv/bin/python tools/make_art.py          (Linux/macOS)

The art is drawn at 16 px to a tile ("art scale"), every pixel one of the
palette's 17 colours (art-src/palette.png, see palette.py), and doubled
when it's written out, so a tile is 32x32 in the game and one art pixel is
2x2 game pixels. It comes from PixelLab sources kept in art-src/pixellab/
(see fetch_pixellab.py), put together by:

    people.py   the hero and the partner: outfit, hairstyle, extras, colours
    pets.py     the pet: kind and coat
    tiles.py    the ground tiles, by theme
    props.py    trees, buildings, landmarks, furniture and the little extras

so it can be regenerated at any time, and the game reads it all at startup:
new sprites and tiles never need the game rebuilt. tools/gift.py calls
generate() for each gift with its looks, theme, stops and seed. Memory photos
(memory1.jpg, memory2.jpg, ..., one per stop) are read from art-src/photos/ (kept out of git)
and pixelated into assets/memories/ (on the art's grid, in colours of their
own: see PHOTO_SIZE); any missing ones get a drawn placeholder.

Hand-edited sprites: a PNG in art-src/sprites/ named after a sprite (e.g.
pet_sit.png) is used instead of the generated one, so regenerating never
overwrites it. It's at art scale (half the game's size), in the palette. To
start one from the current art:

    tools/.venv/Scripts/python tools/make_art.py --export pet_sit hero_walk_down
"""
import glob
import os
import sys
from PIL import Image, ImageEnhance

import people
import pets
import props
import tiles
import landmarks
import make_maps
import looks as looks_mod
import palette as pal

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, 'assets')
PHOTOS = os.path.join(ROOT, 'art-src', 'photos')
HAND_SPRITES = os.path.join(ROOT, 'art-src', 'sprites')

TILE = tiles.T    # a tile at art scale
SCALE = 2         # art pixel -> game pixels: a tile is TILE * SCALE in the game
ATLAS_COLS = 16
# Memory cards from photos: PHOTO_SIZE photo pixels, one to an art pixel like
# the rest of the game, doubled when written out (232x184 game pixels, which is
# what the game shows), in PHOTO_COLOURS colours picked from each photo.
# Changed Dec 2: they were snapped to the palette's 17 colours, so faces went
# flat and a blue photo came out purple. Finer grids (174x138, 232x184) were
# tried too, but looked too much like the photo itself.
PHOTO_SIZE = (116, 92)
PHOTO_COLOURS = 24

# Frames per second for poses that don't use the default (2.5).
POSE_FPS = {'partner_sit': 1.2, 'hero_sit': 1.2}

# Optional crop per photo (left, top, right, bottom as fractions) to zoom in
# on the people when they're small in the frame, e.g.
#     'memory1': (0.18, 0.30, 0.86, 0.86),
CROPS = {}

# Memory cards the story expects (assets/memories/<name>.png). Any without a
# photo in art-src/photos/ get a drawn placeholder.


def template_looks():
    """The placeholder gift's looks (the template's Alex, Sam and Biscuit)."""
    return {
        'hero': looks_mod.person({'skin': 'light', 'hair': 'ginger', 'outfit': 'pink'}, 'player', looks_mod.HERO_DEFAULTS),
        'partner': looks_mod.person({'skin': 'light', 'hair': 'light brown', 'outfit': 'blue', 'trousers': 'navy'}, 'you', looks_mod.PARTNER_DEFAULTS),
        'pet': looks_mod.pet({'kind': 'dog', 'coat': 'white and orange'}),
    }


def sprites(looks=None, theme='summer'):
    """name -> (image strip, frame count)."""
    looks = looks or template_looks()
    out = {}
    out.update(people.sprites(looks['hero'], 'hero'))
    out.update(people.sprites(looks['partner'], 'partner'))
    out.update(pets.sprites(looks['pet']['kind'], looks['pet'].get('coat')))
    out.update(props.sprites(theme, people.sleeping_head(looks['hero'])))
    return out


# Sprites with people in them, which may use the people-only colours
# (palette.PEOPLE_ONLY); everything else keeps strictly to the palette.
PEOPLE_SPRITES = ('hero_', 'partner_', 'bed_sleeping')


def upscale(img, people=False):
    """Art scale -> game scale: every pixel becomes SCALE x SCALE, on the palette."""
    img = pal.snap(img, people=people)
    return img.resize((img.width * SCALE, img.height * SCALE), Image.NEAREST)


def build_atlas(assets, theme):
    groups = tiles.tile_groups(theme)
    entries, total = [], 0
    for name, ts in groups:
        entries.append((name, total, len(ts)))
        total += len(ts)
    rows = (total + ATLAS_COLS - 1) // ATLAS_COLS
    atlas = Image.new('RGBA', (ATLAS_COLS * TILE, rows * TILE), (0, 0, 0, 0))
    i = 0
    for name, ts in groups:
        for t in ts:
            atlas.paste(t, ((i % ATLAS_COLS) * TILE, (i // ATLAS_COLS) * TILE))
            i += 1
    upscale(atlas).save(os.path.join(assets, 'tiles.png'))
    return entries


def placeholder_card(index):
    """A simple drawn landscape (sky, sun, hills, heart) for a memory with no photo."""
    from PIL import ImageDraw
    skies = ['mint', 'gold', 'blue', 'mint', 'sand', 'blue']
    hills = ['green', 'lime', 'teal', 'green', 'deep_teal', 'teal']
    col = lambda n: pal.c(n)[:3]
    img = Image.new('RGB', (116, 92), col(skies[index % len(skies)]))
    d = ImageDraw.Draw(img)
    d.ellipse((80, 10, 100, 30), fill=col('cream'))
    d.ellipse((-30, 52, 70, 130), fill=col(hills[index % len(hills)]))
    d.ellipse((40, 58, 150, 140), fill=col(hills[(index + 2) % len(hills)]))
    # a small heart in the middle
    d.ellipse((50, 34, 58, 42), fill=col('pink'))
    d.ellipse((57, 34, 65, 42), fill=col('pink'))
    d.polygon([(50, 39), (65, 39), (57.5, 48)], fill=col('pink'))
    return pal.snap(img)


def pixelate_photos(assets, photos_dir, crops, count=6):
    """Turn each <photos_dir>/memoryN.* (N up to `count`, one per stop) into a
    pixel-art memory card (PHOTO_SIZE, PHOTO_COLOURS), and draw a placeholder
    for any memory that has no photo."""
    out_dir = os.path.join(assets, 'memories')
    os.makedirs(out_dir, exist_ok=True)
    made = []
    names = [f'memory{i}' for i in range(1, count + 1)]
    photos = sorted(glob.glob(os.path.join(photos_dir, 'memory*.*'))) if os.path.isdir(photos_dir) else []
    photos = [p for p in photos if os.path.splitext(os.path.basename(p))[0] in names]
    have = {os.path.splitext(os.path.basename(p))[0] for p in photos}
    for i, name in enumerate(names):
        if name not in have:
            img = placeholder_card(i).resize((PHOTO_SIZE[0] * SCALE, PHOTO_SIZE[1] * SCALE), Image.NEAREST)
            img.save(os.path.join(out_dir, name + '.png'))
            made.append(name + ' (placeholder)')
    for path in photos:
        name = os.path.splitext(os.path.basename(path))[0]
        img = Image.open(path).convert('RGB')
        crop = crops.get(name)
        if crop:
            W, H = img.size
            img = img.crop((int(crop[0] * W), int(crop[1] * H), int(crop[2] * W), int(crop[3] * H)))
        img.thumbnail(PHOTO_SIZE, Image.LANCZOS)
        img = ImageEnhance.Color(img).enhance(1.1)
        img = ImageEnhance.Contrast(img).enhance(1.05)
        # flat areas of colour, no dithering, so it still reads as pixel art
        img = img.quantize(PHOTO_COLOURS, method=Image.Quantize.MEDIANCUT, kmeans=2, dither=Image.Dither.NONE)
        img = img.convert('RGB').resize((img.width * SCALE, img.height * SCALE), Image.NEAREST)
        img.save(os.path.join(out_dir, name + '.png'))
        made.append(name)
    return made


def write_manifests(assets, entries, sprite_frames, theme='summer'):
    """assets/ground.txt and assets/sprites.txt: what the game needs to know
    about tiles.png and the sprite strips."""
    groups = {name: count for name, _, count in entries}
    kinds = tiles.ground(theme)
    for ch, group, draw, _ in kinds:
        if group not in groups:
            sys.exit(f'GROUND in tiles.py: {ch!r} uses tile group {group!r}, which tile_groups() does not draw')
        need = {'auto': 16, 'auto8': len(tiles.BLOB_MASKS)}.get(draw)
        if need and groups[group] != need:
            sys.exit(f'GROUND in tiles.py: {ch!r} is {draw}, which needs {need} tiles, but {group} has {groups[group]}')
    lines = [
        '# Ground: how each map character is drawn from the tile atlas, and how it behaves.',
        '# Written by tools/make_art.py from GROUND in tools/tiles.py: edit that instead.',
        '#   atlas <image> <tiles per row>',
        '#   group <name> <first tile> <count>',
        '#   kind <char> <group> <fixed|random|auto|auto8> [solid] [road] [wall] [window] [joins <chars>] [anim <group>]',
        '#   weather <snow>          what falls outdoors (from the theme)',
        f'atlas tiles.png {ATLAS_COLS}',
    ]
    if tiles.THEMES[theme].get('weather'):
        lines.append(f'weather {tiles.THEMES[theme]["weather"]}')
    lines += [f'group {name} {start} {count}' for name, start, count in entries]
    lines += [f'kind {ch} {group} {draw} {flags}'.rstrip() for ch, group, draw, flags in kinds]
    with open(os.path.join(assets, 'ground.txt'), 'w', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')

    lines = [
        '# Sprites: assets/sprites/<name>.png, each a strip of equal-width frames.',
        '# Written by tools/make_art.py.   <name> <frames> [frames per second, for poses]',
    ]
    lines += [f'{name} {n}' + (f' {POSE_FPS[name]}' if name in POSE_FPS else '') for name, n in sprite_frames]
    with open(os.path.join(assets, 'sprites.txt'), 'w', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')


def export(names):
    """Write the generated sprites to art-src/sprites/ for hand-editing."""
    made = sprites()
    os.makedirs(HAND_SPRITES, exist_ok=True)
    for name in names:
        if name not in made:
            sys.exit(f'no sprite called {name!r}; see the list in assets/sprites.txt')
        path = os.path.join(HAND_SPRITES, name + '.png')
        if os.path.exists(path):
            print(f'{path} already exists, left as it is')
            continue
        made[name][0].save(path)
        print(f'wrote {path} ({made[name][1]} frames)')


def hand_sprite(name, frames):
    """The hand-edited version of a sprite, or None."""
    path = os.path.join(HAND_SPRITES, name + '.png')
    if not os.path.exists(path):
        return None
    img = Image.open(path).convert('RGBA')
    if img.width % frames:
        sys.exit(f'{path} is {img.width} px wide, which does not split into {frames} equal frames')
    return img


def generate(assets=ASSETS, photos_dir=PHOTOS, crops=None, looks=None, theme='summer', stops=None, seed=None,
             keep_village=None):
    """Draw everything into `assets`. tools/gift.py calls this for each gift,
    with the gift's folders, looks (see looks.py), theme, stops (landmark ids,
    one per memory; the classic six if None), the seed its village is
    generated from, and the file its village is kept in (make_maps.generate)."""
    os.makedirs(os.path.join(assets, 'sprites'), exist_ok=True)
    entries = build_atlas(assets, theme)
    frames, by_hand = [], []
    for name, (img, n) in sprites(looks, theme).items():
        out = os.path.join(assets, 'sprites', name + '.png')
        hand = hand_sprite(name, n)
        person = name.startswith(PEOPLE_SPRITES)
        if hand:
            upscale(hand, person).save(out)
            by_hand.append(name)
        else:
            upscale(img, person).save(out)
        frames.append((name, n))
    # a sprite from an older build (the possum before it became `critter`)
    # would otherwise ride along in the gift, since gift.py packs the folder
    made = {name + '.png' for name, _ in frames}
    for f in os.listdir(os.path.join(assets, 'sprites')):
        if f.endswith('.png') and f not in made:
            os.remove(os.path.join(assets, 'sprites', f))
    write_manifests(assets, entries, frames, theme)
    v, kept = make_maps.generate(assets, theme, stops, make_maps.TEMPLATE_SEED if seed is None else seed, keep_village)
    how = (f'kept from {os.path.basename(keep_village)}' if kept else
           f'laid out in {v.attempts} {"try" if v.attempts == 1 else "tries"}')
    print(f'village: {len(v.ground[0])}x{len(v.ground)}, seed {v.seed}, {"a stream, " if v.stream else ""}{how}')
    memories = pixelate_photos(assets, photos_dir, CROPS if crops is None else crops,
                               len(stops or landmarks.CLASSIC))
    print(f'atlas: {sum(e[2] for e in entries)} tiles, sprites: {len(frames)}, memories: {memories}')
    if by_hand:
        print(f'hand-edited sprites from art-src/sprites: {by_hand}')


def main():
    if sys.argv[1:2] == ['--export']:
        export(sys.argv[2:])
        return
    generate()


if __name__ == '__main__':
    main()
