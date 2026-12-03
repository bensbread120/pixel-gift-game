"""The order form's side of the site: what it offers, its keys, and fetching orders.

The buyer pays on Etsy, then fills in the order form (web/order/index.html, at
/order/ on the site) with their Etsy order number and the order passphrase from
the shop's Message to Buyers. The form encrypts their answers and photos in their
browser with this shop's public key and sends them to the site's order function
(functions/api/[[route]].js), which keeps them in Cloudflare R2. Only the private
key, which stays on this PC, can open them; Cloudflare only ever holds scrambled
data.

    gift.py keys        make the key pair, admin token and passphrase (once)
    gift.py deploy      writes the form's choices (options.js) and pictures from
                        the game's own files, so a new hairstyle or landmark
                        shows up on the form by itself
    gift.py fetch       downloads new or changed orders, decrypts them into orders/<id>/
    gift.py lock <id>   stops the buyer changing an order (do it when you start building)

Secrets live in ~/.pixel-gift/, never in the repo: order-key.pem (the private
key: back it up somewhere safe, as without it no order can be opened) and
admin-token.txt (what gift.py fetch shows the order function). The public key
is tools/order-key.pub.pem, committed: it's on the form for anyone to see.
"""
import base64
import json
import os
import secrets
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, 'tools')
KEY_DIR = os.path.join(os.path.expanduser('~'), '.pixel-gift')
PUBLIC_KEY = os.path.join(TOOLS, 'order-key.pub.pem')
if os.environ.get('PIXEL_GIFT_KEYS'):   # a separate set of keys, for testing
    KEY_DIR = os.environ['PIXEL_GIFT_KEYS']
    PUBLIC_KEY = os.path.join(KEY_DIR, 'order-key.pub.pem')
PRIVATE_KEY = os.path.join(KEY_DIR, 'order-key.pem')
ADMIN_TOKEN = os.path.join(KEY_DIR, 'admin-token.txt')

# What the form calls each theme (tiles.THEMES has the art).
THEME_LABELS = {'summer': 'Summer village', 'winter': 'Snowy village (Christmas)'}
PRONOUNS = [('she', 'she / her'), ('he', 'he / him'), ('they', 'they / them'), ('name', 'just their name')]
PACKAGES = [('basic', 'Basic', 'Drawn picture cards for your memories.'),
            ('photos', 'With photos', 'Your photos, turned into pixel art for each memory.')]
# The order form's version, sent with each order (gift.py fetch reads it).
FORM_VERSION = 2


# ---------------------------------------------------------------------------
# keys
# ---------------------------------------------------------------------------
def make_keys(words, force=False):
    """The key pair, the admin token and an order passphrase. Refuses to
    replace an existing private key unless forced: orders sent with the old
    public key could never be opened again."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    if os.path.exists(PRIVATE_KEY) and not force:
        sys.exit(f'{PRIVATE_KEY} already exists. A new key pair would make every order sent '
                 f'with the old one unreadable; use --force only if you mean that.')
    os.makedirs(KEY_DIR, exist_ok=True)
    key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    with open(PRIVATE_KEY, 'wb') as f:
        f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                  serialization.NoEncryption()))
    with open(PUBLIC_KEY, 'wb') as f:
        f.write(key.public_key().public_bytes(serialization.Encoding.PEM,
                                              serialization.PublicFormat.SubjectPublicKeyInfo))
    token = secrets.token_urlsafe(32)
    if not os.path.exists(ADMIN_TOKEN) or force:
        with open(ADMIN_TOKEN, 'w') as f:
            f.write(token)
    else:
        token = open(ADMIN_TOKEN).read().strip()
    passphrase = f'{secrets.choice(words)}-{secrets.choice(words)}'
    return token, passphrase


# ---------------------------------------------------------------------------
# opening an order
# ---------------------------------------------------------------------------
def _oaep():
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding
    return padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


def unseal(envelope):
    """An envelope -> the bytes in it. Only the private key opens one. A random
    AES-256-GCM key encrypts the data, and the shop's RSA key wraps that key
    (RSA-OAEP, SHA-256): what the form does in the browser (web/order/crypto.js)."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if envelope.get('v') != 1:
        raise ValueError(f'unknown envelope version {envelope.get("v")!r}')
    with open(PRIVATE_KEY, 'rb') as f:
        key = serialization.load_pem_private_key(f.read(), password=None)
    aes = key.decrypt(base64.b64decode(envelope['key']), _oaep())
    return AESGCM(aes).decrypt(base64.b64decode(envelope['iv']), base64.b64decode(envelope['data']), None)


