"""One gift order, from the buyer's form to the delivered game.

    tools/.venv/Scripts/python tools/gift.py fetch                 new orders from the order form -> orders/<id>/
    tools/.venv/Scripts/python tools/gift.py lock <id>             no more changes from the buyer (start of building)
    tools/.venv/Scripts/python tools/gift.py build <id>            art, pages, card, delivery message
    tools/.venv/Scripts/python tools/gift.py play <id> [--online]  play it in the browser (autopilot with --auto)
    tools/.venv/Scripts/python tools/gift.py publish <id>          put one gift online (no other gift changes)
    tools/.venv/Scripts/python tools/gift.py done <id>             after delivery: keep the cards, delete the photos
    tools/.venv/Scripts/python tools/gift.py backup [<folder>]     an encrypted copy of every order (no photos)
    tools/.venv/Scripts/python tools/gift.py restore <file>        orders back from a backup
    tools/.venv/Scripts/python tools/gift.py unpublish <id>        take one gift offline
    tools/.venv/Scripts/python tools/gift.py gifts                 what's online, next to the orders here
    tools/.venv/Scripts/python tools/gift.py deploy                publish the site: landing page, order form, privacy note
    tools/.venv/Scripts/python tools/gift.py keys                  the order form's keys (once; see order_site.py)
    tools/.venv/Scripts/python tools/gift.py alerts [--test]       a phone alert when an order form comes in
    tools/.venv/Scripts/python tools/gift.py import <pasted.txt>   an order as text (the old form) -> orders/<id>/

The buyer pays on Etsy, then fills in the order form (web/order/index.html, at
/order/ on the site), which encrypts their answers and photos and sends them
to the site's order function; `fetch` brings them here and decrypts them (see
tools/order_site.py). An order sent as text (the first form, or by hand) can
still be imported. Photos for the "with photos" package are
orders/<id>/photos/memory1.jpg, memory2.jpg, ... (one per memory).

A gift has 3 to 6 memories, each at a stop on the walk with a landmark the
buyer picked (`stops` in order.json, one landmark id per memory, in walking
order; see tools/landmarks.py). The village is generated for the gift from
its stops and a seed (tools/village.py): `seed` in order.json if it has one,
else a number made from the order's id, so rebuilding gives the same village.
Set a new `seed` and rebuild for another layout.

orders/ and site/ hold buyers' names, words and photos, so neither is
committed. Each order gets:

    orders/<id>/order.json      the order; edit and rebuild to fix anything
    orders/<id>/photos/         buyer photos (`done` deletes them after delivery)
    orders/<id>/cards/          the photos' pixel-art memory cards, kept by `done`:
                                builds use them once the photos are gone
    orders/<id>/assets/         the game's assets for this gift (generated)
    orders/<id>/village.json    the gift's village, as first generated: later builds
                                use it again, so the map never changes (delete it, or
                                set a new `seed`, for a new layout)
    orders/<id>/delivery/       what the buyer gets:
        <Title>.html            offline copy to keep: one file, opens from disk
        online.html             the same game, encrypted with the gift's password
        card.png                printable card with a QR code
        message.txt             the Etsy message to send with the files

One build of the game (build-web/sdl3-demo/index.html, from web/shell.html)
serves every gift; this script injects a gift's assets into a copy of it.
"""
import argparse
import base64
import datetime as dt
import functools
import http.server
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import unicodedata
import webbrowser
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, 'tools')
ORDERS = os.path.join(ROOT, 'orders')
SITE = os.path.join(ROOT, 'site')
TEMPLATE_ASSETS = os.path.join(ROOT, 'assets')
STORIES = os.path.join(ROOT, 'content', 'stories')
# Each theme's story, unless the order names one ("story": "picnic").
THEME_STORY = {'summer': 'picnic', 'winter': 'winter'}
GAME_PAGE = os.path.join(ROOT, 'build-web', 'sdl3-demo', 'index.html')
ORDER_FORM = os.path.join(ROOT, 'web', 'order', 'index.html')
LANDING = os.path.join(ROOT, 'web', 'site')   # the landing page and what it loads
PRIVACY = os.path.join(ROOT, 'web', 'privacy.html')
DEPLOY_CONFIG = os.path.join(TOOLS, 'deploy.json')
DESKTOP_EXE = os.path.join(ROOT, 'build', 'sdl3-demo', 'Debug', 'sdl3-demo.exe')

ONLINE_YEARS = 2
PBKDF2_ITERATIONS = 300_000

# What fits on screen (the font is 8 px, the screen 48 characters wide).
# web/order/index.html uses the same limits.
LIMITS = {
    'name': 12, 'title': 24, 'dedication': 60, 'final_line': 20,
    'memory_title': 20, 'memory_caption': 100, 'message': 2500,
}

# Friendly words for passwords: easy to read off a card and type on a phone.
WORDS = """apple acorn badger bagel beach berry biscuit blossom bramble breeze
bubble button cactus candle canoe cherry cloud clover cocoa comet cookie coral
cosy crumble daisy dolphin dragon dumpling ember falcon fern fiddle firefly
flannel fox frost garden ginger glow honey island jelly kettle kite koala lantern
lemon lily maple marble meadow mitten moon moss muffin nectar nutmeg oak ocean
otter owl panda pancake parsnip peach pebble penguin pepper pickle pine pixel
plum pocket pond poppy puffin pumpkin quill rabbit radish raven ribbon river
robin rocket rose saffron sailor sparrow sprout star sunny swan teapot thistle
tiger toast toffee tulip velvet violet waffle walnut willow winter wren yarrow
""".split()


# ---------------------------------------------------------------------------
# Text: the game's font is plain ASCII
# ---------------------------------------------------------------------------
REPLACE = {
    '‘': "'", '’': "'", '‚': "'", '′': "'",
    '“': '"', '”': '"', '„': '"', '″': '"',
    '–': '-', '—': '-', '−': '-', '…': '...',
    ' ': ' ', ' ': ' ', ' ': ' ', '×': 'x',
    'ß': 'ss', 'æ': 'ae', 'Æ': 'AE', 'œ': 'oe', 'ø': 'o', 'Ø': 'O',
    '♥': '<3', '❤': '<3', '️': '',
}


def clean(text, what, warnings):
    """Plain ASCII the game can draw, warning about anything changed or dropped."""
    original = text = str(text).replace('\r\n', '\n').replace('\r', '\n')
    for a, b in REPLACE.items():
        text = text.replace(a, b)
    # accents: e-acute becomes e
    text = ''.join(c for c in unicodedata.normalize('NFKD', text) if not unicodedata.combining(c))
    dropped = sorted({c for c in text if ord(c) > 126 or (ord(c) < 32 and c != '\n')})
    if dropped:
        text = ''.join(c for c in text if c not in dropped)
    text = '\n'.join(re.sub(r'[ \t]+', ' ', line).strip() for line in text.split('\n')).strip()
    text = re.sub(r'\n{3,}', '\n\n', text)
    if dropped:
        warnings.append(f'{what}: removed characters the game can\'t draw: {" ".join(dropped)}')
    elif text != original.strip() and any(ord(c) > 126 for c in original):
        warnings.append(f'{what}: changed to plain letters: {text[:60]!r}')
    return text


