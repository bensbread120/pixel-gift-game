"""A short montage of a sample gift at real speed, for the Etsy listing and the landing page.

    tools/.venv/Scripts/python tools/make_montage.py <name> [--frames <folder>]
    tools/.venv/Scripts/python tools/make_montage.py survey <order id> [--start <label>] [--from <s>] [--to <s>]

A montage is a few short clips of one sample gift (MONTAGES below: which
order, and for each clip where it starts and how long it runs), cross-faded
together. Each clip is the gift's offline copy played in headless Chrome,
recorded frame by frame at 60 fps on a stand-in clock (tools/capture_clip.mjs,
needs Node and Chrome), so it's smooth and comes out the same every time.
Nothing is sped up, and it stops short of the ending: the rest is for the
person who gets the gift to find. ffmpeg (from the imageio-ffmpeg package, or
one on PATH) cuts it together and writes:

    listing/etsy-<name>.mp4               1536x1152 (4x the game), for the Etsy
                                          listing video (Etsy takes 5 to 15 s,
                                          and drops the sound; there is none)
    web/site/media/montage-<name>.mp4     768x576, for the landing page
    web/site/media/still-<name>.png       one frame, the video's poster and the
                                          link preview

listing/ isn't committed (make it again whenever it's needed); the landing
page's files are.

--frames <folder> keeps the recorded clips there and reuses them next time
(handy when changing only the fades or the encoding).

Clip times count from loading the page, in seconds of game time. When the
art, story or the sample orders change, the moments move: `survey` plays a
gift on autopilot and writes contact sheets (a picture every half second,
each stamped with its time) to pick them again. --start <label> jumps into the
story first (bedroom, living, village, stop1..stop6, field).

A clip's query is what the page is opened with: '' sits on the title screen,
'start=<label>' jumps to a point in the story and waits on its first line,
'auto' plays on autopilot. The autopilot taps through text every 0.9 s, too
quickly to read a memory card, so 'manual_at' switches it off at that moment
(whatever is on screen stays up), and 'taps' then presses Space by hand.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEDIA = os.path.join(ROOT, 'web', 'site', 'media')
LISTING = os.path.join(ROOT, 'listing')
CAPTURE = os.path.join(ROOT, 'tools', 'capture_clip.mjs')

FPS = 60
SIZE = (1536, 1152)     # the game is 384x288; 4x, so every game pixel is 4x4
WEB_SIZE = (768, 576)   # 2x, halved from the recording
CROSSFADE = 0.25        # seconds each clip fades into the next
FADE_IN, FADE_OUT = 0.3, 0.5   # from and to black, so the page's loop joins up
ETSY_MAX = 15.0         # Etsy's longest listing video

MONTAGES = {
    'winter': {
        'order': 'sample-winter',
        'poster': (3, 1.2),   # clip, seconds into it
        'clips': [
            {'what': 'the title card', 'query': '', 'skip': 0.5, 'length': 2.0},
            {'what': 'woken up at home', 'query': 'start=bedroom', 'skip': 2.0, 'length': 2.4},
            {'what': 'the frozen fountain and its memory card', 'query': 'auto', 'skip': 23.5, 'length': 4.4, 'manual_at': 26.2},
            {'what': 'up the trail past the Christmas tree', 'query': 'auto', 'skip': 40.3, 'length': 2.2},
            {'what': 'over the steps by the duck pond', 'query': 'auto', 'skip': 64.4, 'length': 2.2},
            {'what': 'the deer in the hedge', 'query': 'auto', 'skip': 86.2, 'length': 2.6, 'manual_at': 88.0},
        ],
    },
    'summer': {
        'order': 'sample-summer',
        'poster': (3, 1.0),
        'clips': [
            {'what': 'the title card', 'query': '', 'skip': 0.5, 'length': 2.0},
            {'what': 'woken up at home', 'query': 'start=bedroom', 'skip': 2.0, 'length': 2.4},
            {'what': 'the fountain and its memory card', 'query': 'auto', 'skip': 23.4, 'length': 4.4, 'manual_at': 24.1, 'taps': [25.5]},
            {'what': 'over the bridge', 'query': 'auto', 'skip': 48.0, 'length': 2.2},
            {'what': 'the sleeping dragon', 'query': 'auto', 'skip': 51.6, 'length': 2.6, 'manual_at': 53.5},
        ],
    },
}


def page_url(oid, query):
    delivery = os.path.join(ROOT, 'orders', oid, 'delivery')
    pages = [f for f in os.listdir(delivery) if f.endswith('.html') and f != 'online.html'] if os.path.isdir(delivery) else []
    if not pages:
        sys.exit(f'no offline copy in {delivery}: build the gift first (gift.py build {oid})')
    url = 'file:///' + os.path.join(delivery, pages[0]).replace(os.sep, '/')
    return url + ('?' + query if query else '')


def capture(url, folder, skip, length, size=SIZE, every=1, manual_at=None, taps=()):
    cmd = ['node', CAPTURE, url, folder, '--skip', str(skip), '--length', str(length),
           '--fps', str(FPS), '--size', f'{size[0]}x{size[1]}', '--every', str(every)]
    if manual_at is not None:
        cmd += ['--manual-at', str(manual_at)]
    for t in taps:
        cmd += ['--tap', str(t)]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode:
        sys.exit(f'capturing {url} failed:\n{result.stderr or result.stdout}')


def pictures(folder):
    return sorted(os.path.join(folder, f) for f in os.listdir(folder) if f.endswith('.png')) if os.path.isdir(folder) else []


def ffmpeg_exe():
    found = shutil.which('ffmpeg')
    if found:
        return found
    try:
        import imageio_ffmpeg
    except ImportError:
        sys.exit('no ffmpeg: pip install -r tools/requirements.txt (or put ffmpeg on PATH)')
    return imageio_ffmpeg.get_ffmpeg_exe()


def record(name, frames_dir):
    m = MONTAGES[name]
    clips = m['clips']
    jobs = []
    for i, c in enumerate(clips):
        folder = os.path.join(frames_dir, f'clip{i}')
        if len(pictures(folder)) == round(c['length'] * FPS):
            continue   # recorded already (--frames)
        shutil.rmtree(folder, ignore_errors=True)
        jobs.append((c, folder))
    if jobs:
        print(f'recording {len(jobs)} clip(s) of {m["order"]} (a minute or two each, three at a time)')
    with ThreadPoolExecutor(max_workers=3) as pool:
        for _ in pool.map(lambda job: capture(page_url(m['order'], job[0]['query']), job[1], job[0]['skip'],
                                              job[0]['length'], manual_at=job[0].get('manual_at'),
                                              taps=job[0].get('taps', ())), jobs):
            pass


def cut(name, frames_dir):
    clips = MONTAGES[name]['clips']
    total = sum(c['length'] for c in clips) - CROSSFADE * (len(clips) - 1)
    args = [ffmpeg_exe(), '-hide_banner', '-loglevel', 'error', '-y']
    for i in range(len(clips)):
        args += ['-framerate', str(FPS), '-i', os.path.join(frames_dir, f'clip{i}', 'f%05d.png')]
    chain, prev, offset = [], '[0:v]', 0.0
    for i in range(1, len(clips)):
        offset += clips[i - 1]['length'] - CROSSFADE
        chain.append(f'{prev}[{i}:v]xfade=transition=fade:duration={CROSSFADE}:offset={offset:.4f}[x{i}]')
        prev = f'[x{i}]'
    # BT.709 throughout, tagged, so browsers and Etsy show the palette's colours
    yuv = 'out_color_matrix=bt709:out_range=tv'
    chain.append(f'{prev}fade=t=in:st=0:d={FADE_IN},fade=t=out:st={total - FADE_OUT:.4f}:d={FADE_OUT},split=2[a][b]')
    chain.append(f'[a]scale={SIZE[0]}:{SIZE[1]}:{yuv},format=yuv420p[big]')
    chain.append(f'[b]scale={WEB_SIZE[0]}:{WEB_SIZE[1]}:flags=area:{yuv},format=yuv420p[small]')
    tags = ['-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-color_range', 'tv']
    h264 = ['-c:v', 'libx264', '-preset', 'slow', '-profile:v', 'high', '-movflags', '+faststart', '-an'] + tags
    os.makedirs(LISTING, exist_ok=True)
    os.makedirs(MEDIA, exist_ok=True)
    etsy = os.path.join(LISTING, f'etsy-{name}.mp4')
    web = os.path.join(MEDIA, f'montage-{name}.mp4')
    args += ['-filter_complex', ';'.join(chain),
             '-map', '[big]'] + h264 + ['-crf', '16', etsy] + \
            ['-map', '[small]'] + h264 + ['-crf', '20', web]
    subprocess.run(args, check=True)
    return etsy, web, total


def poster(name, frames_dir):
    clip, at = MONTAGES[name]['poster']
    pics = pictures(os.path.join(frames_dir, f'clip{clip}'))
    im = Image.open(pics[min(len(pics) - 1, round(at * FPS))]).convert('RGB')
    still = os.path.join(MEDIA, f'still-{name}.png')
    im.resize(WEB_SIZE, Image.BOX).save(still, optimize=True)
    return still


def survey(args):
    """Contact sheets of a play-through, a picture every half second, each stamped with its time."""
    out = tempfile.mkdtemp(prefix=f'pixel-gift-survey-{args.id}-')
    frames = os.path.join(out, 'frames')
    query = 'auto' + (f'&start={args.start}' if args.start else '')
    every = round(args.every * FPS)
    print(f'playing {args.id} on autopilot from {args.start or "the start"}, {args.to - args.from_:.0f} s of game time')
    capture(page_url(args.id, query), frames, args.from_, args.to - args.from_, size=WEB_SIZE, every=every)
    pics = pictures(frames)
    w, h, cols, rows = 240, 180, 8, 5
    for s in range(0, len(pics), cols * rows):
        sheet = Image.new('RGB', (cols * w, rows * (h + 16)), 'white')
        d = ImageDraw.Draw(sheet)
        for i, p in enumerate(pics[s:s + cols * rows]):
            x, y = (i % cols) * w, (i // cols) * (h + 16)
            sheet.paste(Image.open(p).convert('RGB').resize((w, h), Image.BILINEAR), (x, y + 16))
            d.text((x + 4, y + 2), f'{args.from_ + (s + i + 1) * args.every:.1f}s', fill='black')
        sheet.save(os.path.join(out, f'sheet{s // (cols * rows):02d}.png'))
    print(f'contact sheets in {out}')


def main():
    if len(sys.argv) > 1 and sys.argv[1] == 'survey':
        p = argparse.ArgumentParser(prog='make_montage.py survey', description=survey.__doc__)
        p.add_argument('id', help='the order, e.g. sample-winter')
        p.add_argument('--start', help='a story label to jump to first')
        p.add_argument('--from', dest='from_', type=float, default=0.0, help='seconds of game time to skip (default 0)')
        p.add_argument('--to', type=float, default=120.0, help='seconds of game time to stop at (default 120)')
        p.add_argument('--every', type=float, default=0.5, help='seconds between pictures (default 0.5)')
        return survey(p.parse_args(sys.argv[2:]))
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('name', choices=sorted(MONTAGES))
    p.add_argument('--frames', help='a folder to keep the recorded clips in, and reuse them from')
    args = p.parse_args()
    keep = args.frames is not None
    frames_dir = args.frames or tempfile.mkdtemp(prefix='pixel-gift-montage-')
    try:
        record(args.name, frames_dir)
        etsy, web, total = cut(args.name, frames_dir)
        still = poster(args.name, frames_dir)
    finally:
        if not keep:
            shutil.rmtree(frames_dir, ignore_errors=True)
    print(f'{len(MONTAGES[args.name]["clips"])} clips, {total:.1f} s')
    for path in (etsy, web, still):
        print(f'wrote {os.path.relpath(path, ROOT)} ({os.path.getsize(path) / 1e6:.2f} MB)')
    if total > ETSY_MAX:
        print(f'warning: {total:.1f} s is longer than Etsy takes ({ETSY_MAX:.0f} s): shorten a clip')


if __name__ == '__main__':
    main()
