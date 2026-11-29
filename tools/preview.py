"""Contact sheets for checking the art.

    tools/.venv/Scripts/python tools/preview.py sprites sheet.png [scale]
        every sprite in assets/sprites (all frames), labelled
    tools/.venv/Scripts/python tools/preview.py people sheet.png [scale]
        every hairstyle on every outfit, front view, to catch clashes
"""
import os
import sys
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPRITES = os.path.join(ROOT, 'assets', 'sprites')


def sprites_sheet(out_path, scale):
    names = sorted(f[:-4] for f in os.listdir(SPRITES) if f.endswith('.png'))
    pad, label_h, max_w = 6, 12, 1600
    placements, x, y, row_h = [], pad, pad, 0
    for name in names:
        img = Image.open(os.path.join(SPRITES, name + '.png')).convert('RGBA')
        w, h = img.width * scale, img.height * scale
        if x + w > max_w and x > pad:
            x, y, row_h = pad, y + row_h + label_h + pad, 0
        placements.append((name, img, x, y))
        x += max(w, len(name) * 6) + pad
        row_h = max(row_h, h)
    sheet = Image.new('RGBA', (max_w, y + row_h + label_h + pad * 2), (120, 170, 110, 255))
    draw = ImageDraw.Draw(sheet)
    for name, img, x, y in placements:
        sheet.alpha_composite(img.resize((img.width * scale, img.height * scale), Image.NEAREST), (x, y + label_h))
        draw.text((x, y), name, fill=(0, 0, 0, 255))
    sheet.save(out_path)
    print(out_path, sheet.size)


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ('sprites', 'people'):
        sys.exit(__doc__)
    out, scale = sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 3
    if sys.argv[1] == 'sprites':
        sprites_sheet(out, scale)
    else:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import people
        people.contact_sheet(out, scale)
        print(out)


if __name__ == '__main__':
    main()