def check_length(text, limit, what, errors):
    if not text:
        errors.append(f'{what} is empty')
    elif len(text) > limit:
        errors.append(f'{what} is {len(text)} characters; the most that fits is {limit}: {text[:40]!r}...')


# ---------------------------------------------------------------------------
# import: the order form's text -> order.json
# ---------------------------------------------------------------------------
SECTIONS = {'player': 'hero', 'you': 'partner', 'dog': 'pet', 'pet': 'pet'}


def parse_form(text):
    """Read the block the order form makes (see web/order/index.html)."""
    text = text.replace('\r\n', '\n')
    start = text.find('=== Pixel gift order')
    end = text.find('=== End of order ===')
    if start < 0 or end < 0:
        sys.exit('No order found: the text needs the "=== Pixel gift order" and "=== End of order ===" lines.')
    lines = text[start:end].split('\n')[1:]
    order = {'hero': {}, 'partner': {}, 'pet': {}}
    memories = {}
    section = None
    for i, line in enumerate(lines):
        line = line.strip()
        if not line:
            continue
        m = re.match(r'^\[(\w+)\]', line)
        if m:
            section = SECTIONS.get(m.group(1).lower(), m.group(1).lower())
            continue
        if line.lower().startswith('message:'):
            first = line.split(':', 1)[1].strip()
            order['message'] = '\n'.join(([first] if first else []) + [l.rstrip() for l in lines[i + 1:]]).strip()
            break
        if ':' not in line:
            continue
        key, value = (s.strip() for s in line.split(':', 1))
        key = key.lower()
        m = re.match(r'memory (\d+) (title|caption|landmark)', key)
        if m:
            memories.setdefault(int(m.group(1)), {})[m.group(2)] = value
        elif section in ('hero', 'partner', 'pet'):
            order[section][key] = value
        else:
            order[key.replace(' ', '_')] = value
    order['package'] = 'photos' if 'photo' in order.get('package', '').lower() else 'basic'
    # memories in number order; their landmarks, if the form asked, are the stops
    ordered = [memories[n] for n in sorted(memories)]
    if ordered and all(m.get('landmark') for m in ordered):
        order['stops'] = [m['landmark'].strip().lower() for m in ordered]
    order['memories'] = [{k: v for k, v in m.items() if k != 'landmark'} for m in ordered]
    return order


def slugify(s):
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-') or 'gift'


def new_order(order, oid):
    """An order's own fields: its id, and the gift's address and password
    (never change these after delivery)."""
    today = dt.date.today()
    return {
        'id': oid,
        'created': today.isoformat(),
        **order,
        'slug': ''.join(secrets.choice('abcdefghjkmnpqrstuvwxyz23456789') for _ in range(10)),
        'password': f'{secrets.choice(WORDS)}-{secrets.choice(WORDS)}-{secrets.randbelow(90) + 10}',
        'online_until': today.replace(year=today.year + ONLINE_YEARS).isoformat(),
    }


def new_id(name):
    """A folder name for a new order: the date and the player's name, made unique."""
    base = f'{dt.date.today():%Y%m%d}-{slugify(name)}'
    oid, k = base, 2
    while os.path.exists(os.path.join(ORDERS, oid)):
        oid, k = f'{base}-{k}', k + 1
    return oid