def seal(data):
    """bytes -> an envelope like the form's, with the shop's public key, so
    only the private key opens it (gift.py backup)."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    with open(PUBLIC_KEY, 'rb') as f:
        public = serialization.load_pem_public_key(f.read())
    aes, iv = AESGCM.generate_key(bit_length=256), secrets.token_bytes(12)
    return {'v': 1, 'key': base64.b64encode(public.encrypt(aes, _oaep())).decode('ascii'),
            'iv': base64.b64encode(iv).decode('ascii'),
            'data': base64.b64encode(AESGCM(aes).encrypt(iv, data, None)).decode('ascii')}


def decrypt(envelope):
    """An order as the form sent it -> its payload (dict)."""
    return json.loads(unseal(envelope).decode('utf-8'))


# ---------------------------------------------------------------------------
# the order function's admin side
# ---------------------------------------------------------------------------
def admin(base, method, path, data=None, headers=None, exit_on_error=True):
    """Call the order function's admin side with the admin token; JSON back.
    `data` (bytes) is sent as the body, with any extra `headers`. With
    exit_on_error=False an HTTP error comes back as {'error': ..., 'status': code}."""
    if not os.path.exists(ADMIN_TOKEN):
        sys.exit(f'{ADMIN_TOKEN} is missing: run gift.py keys first')
    token = open(ADMIN_TOKEN).read().strip()
    req = urllib.request.Request(base.rstrip('/') + '/api/admin/' + path, method=method, data=data,
                                 headers={'Authorization': f'Bearer {token}', 'User-Agent': 'pixel-gift-fetch',
                                          **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        body = e.read().decode('utf-8', 'replace')[:300]
        if not exit_on_error:
            try:
                return {**json.loads(body), 'status': e.code}
            except ValueError:
                return {'error': body, 'status': e.code}
        sys.exit(f'{method} {path}: {e.code} {body}')


# ---------------------------------------------------------------------------
# the form's choices and pictures, from the game's own files
# ---------------------------------------------------------------------------
def _hex(rgba):
    return '%02x%02x%02x' % tuple(rgba[:3])


def _save(img, path, pad=1):
    """img cropped to what's drawn, with `pad` clear pixels round it. Returns
    where the saved picture's top-left was in img."""
    from PIL import Image
    box = img.getbbox()
    img = img.crop(box)
    out = Image.new('RGBA', (img.width + 2 * pad, img.height + 2 * pad), (0, 0, 0, 0))
    out.alpha_composite(img, (pad, pad))
    out.save(path)
    return [box[0] - pad, box[1] - pad]


def _first_frame(strip, frames):
    w = strip.width // frames
    return strip.crop((0, 0, w, strip.height))


