"""The landing page's timelapse of a gift, played on autopilot and sped up.

    tools/.venv/Scripts/python tools/make_timelapse.py <order id> <name> [--frames <folder>]

Plays orders/<id>/delivery/<Title>.html (the offline copy, so no password)
in headless Chrome on autopilot, taking a picture every half second
(tools/capture_frames.mjs, needs Node and Chrome), then writes:

    web/site/media/timelapse-<name>.webp   the play-through, sped up, looping
    web/site/media/still-<name>.png        one frame, for people who turn motion
                                           off, and for link previews

An animated WebP plays like a muted looping video in every current browser and
needs no video encoder. Pixel art stays sharp: frames are halved to 480x320
with nearest-neighbour (each art pixel is 4 screen pixels in the capture) and
the page scales them back up with pixelated rendering.

--frames <folder> reuses pictures already captured there instead of playing
the gift again (handy when tuning the speed).

The landing page links the winter and summer timelapses: make them from the
sample gifts (`sample-winter winter`, `sample-summer summer`) after the art
or story changes.
"""
import argparse
import os
import subprocess
import sys
import tempfile

from PIL import Image, ImageChops, ImageStat

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEDIA = os.path.join(ROOT, 'web', 'site', 'media')
CAPTURE = os.path.join(ROOT, 'tools', 'capture_frames.mjs')

EVERY_MS = 500      # a picture every half second of play
FRAME_MS = 130      # how long each kept picture shows
STEP = 2            # while things move, keep every STEP-th picture
HOLD = 9            # a still scene (a memory card, a line of dialogue) is kept this many pictures at most
STILL_AT = 0.42     # the still frame, as a share of the way through
MOVING = 3000       # pixels that change between pictures when the view is moving


def capture(oid, folder):
    delivery = os.path.join(ROOT, 'orders', oid, 'delivery')
    pages = [f for f in os.listdir(delivery) if f.endswith('.html') and f != 'online.html'] if os.path.isdir(delivery) else []
    if not pages:
        sys.exit(f'no offline copy in {delivery}: build the gift first (gift.py build {oid})')
    url = 'file:///' + os.path.join(delivery, pages[0]).replace(os.sep, '/') + '?auto'
    print(f'playing {oid} on autopilot (a few minutes)')
    code = subprocess.call(['node', CAPTURE, url, folder, str(EVERY_MS), '300'])
    if code:
        sys.exit('capturing failed')


def changed(a, b, cut=12):
    """How many pixels differ noticeably between two frames."""
    d = ImageChops.difference(a, b).convert('L')
    return sum(d.histogram()[cut + 1:])


def _small(im):
    return im.convert('L').resize((96, 64), Image.BILINEAR)


def select(paths):
    frames = []
    for p in paths:
        im = Image.open(p).convert('RGB')
        im = im.resize((im.width // 2, im.height // 2), Image.NEAREST)
        frames.append(im)
    # skip the loading screen: frames with hardly any colours in them
    first = next((i for i, f in enumerate(frames) if len(f.getcolors(1 << 16) or []) > 12), 0)
    frames = frames[first:]
    # autopilot goes back to the title screen after the ending and plays again:
    # stop at the first return to the title (at least a minute in)
    title = _small(frames[0])
    for i in range(int(60000 / EVERY_MS), len(frames)):
        if ImageStat.Stat(ImageChops.difference(_small(frames[i]), title)).mean[0] < 2:
            frames = frames[:i]
            break
    used = len(frames)
    kept, still_run, step_count = [], 0, 0
    for i, f in enumerate(frames):
        if not kept:
            kept.append(f)
            continue
        # walking scrolls the whole picture; falling snow and a line of
        # dialogue being typed change only a little of it
        moving = changed(f, kept[-1]) > MOVING
        if moving:
            still_run = 0
            step_count += 1
            if step_count % STEP == 0:
                kept.append(f)
        else:
            still_run += 1
            if still_run <= HOLD:
                kept.append(f)
    return kept, used


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('id')
    p.add_argument('name')
    p.add_argument('--frames', help='a folder of pictures already captured')
    args = p.parse_args()
    folder = args.frames or tempfile.mkdtemp(prefix='pixel-gift-frames-')
    if not args.frames:
        capture(args.id, folder)
    paths = sorted(os.path.join(folder, f) for f in os.listdir(folder) if f.endswith('.png'))
    if not paths:
        sys.exit(f'no pictures in {folder}')
    kept, used = select(paths)
    os.makedirs(MEDIA, exist_ok=True)
    anim = os.path.join(MEDIA, f'timelapse-{args.name}.webp')
    kept[0].save(anim, save_all=True, append_images=kept[1:], duration=FRAME_MS, loop=0,
                 lossless=True, method=4)
    still = os.path.join(MEDIA, f'still-{args.name}.png')
    kept[int(len(kept) * STILL_AT)].save(still, optimize=True)
    played = used * EVERY_MS / 1000
    shown = len(kept) * FRAME_MS / 1000
    print(f'{used} pictures ({played:.0f} s of play, one time through) -> {len(kept)} frames, {shown:.0f} s')
    print(f'wrote {os.path.relpath(anim, ROOT)} ({os.path.getsize(anim) / 1e6:.1f} MB) and {os.path.relpath(still, ROOT)}')


if __name__ == '__main__':
    main()