def cmd_import(args):
    with open(args.file, encoding='utf-8') as f:
        order = parse_form(f.read())
    oid = args.id or f'{dt.date.today():%Y%m%d}-{slugify(order["hero"].get("name", ""))}'
    folder = os.path.join(ORDERS, oid)
    path = os.path.join(folder, 'order.json')
    if os.path.exists(path) and not args.force:
        sys.exit(f'{path} already exists (use --force to replace it)')
    order = new_order(order, oid)
    os.makedirs(os.path.join(folder, 'photos'), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(order, f, indent=2, ensure_ascii=False)
    print(f'wrote {os.path.relpath(path, ROOT)}')
    if order['package'] == 'photos':
        print(f'photos package: save the buyer\'s photos as {os.path.relpath(folder, ROOT)}/photos/'
              f'memory1.jpg ... memory{len(order["memories"])}.jpg')
    _, warnings, errors = validate(order)
    report(warnings, errors)
    print(f'next: check the order, then  tools/.venv/Scripts/python tools/gift.py build {oid}')


# ---------------------------------------------------------------------------
# fetch, lock and keys: orders from the order form (see tools/order_site.py)
# ---------------------------------------------------------------------------
def local_orders():
    """Etsy order number -> order folder, for orders that came with one."""
    out = {}
    for oid in os.listdir(ORDERS) if os.path.isdir(ORDERS) else []:
        path = os.path.join(ORDERS, oid, 'order.json')
        if os.path.exists(path):
            with open(path, encoding='utf-8') as f:
                n = json.load(f).get('etsy_order')
            if n:
                out[str(n)] = oid
    return out


def photos_missing(oid, order):
    """A With photos order that isn't done but has no photos here (restored
    from a backup, which leaves photos out): fetch downloads them again."""
    folder = os.path.join(ORDERS, oid)
    photos = os.path.join(folder, 'photos')
    have = os.path.isdir(photos) and any(f.startswith('memory') for f in os.listdir(photos))
    return order.get('package') == 'photos' and not have and not os.path.exists(os.path.join(folder, 'done.txt'))


def cmd_fetch(args):
    sys.path.insert(0, TOOLS)
    import base64 as b64
    import order_site
    base = args.url or site_config()['url']
    sent = order_site.admin(base, 'GET', 'orders')
    known = local_orders()
    print(f'{len(sent)} order(s) on the site')
    for item in sorted(sent, key=lambda x: x['at']):
        n, oid = item['order'], known.get(item['order'])
        lock_note = ', locked' if item['locked'] else ''
        old = load_order(oid) if oid else None
        same = old and old.get('submitted_at') == item['at']
        if same and not photos_missing(oid, old):
            print(f'  {oid}: Etsy order {n}, unchanged{lock_note}')
            continue
        payload = order_site.decrypt(order_site.admin(base, 'GET', f'orders/{n}'))
        got = {**payload['order'], 'etsy_order': n, 'submitted_at': item['at'], 'form': payload.get('form')}
        if old:
            keep = {k: old[k] for k in ('id', 'created', 'slug', 'password', 'online_until', 'seed', 'crops') if k in old}
            folder = os.path.join(ORDERS, oid)
            if same:
                what = 'unchanged, photos downloaded again (they were missing here, e.g. after a restore)'
            else:
                shutil.copy(os.path.join(folder, 'order.json'), os.path.join(folder, 'order.json.bak'))
                what = 'changed by the buyer (the old order.json is order.json.bak)'
            order = {**got, **keep}
        else:
            oid = new_id(got.get('hero', {}).get('name', ''))
            order = new_order(got, oid)
            what = 'new'
        folder = os.path.join(ORDERS, oid)
        photos = os.path.join(folder, 'photos')
        os.makedirs(photos, exist_ok=True)
        for f in os.listdir(photos):
            if f.startswith('memory'):
                os.remove(os.path.join(photos, f))
        for name, data in (payload.get('photos') or {}).items():
            if re.fullmatch(r'memory\d+', name):
                with open(os.path.join(photos, name + '.jpg'), 'wb') as f:
                    f.write(b64.b64decode(data))
        with open(os.path.join(folder, 'order.json'), 'w', encoding='utf-8') as f:
            json.dump(order, f, indent=2, ensure_ascii=False)
        print(f'  {oid}: Etsy order {n}, {what}{lock_note}; {len(payload.get("photos") or {})} photos')
        _, warnings, errors = validate(order)
        report(warnings, errors)
    print('next: match each order number to a real order in Shop Manager, then  gift.py lock <id>  and  gift.py build <id>')


def cmd_lock(args):
    sys.path.insert(0, TOOLS)
    import order_site
    order = load_order(args.id)
    if not order.get('etsy_order'):
        sys.exit(f'{args.id} has no Etsy order number, so it did not come from the order form')
    out = order_site.admin(args.url or site_config()['url'], 'POST', f'orders/{order["etsy_order"]}/lock')
    print(f'{args.id}: locked (the buyer can no longer change it on the form)' if out.get('locked') else out)


def cmd_keys(args):
    sys.path.insert(0, TOOLS)
    import order_site
    token, passphrase = order_site.make_keys(WORDS, args.force)
    print(f"""keys made:
  private key   {order_site.PRIVATE_KEY}   (back this up somewhere safe: without it no order can be opened)
  public key    {os.path.relpath(order_site.PUBLIC_KEY, ROOT)}   (commit this: the form uses it)
  admin token   {order_site.ADMIN_TOKEN}

an order passphrase for the shop's Message to Buyers (or choose your own):  {passphrase}

then give the site its secrets (once; again whenever you change one), in PowerShell:
  $env:CLOUDFLARE_ACCOUNT_ID = "{site_config().get('account_id', '<your account id>')}"
  npx wrangler pages secret put ORDER_PASSPHRASE --project-name {site_config()['project']}
  npx wrangler pages secret put ADMIN_TOKEN --project-name {site_config()['project']}   (paste the admin token)
  npx wrangler pages secret put TURNSTILE_SECRET --project-name {site_config()['project']}   (from Cloudflare Turnstile)""")


# ---------------------------------------------------------------------------
# build
# ---------------------------------------------------------------------------
def load_order(oid):
    path = os.path.join(ORDERS, oid, 'order.json')
    if not os.path.exists(path):
        sys.exit(f'no order {oid!r}: expected {path}')
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def validate(order):
    """The gift's text, cleaned, plus warnings and errors for the order."""
    warnings, errors = [], []
    t = {}
    for role, label in (('hero', 'player'), ('partner', 'you'), ('pet', 'dog')):
        name = clean(order.get(role, {}).get('name', ''), f'{label} name', warnings)
        check_length(name, LIMITS['name'], f'{label} name', errors)
        t[role] = name
    for key in ('title', 'dedication', 'final_line'):
        t[key] = clean(order.get(key, ''), key, warnings)
        check_length(t[key], LIMITS[key], key, errors)
    memories = order.get('memories', [])
    for i, m in enumerate(memories):
        for part in ('title', 'caption'):
            v = clean(m.get(part, ''), f'memory {i + 1} {part}', warnings)
            check_length(v, LIMITS['memory_' + part], f'memory {i + 1} {part}', errors)
            t[f'memory{i + 1}_{part}'] = v
    t['memories'] = len(memories)
    sys.path.insert(0, TOOLS)
    import landmarks
    stops = stops_of(order)
    if order.get('stops') is not None and len(stops) != len(memories):
        errors.append(f'the order has {len(memories)} memories but {len(stops)} stops; it needs one stop per memory')
    errors += landmarks.check(stops)
    t['message'] = clean(order.get('message', ''), 'message', warnings)
    check_length(t['message'], LIMITS['message'], 'message', errors)
    if len({t['hero'].lower(), t['partner'].lower(), t['pet'].lower()}) < 3:
        warnings.append('two characters share a name, which reads oddly in the dialogue')

    # looks: make sure every choice (colours, hairstyles, clothes, pet) is known
    try:
        gift_looks(order)
    except ValueError as e:
        errors.append(str(e))
    sys.path.insert(0, TOOLS)
    import tiles
    theme = order.get('theme', 'summer')
    if theme not in tiles.THEMES:
        errors.append(f'unknown theme {theme!r} (there are {", ".join(tiles.THEMES)})')
    elif not os.path.exists(story_path(order)):
        errors.append(f'no story {story_name(order)!r}: expected {os.path.relpath(story_path(order), ROOT)}')
    return t, warnings, errors


def stops_of(order):
    """The order's stops (landmark ids, one per memory): its own, or for an
    order from before stops could be chosen, the classic walk's first few."""
    sys.path.insert(0, TOOLS)
    import landmarks
    if order.get('stops') is not None:
        return [str(s).strip().lower() for s in order['stops']]
    return landmarks.CLASSIC[:len(order.get('memories', []))]


def seed_of(order):
    """The seed the gift's village is generated from: the order's `seed`, or
    a number made from its id (the same every build)."""
    if order.get('seed') is not None:
        return int(order['seed'])
    return zlib.crc32(order['id'].encode()) % 100000


def story_name(order):
    """The story template the gift uses: its own, or its theme's."""
    return order.get('story') or THEME_STORY.get(order.get('theme', 'summer'), 'picnic')


def story_path(order):
    return os.path.join(STORIES, story_name(order) + '.txt')


def gift_looks(order):
    """The order's looks for make_art (see looks.py); ValueError for an unknown choice.
    People without a hairstyle or clothes (orders from before v2) get their role's defaults."""
    sys.path.insert(0, TOOLS)
    import looks
    return {
        'hero': looks.person(order.get('hero', {}), 'player', looks.HERO_DEFAULTS),
        'partner': looks.person(order.get('partner', {}), 'you', looks.PARTNER_DEFAULTS),
        'pet': looks.pet(order.get('pet', {})),
    }


def report(warnings, errors):
    for w in warnings:
        print(f'  warning: {w}')
    for e in errors:
        print(f'  ERROR: {e}')


def escape(value):
    return value.replace('\\', '\\\\').replace('\n', '\\n')


def write_gift_txt(text, path):
    keys = ['hero', 'partner', 'pet', 'title', 'dedication', 'final_line']
    keys += [f'memory{i}_{p}' for i in range(1, text['memories'] + 1) for p in ('title', 'caption')]
    keys.append('message')
    lines = ['# Written by tools/gift.py from order.json: edit that and rebuild instead.']
    lines += [f'{k}: {escape(text[k])}' for k in keys]
    with open(path, 'w', encoding='ascii', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')


def write_story_txt(order, text, path):
    """The gift's story template with its names and pronouns filled in."""
    sys.path.insert(0, TOOLS)
    import story
    names = {role: text[role] for role in story.ROLES}
    pronouns = {role: order.get(role, {}).get('pronouns') for role in story.ROLES}
    with open(story_path(order), encoding='ascii') as f:
        filled = story.expand(f.read(), names, pronouns, stops_of(order), order.get('theme', 'summer'))
    with open(path, 'w', encoding='ascii', newline='\n') as f:
        f.write(filled)


def make_assets(order, text, folder):
    """The template's assets, recoloured for this gift, with its memory cards,
    words, story and village (kept in village.json after the first build)."""
    sys.path.insert(0, TOOLS)
    import make_art
    assets = os.path.join(folder, 'assets')
    if os.path.isdir(assets):
        shutil.rmtree(assets)
    shutil.copytree(TEMPLATE_ASSETS, assets, ignore=shutil.ignore_patterns('*.aseprite', 'memories', 'maps'))
    photos = os.path.join(folder, 'photos')
    make_art.generate(assets=assets, photos_dir=photos, crops=order.get('crops', {}),
                      looks=gift_looks(order), theme=order.get('theme', 'summer'),
                      stops=stops_of(order), seed=seed_of(order),
                      keep_village=os.path.join(folder, 'village.json'))
    write_gift_txt(text, os.path.join(assets, 'gift.txt'))
    write_story_txt(order, text, os.path.join(assets, 'story.txt'))
    have = {os.path.splitext(f)[0] for f in os.listdir(photos) if f.startswith('memory')} if os.path.isdir(photos) else set()
    # after `done` the photos are gone: their pixel-art cards stand in for them
    cards = os.path.join(folder, 'cards')
    for f in sorted(os.listdir(cards)) if os.path.isdir(cards) else []:
        name = os.path.splitext(f)[0]
        if f.endswith('.png') and name not in have and os.path.exists(os.path.join(assets, 'memories', f)):
            shutil.copy(os.path.join(cards, f), os.path.join(assets, 'memories', f))
            have.add(name)
            print(f'  {name}: the card kept by gift.py done (the photo is deleted)')
    return assets, sorted(have)


def collect(assets):
    files = {}
    for dirpath, _, names in os.walk(assets):
        for n in names:
            full = os.path.join(dirpath, n)
            rel = os.path.relpath(full, assets).replace(os.sep, '/')
            with open(full, 'rb') as f:
                files[rel] = base64.b64encode(f.read()).decode('ascii')
    return files


def encrypt(payload, password):
    """AES-256-GCM with a PBKDF2-SHA256 key, as web/shell.html's decrypt() expects."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    import hashlib
    salt, iv = secrets.token_bytes(16), secrets.token_bytes(12)
    key = hashlib.pbkdf2_hmac('sha256', password.strip().lower().encode(), salt, PBKDF2_ITERATIONS, 32)
    data = AESGCM(key).encrypt(iv, payload, None)
    b64 = lambda b: base64.b64encode(b).decode('ascii')
    return {'salt': b64(salt), 'iv': b64(iv), 'iter': PBKDF2_ITERATIONS, 'data': b64(data)}


def stale_sources():
    """Game sources changed since the web build was made: a gift built now
    would carry the old game, which may not read the new assets."""
    built = os.path.getmtime(GAME_PAGE)
    sources = [os.path.join(ROOT, 'web', 'shell.html')]
    for dirpath, _, names in os.walk(os.path.join(ROOT, 'sdl3-demo')):
        sources += [os.path.join(dirpath, n) for n in names if n.endswith(('.cpp', '.h'))]
    return [os.path.relpath(p, ROOT) for p in sources if os.path.getmtime(p) > built]


def game_page(title, gift):
    if not os.path.exists(GAME_PAGE):
        sys.exit(f'{GAME_PAGE} is missing: build the web version first (see README, "Web build").')
    stale = stale_sources()
    if stale:
        sys.exit(f'the web build is older than {", ".join(stale[:3])}: rebuild it first (README, "Web build")')
    with open(GAME_PAGE, encoding='utf-8') as f:
        page = f.read()
    # the shell's <script id="gift-data"> holds this token (Emscripten
    # minifies the tag itself, so match the token alone)
    if page.count('__GIFT_DATA__') != 1:
        sys.exit(f'{GAME_PAGE} has no gift slot: rebuild it from the current web/shell.html')
    html_title = title.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    data = json.dumps(gift, separators=(',', ':')).replace('</', '<\\/')
    return page.replace('__GIFT_DATA__', data).replace('__GIFT_TITLE__', html_title)


def site_config():
    if not os.path.exists(DEPLOY_CONFIG):
        sys.exit(f'{DEPLOY_CONFIG} is missing; create it with {{"project": "...", "url": "https://....pages.dev"}}')
    with open(DEPLOY_CONFIG, encoding='utf-8') as f:
        return json.load(f)


def gift_url(order):
    return f'{site_config()["url"].rstrip("/")}/g/{order["slug"]}/'


def make_card(order, text, assets, path):
    """A printable A6 card (300 dpi): the three characters, a QR code that opens
    the game already unlocked, and the address and password to type by hand."""
    import qrcode
    from PIL import Image, ImageDraw, ImageFont
    W, H = 1240, 1748
    paper, ink, accent = (255, 248, 236), (43, 29, 42), (232, 106, 142)
    card = Image.new('RGB', (W, H), paper)
    d = ImageDraw.Draw(card)
    d.rectangle((30, 30, W - 31, H - 31), outline=accent, width=8)
    font = lambda size: ImageFont.load_default(size=size)

    def centred(y, s, size, fill=ink):
        f = font(size)
        while d.textlength(s, font=f) > W - 160 and size > 20:
            size -= 4
            f = font(size)
        d.text(((W - d.textlength(s, font=f)) / 2, y), s, font=f, fill=fill)

    centred(110, text['title'], 84, accent)
    centred(220, f'A little game for {text["hero"]}', 46)

    # the characters, first frame of each sprite, scaled up crisply
    with open(os.path.join(assets, 'sprites.txt')) as f:
        counts = {w[0]: int(w[1]) for w in (line.split() for line in f) if len(w) >= 2 and not w[0].startswith('#')}
    def frame(name):
        img = Image.open(os.path.join(assets, 'sprites', name + '.png')).convert('RGBA')
        fw = img.width // counts.get(name, 1)
        img = img.crop((0, 0, fw, img.height))
        return img.resize((img.width * 6, img.height * 6), Image.NEAREST)
    people = [frame('hero_walk_down'), frame('pet_sit'), frame('partner_sit')]
    gap = 40
    total = sum(p.width for p in people) + gap * 2
    x, base = (W - total) // 2, 640
    for p in people:
        card.paste(p, (x, base - p.height), p)
        x += p.width + gap

    url = gift_url(order)
    qr = qrcode.QRCode(border=2, box_size=10, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(f'{url}#p={order["password"]}')
    qr.make(fit=True)
    q = qr.make_image(fill_color=ink, back_color=paper).get_image().convert('RGB')
    q = q.resize((560, 560), Image.NEAREST)
    card.paste(q, ((W - 560) // 2, 720))
    centred(1300, 'Scan to play', 52, accent)
    centred(1390, url.replace('https://', ''), 34)
    centred(1450, f'Password: {order["password"]}', 40)
    centred(1580, f'With love from {text["partner"]}', 40)
    card.save(path, dpi=(300, 300))


def delivery_message(order, text, keepsake):
    until = dt.date.fromisoformat(order['online_until'])
    photos = '\nI delete your photos once you\'re happy with the gift.' if order['package'] == 'photos' else ''
    return f"""Hi! {text['hero']}'s game is ready. I hope they love it.

PLAY ONLINE
{gift_url(order)}
Password: {order['password']}
It works on phones (turn them sideways), tablets and laptops, and stays online until {until:%d %B %Y}.

ATTACHED
- {keepsake}: a copy to keep forever. Open it in any web browser, no internet or password needed.
- card.png: a printable card. Its QR code opens the game straight away, no typing needed.

HOW TO PLAY
Arrow keys or WASD to walk, Space to read on and look at things. On a phone, use the on-screen pad and the A button.
It takes about ten minutes to play through.

If anything looks wrong (a typo, a colour), reply here and I'll fix it.{photos}
"""


def cmd_build(args):
    order = load_order(args.id)
    folder = os.path.join(ORDERS, args.id)
    text, warnings, errors = validate(order)
    report(warnings, errors)
    if errors:
        sys.exit('fix order.json and build again')
    assets, photos = make_assets(order, text, folder)
    if order['package'] == 'photos' and len(photos) < len(order['memories']):
        print(f'  warning: photos package, but only {len(photos)} photos in {folder}/photos; the rest get drawn cards')

    out = os.path.join(folder, 'delivery')
    os.makedirs(out, exist_ok=True)
    files = collect(assets)
    keepsake = re.sub(r'[^A-Za-z0-9]+', '-', text['title'].replace("'", '')).strip('-') + '.html'
    for old in os.listdir(out):
        if old.endswith('.html'):
            os.remove(os.path.join(out, old))
    with open(os.path.join(out, keepsake), 'w', encoding='utf-8') as f:
        f.write(game_page(text['title'], {'files': files}))
    payload = json.dumps({'files': files}, separators=(',', ':')).encode()
    with open(os.path.join(out, 'online.html'), 'w', encoding='utf-8') as f:
        f.write(game_page(text['title'], {'enc': encrypt(payload, order['password'])}))
    make_card(order, text, assets, os.path.join(out, 'card.png'))
    with open(os.path.join(out, 'message.txt'), 'w', encoding='utf-8') as f:
        f.write(delivery_message(order, text, keepsake))
    size = os.path.getsize(os.path.join(out, keepsake)) / 1e6
    print(f'built {os.path.relpath(out, ROOT)}: {keepsake} ({size:.1f} MB), online.html, card.png, message.txt')
    print(f'next: play it through:  tools/.venv/Scripts/python tools/gift.py play {args.id} --auto')
    print(f'      then put it online:  tools/.venv/Scripts/python tools/gift.py publish {args.id}')


# ---------------------------------------------------------------------------
# play: serve the delivery folder and open it
# ---------------------------------------------------------------------------
def cmd_play(args):
    order = load_order(args.id)
    if args.desktop:
        if not os.path.exists(DESKTOP_EXE):
            sys.exit(f'{DESKTOP_EXE} is missing: build the desktop version first')
        cmd = [DESKTOP_EXE, '--assets', os.path.join(ORDERS, args.id, 'assets')] + (['--auto'] if args.auto else [])
        sys.exit(subprocess.call(cmd))
    out = os.path.join(ORDERS, args.id, 'delivery')
    page = 'online.html' if args.online else next(f for f in os.listdir(out) if f.endswith('.html') and f != 'online.html')
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=out)
    handler.log_message = lambda *a: None
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
    url = f'http://127.0.0.1:{server.server_port}/{page}' + ('?auto' if args.auto else '')
    print(f'playing {url}' + (f'  (password: {order["password"]})' if args.online else ''))
    print('Ctrl+C to stop')
    threading.Timer(0.5, webbrowser.open, [url]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


# ---------------------------------------------------------------------------
# publish: one gift at a time, to R2 (served at /g/<slug>/ by functions/g/)
# ---------------------------------------------------------------------------
def order_ids():
    if not os.path.isdir(ORDERS):
        return []
    return sorted(o for o in os.listdir(ORDERS) if os.path.exists(os.path.join(ORDERS, o, 'order.json')))


def publish_problem(oid, order):
    """Why this gift shouldn't go online as built, or None."""
    folder = os.path.join(ORDERS, oid)
    page = os.path.join(folder, 'delivery', 'online.html')
    if not os.path.exists(page):
        return f'not built yet:  gift.py build {oid}'
    if os.path.getmtime(os.path.join(folder, 'order.json')) > os.path.getmtime(page):
        return f'order.json changed after the last build:  gift.py build {oid}'
    message = os.path.join(folder, 'delivery', 'message.txt')
    if os.path.exists(message):
        with open(message, encoding='utf-8') as f:
            if gift_url(order) not in f.read():
                return (f'built for another address (its card and message do not use {gift_url(order)}; '
                        f'tools/deploy.json changed since):  gift.py build {oid}')
    for other in order_ids():
        if other != oid and load_order(other).get('slug') == order['slug']:
            return (f'{other} has the same slug ({order["slug"]}), so one gift would replace the other. Give one a '
                    f'new slug and password in its order.json (if neither has been delivered), and build it again.')
    return None


def cmd_publish(args):
    sys.path.insert(0, TOOLS)
    import order_site
    if not args.ids and not args.all:
        sys.exit('which gift?  gift.py publish <id> [<id> ...]   (or --all for every live gift)')
    base = args.url or site_config()['url']
    ids = order_ids() if args.all else args.ids
    today, failed = dt.date.today(), 0
    for oid in ids:
        order = load_order(oid)
        if dt.date.fromisoformat(order['online_until']) < today:
            print(f'  {oid}: past its online_until ({order["online_until"]}), left offline')
            continue
        problem = publish_problem(oid, order)
        if problem:
            if args.all and problem.startswith('not built'):
                continue
            print(f'  {oid}: {problem}')
            failed += 1
            continue
        with open(os.path.join(ORDERS, oid, 'delivery', 'online.html'), 'rb') as f:
            data = f.read()
        out = order_site.admin(base, 'PUT', f'gifts/{order["slug"]}', data, {
            'Content-Type': 'text/html; charset=utf-8', 'X-Online-Until': order['online_until'],
            'X-Order-Id': oid, **({'X-Replace': 'yes'} if args.replace else {})}, exit_on_error=False)
        if out.get('error'):
            print(f'  {oid}: not published: {out["error"]} ({out.get("status")})')
            failed += 1
            continue
        print(f'  {oid}: {"replaced" if out.get("replaced") else "published"} at {gift_url(order)} '
              f'({len(data) / 1e6:.1f} MB, online until {order["online_until"]})')
    if failed:
        sys.exit(f'{failed} gift(s) not published')


def cmd_unpublish(args):
    sys.path.insert(0, TOOLS)
    import order_site
    slug = args.id if args.slug else load_order(args.id)['slug']
    out = order_site.admin(args.url or site_config()['url'], 'DELETE', f'gifts/{slug}')
    print(f'{args.id}: taken offline ({slug})' if out.get('removed') else f'{args.id}: was not online ({slug})')


def cmd_done(args):
    """After delivery: keep the photos' pixel-art cards, delete the photos here,
    and delete the order's envelope from the site (it holds the photos too),
    keeping its lock so the order number can't send another. Run it again if
    the site step fails; what's already done is skipped."""
    order = load_order(args.id)
    folder = os.path.join(ORDERS, args.id)
    photos = os.path.join(folder, 'photos')
    have = sorted(f for f in os.listdir(photos) if f.startswith('memory')) if os.path.isdir(photos) else []
    if have:
        if not os.path.exists(os.path.join(folder, 'delivery', 'online.html')):
            sys.exit(f'{args.id} is not built yet: build, play, publish and deliver it first')
        memories = os.path.join(folder, 'assets', 'memories')
        keep = []
        for f in have:
            name = os.path.splitext(f)[0]
            card = os.path.join(memories, name + '.png')
            if not os.path.exists(card) or os.path.getmtime(card) < os.path.getmtime(os.path.join(photos, f)):
                sys.exit(f'{name}: its card is older than its photo, so the gift was built before this photo '
                         f'came in. Build it again (gift.py build {args.id}), check it, then run done.')
            keep.append((name, card))
        cards = os.path.join(folder, 'cards')
        os.makedirs(cards, exist_ok=True)
        for name, card in keep:
            shutil.copy2(card, os.path.join(cards, name + '.png'))
        shutil.rmtree(photos)
        print(f'  {args.id}: kept {len(keep)} card(s) in {os.path.relpath(cards, ROOT)}, deleted {len(have)} photo(s)')
    else:
        print(f'  {args.id}: no photos here')
    if order.get('etsy_order'):
        sys.path.insert(0, TOOLS)
        import order_site
        out = order_site.admin(args.url or site_config()['url'], 'DELETE', f'orders/{order["etsy_order"]}')
        gone = 'deleted the order from the site' if out.get('removed') else 'the order was already gone from the site'
        print(f'  {args.id}: {gone}' + (', still locked' if out.get('locked') else ''))
    with open(os.path.join(folder, 'done.txt'), 'w', encoding='utf-8') as f:
        f.write(f'{dt.date.today().isoformat()}: photos deleted after delivery (gift.py done)\n')


# What rebuilds an order, and all a backup keeps: no photos (the site still has
# them until `done`, and `fetch` gets them back), and nothing a build makes.
BACKUP_FILES = ('order.json', 'village.json', 'done.txt')
BACKUP_NAME = 'pixel-gift-orders.backup'
BACKUP_PATH = re.compile(r'[\w-]+/(order\.json|village\.json|done\.txt|cards/[\w-]+\.png)')


def cmd_backup(args):
    """Every order's order.json, village.json, done.txt and kept cards, zipped
    and sealed with the shop's public key, so only order-key.pem opens it, to
    one file in a folder (remembered after the first time). Each backup
    replaces the last, so an order deleted here leaves the next backup too."""
    import io
    import zipfile
    sys.path.insert(0, TOOLS)
    import order_site
    setting = os.path.join(order_site.KEY_DIR, 'backup-folder.txt')
    folder = args.folder
    if not folder and os.path.exists(setting):
        folder = open(setting, encoding='utf-8').read().strip()
    if not folder:
        sys.exit('where to? gift.py backup <folder>, e.g. a OneDrive folder (remembered after this)')
    folder = os.path.abspath(folder)
    if not os.path.isdir(folder):
        sys.exit(f'{folder} does not exist: make it first')
    if not os.path.exists(order_site.PRIVATE_KEY):
        sys.exit(f'{order_site.PRIVATE_KEY} is missing, so a backup could not be checked (or opened)')
    if args.folder:
        with open(setting, 'w', encoding='utf-8') as f:
            f.write(folder + '\n')

    buf, ids, count = io.BytesIO(), [], 0
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for oid in sorted(os.listdir(ORDERS)) if os.path.isdir(ORDERS) else []:
            src = os.path.join(ORDERS, oid)
            if not os.path.isfile(os.path.join(src, 'order.json')):
                continue
            ids.append(oid)
            for name in BACKUP_FILES:
                if os.path.isfile(os.path.join(src, name)):
                    z.write(os.path.join(src, name), f'{oid}/{name}')
                    count += 1
            cards = os.path.join(src, 'cards')
            for name in sorted(os.listdir(cards)) if os.path.isdir(cards) else []:
                if name.endswith('.png'):
                    z.write(os.path.join(cards, name), f'{oid}/cards/{name}')
                    count += 1
    data = buf.getvalue()
    envelope = order_site.seal(data)
    # proof the backed-up key opens it, before it replaces the last good one
    if order_site.unseal(envelope) != data:
        sys.exit('the backup did not open again with the private key; the old backup is untouched')
    path = os.path.join(folder, BACKUP_NAME)
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump({'what': 'pixel-gift orders, sealed with order-key.pem (gift.py restore)',
                   'made': dt.datetime.now().isoformat(timespec='seconds'), 'orders': len(ids), **envelope}, f)
    os.replace(path + '.tmp', path)
    print(f'backed up {len(ids)} orders ({count} files, {len(data) // 1024 + 1} KB zipped) to {path}')
    print(f'  {", ".join(ids)}')
    print(f'  only {order_site.PRIVATE_KEY} opens it: gift.py restore "{path}"')


def cmd_restore(args):
    """Puts orders back from a backup. An order already here is left alone
    (move its folder aside first to restore it)."""
    import io
    import zipfile
    sys.path.insert(0, TOOLS)
    import order_site
    with open(args.file, encoding='utf-8') as f:
        envelope = json.load(f)
    z = zipfile.ZipFile(io.BytesIO(order_site.unseal(envelope)))
    names = z.namelist()
    bad = [n for n in names if not BACKUP_PATH.fullmatch(n)]
    if bad:
        sys.exit(f'not a gift.py backup (unexpected {bad[0]!r}); nothing restored')
    restored, skipped = [], []
    for oid in sorted({n.split('/')[0] for n in names}):
        dest = os.path.join(ORDERS, oid)
        if os.path.exists(dest):
            skipped.append(oid)
            continue
        for n in names:
            if n.startswith(oid + '/'):
                out = os.path.join(ORDERS, *n.split('/'))
                os.makedirs(os.path.dirname(out), exist_ok=True)
                with open(out, 'wb') as f:
                    f.write(z.read(n))
        restored.append(oid)
    print(f'backup made {envelope.get("made", "?")}')
    print(f'restored {len(restored)}: {", ".join(restored) or "none"}')
    if skipped:
        print(f'already here, left alone: {", ".join(skipped)}')
    if restored:
        print('next: gift.py fetch (gets back the photos of orders not yet done), then build and play each one; '
              'gift.py publish --all puts every gift back online')


def cmd_alerts(args):
    """A phone alert when an order form comes in, through ntfy (ntfy.sh: free,
    no account; its app is on Android and iOS). The site's function posts to
    the ALERT_URL secret. A topic's name is all it takes to read it, so it's
    long and random, and the alert says nothing about the order anyway."""
    sys.path.insert(0, TOOLS)
    import order_site
    if args.test:
        out = order_site.admin(args.url or site_config()['url'], 'POST', 'alert')
        if not out.get('sent'):
            sys.exit(f'not sent after {out.get("attempts", 1)} tries: {out.get("status", "")} {out.get("why") or ""}'
                     + ('\n(429 is ntfy.sh\'s rate limit, which without a token counts Cloudflare\'s shared IPs: '
                        'set ALERT_TOKEN, see gift.py alerts)' if out.get('status') == 429 else ''))
        tries = out.get('attempts', 1)
        print('sent: a test alert should be on your phone now' + (f' (after {tries} tries)' if tries > 1 else ''))
        return
    topic = 'pixel-gift-' + ''.join(secrets.choice('abcdefghjkmnpqrstuvwxyz23456789') for _ in range(24))
    config = site_config()
    print(f"""a new topic for order alerts (or keep the one you have):  {topic}

1. On your phone, install the ntfy app and subscribe to that topic (server ntfy.sh).
2. Give the site its address, in PowerShell:
     $env:CLOUDFLARE_ACCOUNT_ID = "{config.get('account_id', '<your account id>')}"
     npx wrangler pages secret put ALERT_URL --project-name {config['project']}
   and paste:  https://ntfy.sh/{topic}
3. So alerts don't hit ntfy.sh's rate limit (429): make a free account at ntfy.sh, create an
   access token (Account, Access tokens), and give it to the site the same way:
     npx wrangler pages secret put ALERT_TOKEN --project-name {config['project']}
   Without a token, ntfy.sh counts requests by IP, and Cloudflare's IPs are shared.
4. gift.py deploy (Pages may only pick up a new secret with a new deployment).
5. gift.py alerts --test""")


def cmd_gifts(args):
    """What's online, next to what's here."""
    sys.path.insert(0, TOOLS)
    import order_site
    online = {g['slug']: g for g in order_site.admin(args.url or site_config()['url'], 'GET', 'gifts')}
    local = {}
    for oid in order_ids():
        slug = load_order(oid).get('slug')
        if slug:
            local[slug] = oid
    today = dt.date.today().isoformat()
    print(f'{len(online)} gift(s) online')
    for slug, g in sorted(online.items(), key=lambda x: x[1].get('id') or ''):
        notes = []
        if (g.get('online_until') or '9999') < today:
            notes.append(f'expired (its link answers 410):  gift.py unpublish --slug {slug}')
        oid = local.get(slug)
        if not oid:
            notes.append('no order folder here for it: restore orders/ from the backup')
        else:
            page = os.path.join(ORDERS, oid, 'delivery', 'online.html')
            built = dt.datetime.fromtimestamp(os.path.getmtime(page), dt.timezone.utc) if os.path.exists(page) else None
            if built and built > dt.datetime.fromisoformat(g['at'].replace('Z', '+00:00')):
                notes.append(f'rebuilt since it was published:  gift.py publish {oid}')
        print(f'  {g.get("id") or "?":24} /g/{slug}/  until {g.get("online_until")}' + ''.join(f'\n      {n}' for n in notes))
    for slug, oid in sorted(local.items(), key=lambda x: x[1]):
        order = load_order(oid)
        if slug not in online and order.get('online_until', '') >= today and \
                os.path.exists(os.path.join(ORDERS, oid, 'delivery', 'online.html')):
            print(f'  {oid:24} built but not online:  gift.py publish {oid}')


# ---------------------------------------------------------------------------
# deploy: the site itself (landing page, order form, privacy note, functions)
# -> Cloudflare Pages. Gifts are not part of it: see publish.
# ---------------------------------------------------------------------------
def landing_page(config):
    """The landing page, with the Etsy link from deploy.json (or without the
    Etsy buttons while there's none)."""
    with open(os.path.join(LANDING, 'index.html'), encoding='utf-8') as f:
        page = f.read().replace('__SITE_URL__', config['url'].rstrip('/'))
    etsy = config.get('etsy_url')
    keep, drop = ('etsy', 'noetsy') if etsy else ('noetsy', 'etsy')
    page = re.sub(rf'<!--{drop}-->.*?<!--/{drop}-->', '', page, flags=re.S)
    page = page.replace(f'<!--{keep}-->', '').replace(f'<!--/{keep}-->', '')
    return page.replace('__ETSY_URL__', (etsy or '').replace('&', '&amp;').replace('"', '&quot;'))


def cmd_deploy(args):
    config = site_config()
    if os.path.isdir(SITE):
        shutil.rmtree(SITE)
    shutil.copytree(LANDING, SITE, ignore=shutil.ignore_patterns('index.html'))
    with open(os.path.join(SITE, 'index.html'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(landing_page(config))
    if not config.get('etsy_url'):
        print('  note: no "etsy_url" in tools/deploy.json, so the landing page has no Etsy button yet')
    sys.path.insert(0, TOOLS)
    import order_site
    import site_landing
    cast = site_landing.write_cast(os.path.join(SITE, 'landing'))
    print(f'landing page: {len(cast)} characters in the parade')
    form = os.path.join(SITE, 'order')
    os.makedirs(form)
    shutil.copy(ORDER_FORM, os.path.join(form, 'index.html'))
    for js in ('crypto.js', 'preview.js'):
        shutil.copy(os.path.join(ROOT, 'web', 'order', js), os.path.join(form, js))
    options = order_site.write_options(form, LIMITS, config.get('turnstile_site_key'))
    if not options['public_key']:
        print('  warning: no order key yet (gift.py keys), so the form cannot send orders')
    # the form's live preview must draw exactly what a build will
    import form_preview
    samples = form_preview.all_samples()
    if form_preview.check(options['preview'], samples):
        sys.exit("the order form's preview no longer matches the game's people (see above): "
                 'fix tools/form_preview.py before deploying')
    print(f"order form: its preview matches the build on {len(samples)} sample looks")
    os.makedirs(os.path.join(SITE, 'privacy'))
    shutil.copy(PRIVACY, os.path.join(SITE, 'privacy', 'index.html'))
    with open(PRIVACY, encoding='utf-8') as f:
        gaps = f.read().count('[to fill in')
    if gaps:
        print(f'  warning: the privacy note (web/privacy.html) still has {gaps} [to fill in] gaps')
    with open(os.path.join(SITE, 'robots.txt'), 'w') as f:
        f.write('User-agent: *\nDisallow: /g/\nDisallow: /order/\n')
    with open(os.path.join(SITE, '_headers'), 'w') as f:
        f.write('/order/*\n  X-Robots-Tag: noindex\n  Cache-Control: no-cache\n'
                '/landing/*\n  Cache-Control: public, max-age=3600\n'
                '/media/*\n  Cache-Control: public, max-age=86400\n')
    print('site: landing page, order form, privacy note (gifts go online on their own: gift.py publish)')
    if args.dry_run:
        print(f'dry run: the site is in {SITE}, not deployed')
        return
    wrangler = shutil.which('wrangler') or shutil.which('wrangler.cmd')
    cmd = [wrangler or 'npx', *([] if wrangler else ['wrangler']), 'pages', 'deploy', SITE,
           '--project-name', config['project'], '--branch', 'main', '--commit-dirty=true']
    # run from the repo, so the functions (functions/) and the R2 bindings
    # (wrangler.toml) go up with the site
    # the Cloudflare account to use, when the login can reach more than one
    env = {**os.environ, **({'CLOUDFLARE_ACCOUNT_ID': config['account_id']} if config.get('account_id') else {})}
    sys.exit(subprocess.call(cmd, cwd=ROOT, env=env, shell=os.name == 'nt' and not wrangler))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('import', help="turn the order form's text into orders/<id>/order.json")
    s.add_argument('file')
    s.add_argument('--id', help='order folder name (default: date and player name)')
    s.add_argument('--force', action='store_true', help='replace an existing order.json')
    s = sub.add_parser('build', help='make the delivery files for an order')
    s.add_argument('id')
    s = sub.add_parser('play', help='play a built order in the browser')
    s.add_argument('id')
    s.add_argument('--online', action='store_true', help='the encrypted online copy (asks for the password)')
    s.add_argument('--auto', action='store_true', help='autopilot: plays itself through')
    s.add_argument('--desktop', action='store_true', help='the desktop build instead of the browser')
    s = sub.add_parser('publish', help='put one gift (or several) online, without touching the others')
    s.add_argument('ids', nargs='*')
    s.add_argument('--all', action='store_true', help='every built gift still within its time online (a restore)')
    s.add_argument('--replace', action='store_true', help="take over a link that belongs to another order's id")
    s.add_argument('--url', help='the site (default: the url in tools/deploy.json)')
    s = sub.add_parser('unpublish', help='take one gift offline')
    s.add_argument('id', help="the order id (or, with --slug, the gift link's slug)")
    s.add_argument('--slug', action='store_true', help='id is a slug, for a gift with no order folder')
    s.add_argument('--url', help='the site (default: the url in tools/deploy.json)')
    s = sub.add_parser('done', help='after delivery: keep the cards, delete the photos here and the order on the site')
    s.add_argument('id')
    s.add_argument('--url', help='the site (default: the url in tools/deploy.json)')
    s = sub.add_parser('backup', help='an encrypted copy of what rebuilds every order (no photos), to a folder')
    s.add_argument('folder', nargs='?', help='where to keep it, e.g. a OneDrive folder (remembered after the first time)')
    s = sub.add_parser('restore', help="put orders back from a backup (orders already here are left alone)")
    s.add_argument('file', help=f'the backup ({BACKUP_NAME})')
    s = sub.add_parser('alerts', help='set up a phone alert for new order forms (--test sends one)')
    s.add_argument('--test', action='store_true', help='ask the site to send a test alert')
    s.add_argument('--url', help='the site (default: the url in tools/deploy.json)')
    s = sub.add_parser('gifts', help='list the gifts online, next to the orders here')
    s.add_argument('--url', help='the site (default: the url in tools/deploy.json)')
    s = sub.add_parser('deploy', help='publish the site: landing page, order form, privacy note (not gifts)')
    s.add_argument('--dry-run', action='store_true', help='build site/ but do not upload it')
    s = sub.add_parser('fetch', help='download new or changed orders from the order form')
    s.add_argument('--url', help='the site (default: the url in tools/deploy.json), e.g. http://127.0.0.1:8788 locally')
    s = sub.add_parser('lock', help='stop the buyer changing an order on the form')
    s.add_argument('id')
    s.add_argument('--url', help='the site (default: the url in tools/deploy.json)')
    s = sub.add_parser('keys', help="make the order form's key pair, admin token and a passphrase")
    s.add_argument('--force', action='store_true', help='replace an existing key pair (old orders become unreadable)')
    args = p.parse_args()
    {'import': cmd_import, 'build': cmd_build, 'play': cmd_play, 'deploy': cmd_deploy,
     'publish': cmd_publish, 'unpublish': cmd_unpublish, 'gifts': cmd_gifts, 'done': cmd_done, 'alerts': cmd_alerts,
     'backup': cmd_backup, 'restore': cmd_restore,
     'fetch': cmd_fetch, 'lock': cmd_lock, 'keys': cmd_keys}[args.cmd](args)


if __name__ == '__main__':
    main()