def write_options(out_dir, limits, turnstile_site_key=None):
    """The form's choices (options.js) and a picture of each look, pet and
    landmark (img/), all from the game's files: looks.py, people.py, pets.py,
    content/landmarks/ and the themes. Pictures are at art scale; the form
    shows them big with pixelated scaling. Also the live preview's art
    (form_preview.py): `preview`, every part of a person, and `scene`, the
    backdrop for everyone together."""
    sys.path.insert(0, TOOLS)
    import form_preview
    import landmarks
    import looks
    import make_maps
    import people
    import pets
    import props
    import tiles
    img_dir = os.path.join(out_dir, 'img')
    os.makedirs(img_dir, exist_ok=True)

    def slug(s):
        return s.replace(' ', '-')

    def person(**look):
        base = {'skin': 'light', 'hair': 'light brown', 'outfit': 'blue', 'trousers': 'navy',
                'hairstyle': 'short', 'clothes': 'jumper'}
        p = looks.person({**base, **look}, 'preview', looks.HERO_DEFAULTS)
        strip, n = people.sprites(p, 'p')['p_walk_down']
        return _first_frame(strip, n)

    hairstyles, clothes, extras = [], [], []
    for h in looks.HAIRSTYLES:
        _save(person(hairstyle=h), os.path.join(img_dir, f'hair-{slug(h)}.png'))
        hairstyles.append({'id': h, 'img': f'img/hair-{slug(h)}.png'})
    for c in looks.CLOTHES:
        _save(person(clothes=c, hairstyle='bald'), os.path.join(img_dir, f'clothes-{slug(c)}.png'))
        clothes.append({'id': c, 'img': f'img/clothes-{slug(c)}.png'})
    for e in looks.EXTRAS:
        _save(person(extras=[e]), os.path.join(img_dir, f'extra-{slug(e)}.png'))
        extras.append({'id': e, 'img': f'img/extra-{slug(e)}.png',
                       'hat': people.EXTRAS[e][1] == 'hat'})   # one hat at a time

    pet_opts = {}
    for kind in looks.PETS:
        coats = looks.COATS[kind]
        opts = {}
        for name, pair in coats.items():
            sp = pets.sprites(kind, pair)
            stand = sp['pet_stand_down'][0]
            at = _save(stand, os.path.join(img_dir, f'pet-{kind}-{slug(name)}.png'))
            # at and frame: where the picture sits in the standing sprite, for
            # the form's scene of everyone together
            opts[name] = {'colours': [_hex(looks._base(pair[0])), _hex(looks._base(pair[1]))],
                          'img': f'img/pet-{kind}-{slug(name)}.png', 'at': at, 'frame': list(stand.size)}
        pet_opts[kind] = opts

    themes, marks = [], []
    prop_art = {t: props.sprites(t) for t in tiles.THEMES}
    for t in tiles.THEMES:
        strip, n = prop_art[t]['cottage_red']
        _save(_first_frame(strip, n), os.path.join(img_dir, f'theme-{t}.png'))
        themes.append({'id': t, 'label': THEME_LABELS.get(t, t), 'img': f'img/theme-{t}.png'})
    for lid in landmarks.available():
        place = landmarks.get(lid)
        main = place.layouts[0].items(make_maps.PROP_CHARS)[0][0][0]
        labels, imgs = {}, {}
        for t in tiles.THEMES:
            strip, n = prop_art[t][main]
            _save(_first_frame(strip, n), os.path.join(img_dir, f'landmark-{lid}-{t}.png'))
            labels[t] = place.label(t)
            imgs[t] = f'img/landmark-{lid}-{t}.png'
        marks.append({'id': lid, 'label': labels, 'img': imgs})

    colours = {
        'skin': {k: _hex(looks._base(v)) for k, v in looks.SKIN.items()},
        'hair': {k: _hex(looks._base(v)) for k, v in looks.HAIR.items()},
        'outfit': {k: _hex(looks._base(v)) for k, v in looks.OUTFIT.items()},
        'trousers': {k: _hex(looks._base(v)) for k, v in looks.TROUSERS.items()},
    }
    options = {
        'version': FORM_VERSION,
        'api': '/api',
        'limits': limits,
        'stops': landmarks.STOPS,
        'packages': [{'id': i, 'label': l, 'about': a} for i, l, a in PACKAGES],
        'themes': themes,
        'landmarks': marks,
        'hairstyles': hairstyles,
        'clothes': clothes,
        'extras': extras,
        'colours': colours,
        'pets': pet_opts,
        'pronouns': [{'id': i, 'label': l} for i, l in PRONOUNS],
        'preview': form_preview.parts(),
        'scene': form_preview.write_scenes(img_dir, tiles.THEMES),
        'defaults': {
            'hero': {**looks.HERO_DEFAULTS, 'skin': 'light', 'hair': 'ginger', 'outfit': 'pink'},
            'partner': {**looks.PARTNER_DEFAULTS, 'skin': 'light', 'hair': 'light brown', 'outfit': 'blue'},
        },
        'public_key': open(PUBLIC_KEY).read() if os.path.exists(PUBLIC_KEY) else None,
        'turnstile_site_key': turnstile_site_key,
    }
    with open(os.path.join(out_dir, 'options.js'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('// Written by tools/gift.py deploy from the game\'s files: edit those instead.\n')
        f.write('window.ORDER_OPTIONS = ' + json.dumps(options, indent=1) + ';\n')
    return options
