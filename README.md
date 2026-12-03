# pixel-gift-game

A personalised gift you can play: a small top-down adventure that works like a playable card. The hero is woken by their pet, follows it (very unreliably) through a village past three to six memories, and finds their partner waiting with a picnic and a message. Each gift swaps in its own names, words, looks (hairstyle, clothes, colours, the pet), photos, a landmark for each memory (the fountain, the duck pond, a sleeping dragon...) and a village of its own: generated for the gift, summer or snowy for Christmas.

The code in this repo carries a **placeholder story** (Alex, Sam and Biscuit the dog) and drawn placeholder memory cards. Real orders never get committed here.

It's written in C++20 with [SDL3](https://libsdl.org), [SDL3_image](https://github.com/libsdl-org/SDL_image) and [glm](https://github.com/g-truc/glm). It runs as a desktop app and in the browser (phone or laptop) through [Emscripten](https://emscripten.org), and deploys to Cloudflare Pages: one encrypted page per gift, behind a password.

## Controls

| | Keyboard | Touch (phones/tablets) |
|---|---|---|
| Start / next line of text | any key / Space, Enter, Z | tap anywhere |
| Move | arrow keys or WASD | d-pad, bottom left |
| Look at things | Space / Enter / Z / E | **A** button, bottom right |
| Back a page in the final message | Left / Backspace | tap the left side of the screen, or d-pad left |

The touch buttons appear after the first touch and hide again when a key is pressed. Phones play best in landscape.

**Testing shortcuts:** `1` toggles debug view (solid cells, the hero's collider, beat number). In debug view, `N` skips to the next part of the story and `F` turns on the autopilot (the hero follows the pet and taps through the text). The desktop build also takes `--start <label>` (`bedroom`, `living`, `village`, `stop1` … `stop6`, `field`, `ending`) and `--auto` on the command line, `--assets <dir>` to play a gift's assets (such as `orders/<id>/assets`) instead of the template's, and `--shot <file.png> [seconds]` saves a screenshot of the scene without the UI (after 1.5 s by default) and quits, which is handy for checking art changes. Screenshots step time at a fixed 60 Hz, so the same command always gives the same picture. In the browser, `?start=<label>` and `?auto` do the same.

**Reload (desktop):** `R` or `F5` reads every file again (art, maps, story and words) and carries on from the same point. Desktop builds read the repo's `assets/` folder directly, so the loop is: edit, run the `tools/make_*.py` script for what you changed (see *Changing the story, art and maps*), and press `R` in the running game.

## Making a gift (an order, start to finish)

One build of the game serves every gift. A gift is a folder of assets: the template's art recoloured, its memory cards, `gift.txt` with its names and words, and `story.txt`, the story with its names filled in. `tools/gift.py` makes that folder from an order and injects it into a copy of the web build.

1. **The buyer pays on Etsy, then fills in the order form** at `/order/` on the site (`web/order/index.html`), with their Etsy order number and the order passphrase from the shop's Message to Buyers. They choose everything there (looks, pronouns, the pet, the theme, 3 to 6 memories with a landmark each), write their words and, with photos, add one per memory. The form encrypts it all in their browser and sends it to the site's order function, which keeps it in Cloudflare R2; until you lock it, they can come back and change it (see *The order form*).
2. **Fetch it**, then check it's a real order:
   ```bash
   tools/.venv/Scripts/python tools/gift.py fetch
   ```
   A phone alert tells you when a form comes in, once it's set up (`gift.py alerts`, see *Deploying*); otherwise run `fetch` each morning. This brings every new or changed order here, decrypted, as `orders/<date>-<name>/order.json` (with the gift's link and password) and its photos, and warns about anything the game can't draw (emoji, accents) or that's too long. Match the Etsy order number to an order in Shop Manager (the passphrase keeps out strangers, not other buyers), then lock it so the buyer can't change it while you build: `gift.py lock <id>`. A changed order replaces `order.json` (the old one is kept as `order.json.bak`). A crop per photo (`"crops": {"memory1": [0.1, 0.2, 0.9, 0.9]}`) zooms in on the people. An order sent as text the old way (`tools/sample-order.txt`) still works: `gift.py import message.txt`.
3. **Build it**, and again after any fix to `order.json`:
   ```bash
   tools/.venv/Scripts/python tools/gift.py build <id>
   ```
   The first build lays out the gift's village and keeps it in `orders/<id>/village.json`; later builds use it again, so fixing a typo never moves the map (see *The village*). Output in `orders/<id>/delivery/`: `<Title>.html` (the offline copy: one file that opens from disk, no password), `online.html` (the same, encrypted), `card.png` (a printable A6 card with a QR code that opens the game already unlocked) and `message.txt` (the Etsy delivery message).
4. **Play it through** before delivering: `gift.py play <id> --auto` (autopilot), `--online` for the password page, `--desktop` for the native build.
5. **Publish it**: `gift.py publish <id>` puts that one gift online at its link, and nothing else on the site changes (see *Publishing gifts*). It refuses a gift whose `order.json` changed after the build, or that was built for another address.
6. **Deliver** through Etsy Messages (so Etsy has a record): send `message.txt` with the offline copy and the card attached.
7. **Then `gift.py done <id>`.** It keeps the photos' pixel-art memory cards in `orders/<id>/cards/`, deletes `orders/<id>/photos/`, and deletes the order from the site's R2 (its envelope holds the photos too), keeping the lock so that order number can't send another. The privacy note promises this. Later builds use the kept cards, so fixing a typo after delivery keeps the photo cards (a crop can't change any more). It refuses while a card is older than its photo (a gift built before the buyer's last change), and is safe to run again if the site step fails.

`orders/` holds buyers' names, words and photos, so it's never committed. **Back it up with `gift.py backup <folder>`** (a OneDrive folder, say; the folder is remembered, so afterwards it's just `gift.py backup`). Run it after each `fetch` and `done`. It writes one file, `pixel-gift-orders.backup`, holding every order's `order.json`, `village.json`, `done.txt` and kept cards, sealed with the shop's public key so only `~/.pixel-gift/order-key.pem` opens it; it checks the key opens it before replacing the last one. No photos and nothing a build makes: until `done` the site still has the photos, and `fetch` downloads them again for a restored order. Each backup replaces the last, so an order deleted here (two years on, or when a buyer asks) is gone from the backup at the next run, as the privacy note promises. To restore: `gift.py restore <file>` (orders already here are left alone), `gift.py fetch`, then build and play each one; `gift.py publish --all` puts every gift back online (the password and link of every gift are in its `order.json`).

**What a buyer can choose** is in `tools/looks.py`. For each person: a hairstyle (12, or bald), clothes (jumper, dress, hoodie, shirt, coat, Christmas jumper), extras (beard, glasses, beanie, Santa hat), and colours for skin (light, brown, deep), hair (8), top (10) and trousers (5). Every colour comes from the game's palette (see *The palette*), so a custom `#rrggbb` is mapped to the nearest choice, and names from before the palette still import (porcelain and medium become light, tan becomes brown, grey trousers become beige, a grey dog becomes turquoise). Any look works for either person, so nothing asks about gender. For the pet: dog or cat, and a coat. In `order.json` these are each person's `hairstyle`, `clothes`, `extras` (a list, or comma-separated), `skin`, `hair`, `outfit` (the top's colour) and `trousers`, and the pet's `kind` and `coat`. A person without `hairstyle` or `clothes` (orders from before v2) gets their role's old look: the player long wavy hair and a dress, the partner short hair and a jumper. The order form offers all of these, with a picture of each (see *The order form*). Text limits (what fits on screen) are `LIMITS` in `tools/gift.py`, also mirrored in the form.

**Stops:** a gift has 3 to 6 memories, and the buyer picks a landmark for each from `content/landmarks/` (the fountain, the big old tree, the sleeping dragon, the duck pond, the bakery stall, the possum in the hedge; each at most once). In `order.json` that's `"stops"`, one landmark id per memory in walking order: `["stall", "ducks", "tree", "critter"]`. The limits are `STOPS` in `tools/landmarks.py`. An order without `stops` (from before they could be chosen) walks the classic six, as many as it has memories. The form's text gives them as `Memory 1 landmark: stall`. `"seed"` picks the village's layout (else it comes from the order's id); set another and rebuild for a different one.

`order.json` can also say `"theme"`: `summer` (the default) or `winter`, the snowy Christmas village (see *Themes* below). Each theme has its own story (`THEME_STORY` in `gift.py`: `picnic.txt` for summer, `winter.txt` for winter); `"story": "picnic"` picks one by hand.

## Project layout

- **`sdl3-demo/`** holds the game source. The name is historical, from the demo the game grew out of. **The game has no content compiled in:** it reads everything from the gift's files at startup, so new sprites, tiles, props, maps and story lines never need it rebuilt.
  - `story.h`: reads `assets/story.txt` (every beat of the story) and `assets/gift.txt` (the names, title, dedication, memory captions, long message and final line).
  - `sdl3-demo.cpp`: the game. It covers characters, the pet's guiding, the story director, drawing and input, and uses SDL's callback entry points so the same code runs natively and in the browser. The scene is drawn 1:1 into a 384x288 texture, then scaled up to the window in one piece with SDL's pixel-art scaling. Everything in it snaps to the 2 px art grid (`snapArt` in `world.h`: one art pixel is 2x2 game pixels), camera, shadows and snowflakes included, so nothing sits half an art pixel off the tiles. They all round the same way: when the camera rounded down and the hero to the nearest pixel, walking made the hero shake an art pixel back and forth. The hero walks at 120 px/s, one art pixel a frame at 60 Hz, so the scenery scrolls evenly (at 100 it paused every sixth frame); the text and touch buttons go on top at the window's own resolution. (Drawing the tiles straight to the window at a scale like 2.6 made thin lines flicker across the screen while walking: tile edges fell between screen pixels and picked up a sliver of the next tile in `tiles.png`.) A character standing still uses `<name>_stand_<direction>` if the gift has one (the pets do), else the walk's first frame.
  - `world.h`: reads the ground kinds, props, sprites and maps, and does tile choice, collision and the pet's route-finding. The map format is at the top.
  - `ui.h`: the dialogue box, memory cards, the paged message, and the title card.
  - `input.h`: keyboard/touch input and the on-screen touch controls.
- **`content/stories/`** holds story templates: `picnic.txt` (summer; its format is at the top) and `winter.txt` (the same walk in the snow: hot chocolate at the end). Their `stops` line becomes the gift's stops, from the landmarks' own lines.
- **`content/landmarks/`** holds the landmarks a buyer can pick, one file each: its name on the form, the pet's lines (per theme), and its layouts, drawn as text (see *The village*). **`content/places/`** holds the set pieces every village has: `home` (the hero's cottage, where the walk starts) and `field` (the picnic).
- **`assets/`** holds the game's files, all generated: `tiles.png`, `sprites/`, `memories/`, `maps/`, plus the files that describe them, `ground.txt` (how each map character is drawn and whether it blocks), `sprites.txt` (frame counts), `props.txt` (what maps can place) and `story.txt`. Desktop builds read this folder directly; the build also copies it next to the exe. The web build carries none: `tools/gift.py` injects a gift's own copy.
- **`tools/`** has Python scripts that build all the art, the maps and the story (see below).
- **`art-src/palette.png`** is the game's palette: 17 colours, one swatch each. Every pixel the build writes is one of them, except photo memory cards (people may also use one extra brown, for skin). See *The palette*.
- **`art-src/pixellab/`** holds the PixelLab art everything is built from (committed), and `sources.json`, the PixelLab id of every piece (see *PixelLab art*).
- **`art-src/photos/`** holds memory photos (`memory1.jpg`, `memory2.jpg`, …) for a gift. It **isn't committed**; missing photos get a drawn placeholder card.
- **`art-src/sprites/`** holds hand-edited sprites that replace the generated ones (see below); it's empty now. **`art-src/sprites-v1/`** keeps the hand-edited trees and fountain from the original anniversary art (16 px, but not in the palette), unused.
- **`assets/gift.txt`**: the placeholder gift's names and words. Each order gets its own, written by `tools/gift.py`.
- **`web/shell.html`** is the page wrapped around the web build. It also holds the password gate and writes a gift's assets into the game's filesystem.
- **`web/order/`** is the buyer's order form: `index.html`, and `crypto.js`, which encrypts an order in the browser. **`web/privacy.html`** is the privacy note. **`web/site/`** is the landing page (`index.html`, `landing.js` for the parade and the montage), the shared bar and footer (`site.css`, used by every page) and `media/`, the montages.
- **`functions/api/[[route]].js`** is the site's order function (a Cloudflare Pages Function): it keeps orders in R2 and hands them to `gift.py fetch`, and takes gifts from `gift.py publish`. **`functions/g/[[path]].js`** serves each gift from R2. **`wrangler.toml`** names the Pages project and its two R2 buckets.
- **`tools/site_landing.py`** draws the landing page's parade from the game's art (at deploy). **`tools/make_montage.py`** (with `tools/capture_clip.mjs`) records short clips of a sample gift and cuts them into a video, for the Etsy listing and the landing page.
- **`tools/order_site.py`** is the order form's side of the tools: its keys, its choices and pictures (written at deploy), opening orders.
- **`tools/gift.py`** turns an order into a delivered gift (see *Making a gift*). `tools/looks.py` has the choices a buyer can make.

## Changing the story, art and maps

**Words:** a gift's words are in its `gift.txt` (for an order, edit `order.json` and rebuild it). The story every gift of a theme shares, every beat and line of dialogue, is a template in `content/stories/` (`picnic.txt`, `winter.txt`); `tools/make_story.py` fills in the placeholder gift's names into `assets/story.txt` (from `picnic.txt`), and `gift.py build` does the same for each order with its theme's story. A template's `stops` line becomes one stop per chosen landmark (`story.stops_text()`): the pet goes there, says the landmark's line, the memory card shows, and the pet says its line after; each landmark's `look` line becomes something to look at. Templates can use pronouns as well as names (`{partner.they}`, `{hero.their}`, ...), filled in from each person's choice. The built-in font is plain ASCII, so use straight quotes (`'`, `"`) and no emoji; `gift.py` cleans buyers' text.

**Art and maps** are built by scripts, so they can be tweaked and regenerated at any time. The art is drawn at **16 px to a tile and doubled** when it's written out (like the original anniversary game), so in the game a tile is 32x32 and one art pixel is 2x2 game pixels; the game's logical screen is 384x288, 12x9 tiles. Every pixel is a palette colour (*The palette*). It comes from PixelLab art kept in `art-src/pixellab/` (see *PixelLab art*). (From Nov 26 to 28 the art was 32 px drawn 1:1; it was too detailed and lost the pixel look.) The scripts need Python 3 and Pillow, installed into a local virtual environment once:

```bash
python -m venv tools/.venv
tools/.venv/Scripts/python -m pip install -r tools/requirements.txt     # Windows
# tools/.venv/bin/python -m pip install -r tools/requirements.txt       # Linux/macOS
```

Then regenerate whichever part you changed, and press `R` in the running desktop game (no rebuild needed):

```bash
tools/.venv/Scripts/python tools/make_art.py     # assets/tiles.png, sprites/, memories/, ground.txt, sprites.txt
tools/.venv/Scripts/python tools/make_maps.py    # assets/maps/*.txt, props.txt
tools/.venv/Scripts/python tools/make_story.py   # assets/story.txt
```

- `tools/make_art.py`: builds everything below into `assets/` for the template's placeholder gift, maps included (`gift.py` calls its `generate()` with each order's looks and theme). It also turns `art-src/photos/memoryN.*` into the pixel-art memory cards (one photo pixel is one art pixel, 116x92, in 24 colours picked from each photo: in the palette's 17, faces went flat and blue photos turned purple), and draws a placeholder card for any memory without a photo. `upscale()` puts every image on the palette and doubles it. `CROPS` zooms in on a photo. To try a theme on the desktop, generate into a copy of `assets/` (`make_art.generate(assets='<dir>', theme='winter')` from Python) and run the game with `--assets <dir>`.
- `tools/people.py`: the hero and the partner, put together like a paper doll (see *How people are made*).
- `tools/pets.py`: the pet: dog or cat, walking, standing still, sitting (the dog pants, the cat gives a little mew now and then: a few pixels drawn on the seated frame) and curled up asleep, in any coat. A coat is a recolour along the buyer's ramp, step for step. `scrub()` paints over colours PixelLab added that shouldn't be there (the dog's teal collar, which from behind read as a blue line across its head). A walk can be put together from chosen frames (`steps` in `KINDS`): walking towards the camera, PixelLab's dog spread its ears like wings on two of its four steps, so it walks on the two good steps of a gentler try (`walk_s`, `stride` 0.7) and their mirror images.
- `tools/palette.py`: the palette (*The palette*): snapping any image to it, ramps for buyer colours, and a step lighter or darker for shading drawn in code.
- `tools/recolour.py`: colour helpers (Lab, the classes' recolour, snow under a prop).
- `tools/tiles.py`: the ground tiles, by theme. `GROUND` says what each map character means (its tiles, whether it blocks, whether the pet prefers it). Most ground comes from PixelLab corner tilesets, which `blob_tiles()` turns into the game's 47 blob autotiles (see *PixelLab art*). Water keeps only PixelLab's banks: the water itself is one seamless 16 px surface drawn in code (`water_surface`, colours in `WATER_LOOK`), the same in every tile, with a one-pixel shadow along every bank, so edges and corners all match; its second frame slides the little wave crests a pixel and moves the glints. Fences, bridges, walls, the floorboards, stairs and the doormat are drawn in code, and so is what lies on the snow in winter (drifts, dry grass, twigs, bird tracks, rose hips), the frosty meadow (`frosty_meadow`: snow with a tuft or two, its tiles picked at random, see `ground()`) and the snow on fences and windows. Busy PixelLab ground is calmed per tileset: `SWAP` (a colour for another), `CALM` (most small specks removed) and `SPRINKLE` (a few pebbles on plain ground). The summer lawn is drawn in code the way the anniversary game drew its grass (`LAWN`, `lawn()`): plain green with a lime speck here and there and two or three little "v" tufts a tile (two deep-teal blades either side of a lime one), three or four on the tufty patches (map character `'`, plain snow in winter). It replaces PixelLab's grass (flat green with lime dots in a grid) in every summer tileset too (`LAWN_SETS`, `regrass()`): the grass pixels of each corner tile are found by flood fill from its grass corners, and get specks but no tufts (a tuft cut in half where a bank tile is put together would show), so the grass along paths, water, hedges and the field matches the open lawn.
- `tools/props.py`: trees, buildings, landmarks and furniture (PixelLab objects, cropped), plus the other frames of animated props (fountain shimmer, or glints on the frozen one; the dragon breathing, its body swelling while its head stays still, set per dragon in `DRAGONS`; the duck bobbing), the things drawn in code (the rug, the pet's "!", the dragon's snores, the heart, the birds, the gingham or tartan blanket, 3x3 tiles), objects PixelLab drew too small for their footprint made bigger (`ENLARGE`: Scale2x three times, sampled down to the size wanted, outline thinned back to one pixel; the bookshelf, sofa, fountains, big tree, Christmas tree and dragons), and `bed_sleeping`, the bed with the hero's own head on the pillow. The animal in the hedge at stop 6 is the `critter` prop: a possum in summer, a deer in the snow (`THEMES`).
- `tools/make_maps.py`: `PROPS` lists what maps can place (sprite, footprint, flags) and `PROP_CHARS` their letters. The bedroom and living room are drawn by hand as text grids; their rugs are flat props (`RUGS`). The village comes from `village.py`, for the gift's stops and seed (the template's own `assets/` gets the classic six and `TEMPLATE_SEED`).
- `tools/village.py`: generates the village (see *The village*). `village.py fountain,ducks,stall 42 out.png` draws one as coloured cells for a quick look; `village.py test 200 sheet.png` makes 200 at random, checks every one and reports failures.
- `tools/landmarks.py`: reads `content/landmarks/` and `content/places/` (the file format is at its top), and holds `STOPS` (how many, repeats allowed or not) and `CLASSIC` (the old village's six).
- `tools/story.py`: fills in a story template's names and pronouns, and writes out its stops; used by `make_story.py` and `gift.py`.
- **Hand-edited sprites** go in `art-src/sprites/`. A PNG there named after a sprite (for example `pet_sit.png`) is used in place of the generated one, so re-running `make_art.py` never overwrites it. It's at art scale (half the game's size) and in the palette; `make_art.py` doubles it. To get a starting copy of the current art, run `tools/.venv/Scripts/python tools/make_art.py --export pet_sit hero_walk_down`. A strip's width must divide evenly into its frame count (listed in `assets/sprites.txt`). Otherwise any size works: characters are drawn bottom-centred on their tile, so a taller or wider sprite just sticks out further. Keep `.aseprite` source files next to the PNGs if you like, since only the `.png` is read. A hand-edited person or pet sprite replaces it for every gift, whatever its looks, so hand-edit props rather than people.
- `tools/preview.py`: contact sheets for checking: `preview.py sprites sheet.png` (every built sprite) and `preview.py people sheet.png` (every hairstyle on every outfit, to catch clashes; about 20 s).

### How people are made

Every person starts from one base body (PixelLab state `Idle`: bald, white t-shirt, grey shorts). Each outfit, hairstyle and extra is a PixelLab *state* of that body, so they all share its head and proportions. A person's sprite is:

1. **an outfit's frames**: its body, clothes and bald head in each pose (walking front, back and side; sitting). Walking left is walking right mirrored;
2. **the base's head**, pasted over each frame's own head (found by matching), so faces, hair and extras line up in every frame;
3. **a face**: neutral, blink, happy (eyes shut, for lying down and sleeping) or surprised, drawn onto the front head (`face()`);
4. **hair and extras**: each is cut from its state as the pixels that differ from the bald base (`layer()`), plus head pixels it takes away (`erased()`). Beard and glasses go under the hair, hats over it; under a hat, hair that would poke out above the brim is dropped and big hair is tucked in (`TUCK_UNDER_HATS`);
5. **colours**: each pixel gets a class (skin, blush, hair, top, bottom, outline or fixed) and each class moves onto the buyer's *ramp*, a few palette colours from light to dark (`looks.py`). Skin, top and trousers step along the ramp by how much lighter or darker each shade is than the main one (`palette.ramp_fn`); hair by share of its pixels (`HAIR_BANDS`: the lightest fifth is the highlight, the darkest the shadow), so every hairstyle in one colour looks equally dark; everything else snaps to the nearest palette colour. Outfits are drawn green on top and blue below so the two can be told apart; the blush on the cheeks is a palette colour picked for each skin (`BLUSH_ON`).

Sitting cross-legged on the ground is drawn in code (`seated_body`), as the original game drew it: the standing front view down to the belt, sat on a band of crossed legs in the trousers' (or skirt's) colour with the feet showing. PixelLab's sitting poses read as crouching at this size. Lying down is the standing front view with its eyes shut (on a mat or in bed, seen from above, that reads as lying). Sprites are 24x32 at art scale (48x64 in the game), the figure about 18x30, with the feet on the bottom row. A new hairstyle or extra is one PixelLab state, nothing else; a new outfit is a state plus its poses (see *PixelLab art*). Then add a line to `HAIRSTYLES`, `OUTFITS` or `EXTRAS` in `people.py`.

### Themes

A theme is new art on the same maps: `tiles.THEMES` and `props.THEMES` pick which tilesets and objects it uses for the same map characters and prop names. On top of that a set piece can add props in one theme only (`decor` in `content/places/home.txt`: the snowman by the front door), a landmark has lines per theme, have snow fall outdoors (`weather`, which `make_art.py` writes to `ground.txt`), and has its own story (`THEME_STORY` in `gift.py`).

- **`summer`**: the green village, a picnic on gingham in a wheat field.
- **`winter`**: the same village in snow, for Christmas: sandy paths, a cold stream, a frosty meadow, a snowy hedge; every tree, cottage and landmark redrawn in snow (wreaths on the doors, icicles, a frozen fountain that glints, a garland on the stall, a snowy dragon); a decorated Christmas tree for the big tree, a deer in the hedge for the possum; a snowman by the front door; poinsettias indoors and snow at the windows; snow falling; tartan for the picnic. Things drawn in code know the theme by `'snow'` in `tiles.THEMES` and `FROZEN` and `BLANKET` in `props.py`.

`winter` is Christmassy, so it's wrong for a January or Valentine's gift. A plain winter theme would need the cottages, stall and lamppost without wreaths and garlands (about 30 generations) and a snowy oak in place of the Christmas tree (5 more).

### The village

Every gift's village is generated for it (`tools/village.py`), from its stops and a seed, so no two gifts share a map. The hero's cottage and the picnic field are set pieces at either end (`content/places/`); between them a trail winds past each stop's landmark in turn.

1. **Sites.** Home, each landmark in walking order, then the field, each placed a short walk from the one before in a direction that keeps changing (never straight back; three the same way in a row is unlikely), with room between all of them. Each takes one of its layouts, or its mirror image, with its way in facing the site before it where it can.
2. **The trail.** Each stretch runs from one site's way out to the next one's way in: the cheapest route across smooth noise, which runs straight at least two cells before turning and pays extra for long straight runs, so it winds (`NOISE_*`, `TURN`, `LONG_RUN`, `STRAIGHT`). Stretches keep 7 cells from each other (2 of grass, 3 of trees, 2 of grass) and 5 from other sites, so trees always stand between two bits of trail and the pet can't cut across the grass; the cells just outside every port are kept free for its own stretch.
3. **Ground.** Forest everywhere, 2 cells of grass either side of the trail, each site's ground and props.
4. **A stream**, in about 60% of villages: it crosses the trail once, straight across a straight stretch (where the trail becomes a bridge), and wanders off to the map's edge on both sides. A landmark that `takes stream` (the ducks) has it run into its pond instead, so the ducks join the stream when it's there and bring their own pond when it isn't. A landmark brings whatever ground it needs (the pond, the hedge, the rocks, the fence) in its layout.
5. **Decoration:** flowers, patches of tufty grass, wildflowers in the field.
6. **A check:** the pet's route between every pair of stops, found as the game finds it, keeps to the trail (at most a few steps off it, onto each stop's spot). A layout that fails any step is laid out again, from where the random numbers have got to, so the village still depends only on the seed.

A gift keeps its village: the first build writes it to `orders/<id>/village.json`, and later builds use that file while the stops, seed and theme are unchanged. So once a gift is delivered, a rebuild (a typo fixed, a colour changed) never moves its map, even if the generator or a landmark's layout has changed since. Delete the file, or change `seed`, for a new layout. The template's `assets/` isn't kept: it's regenerated each time.

**Adding a landmark:** a file in `content/landmarks/` (copy one; the format is at the top of `tools/landmarks.py`), with its name, the pet's lines (`say` on arriving, `after` the memory, `look` for looking at it; each can have a winter version), and one or more layouts. A layout is two grids the same size: the ground (map characters, with the trail drawn as `=` running out of two edges, 2 cells wide) and the props (prop letters from `PROP_CHARS` on each footprint's top-left cell, and `+` where the pet stops). Leave a free cell between the pet's spot and the landmark, and room above a tall sprite (the tree's branches, a cottage's roof): the grids are the landmark's own clearing, and the trail never enters it. Then run `village.py test 200` to check it fits. A new prop needs its art (*PixelLab art*) and a line in `PROPS`, `PROP_CHARS` and `props.THEMES`.

### The palette

Every pixel of a gift except the photo memory cards is one of the 17 colours in `art-src/palette.png` (decided Nov 28), named in `tools/palette.py` (cream, mint, teal, deep teal, navy, indigo, blue, gold, orange, pink, red, plum, rose, sand, lime, green, ink). PixelLab draws most art straight in the palette (its `palette` option); whatever isn't is snapped to the nearest colour. People alone may also use one more brown, `umber` (`PEOPLE_ONLY`), because on the palette's deepest skin colour, plum, dark eyes vanished. The one exception on screen is the game's see-through shadows and window light, which mix with whatever is under them.

A buyer's colour choice is a ramp: a few palette colours from light to dark and which one is the main colour (`looks.py`). So there are three skin tones (light, brown, deep) and no neutral grey: grey hair is silver-white, and the blue-grey coat is called turquoise. To check a build, `palette.on_palette(image)` (with `people=True` for people's sprites).

### PixelLab art

The sprites and tiles were generated with [PixelLab](https://pixellab.ai) through its MCP server (Claude can call it), and are kept in `art-src/pixellab/`, so building never needs PixelLab. `art-src/pixellab/sources.json` lists every piece by its PixelLab id; after adding or regenerating art there, add it to `sources.json` and download it:

```bash
tools/.venv/Scripts/python tools/fetch_pixellab.py            # everything
tools/.venv/Scripts/python tools/fetch_pixellab.py people     # one source
```

Downloads need no login: each id is the key to its own files. What we learned making the current set:

Everything is drawn at 16 px to a tile and in the palette: pass the palette's 17 colours as `palette` wherever a tool takes it.

- **People** are one character group, id `ede41bec-cb9e-4e5e-b344-c63aa04b42ae` (the bald base, made with `create_character`, v3, size 32, low top-down, low detail: the figure comes out about 18x30). Make a new hairstyle, outfit or extra with `create_character_state` on that id (10 generations), describing only the change and "everything else the same, same pose", e.g. *"same bald person, now with a chin-length medium brown bob haircut with a straight fringe..."*. Hair in **medium brown**; outfits with a **plain bright green** top and **plain blue** trousers (or tights); shoes and accessories in their own colours. Name the state `hair_...`, `outfit_...` or `extra_...`; the download folder takes that name. People aren't drawn in the palette (the v3 base can't be), so their hues still tell skin, hair, top and trousers apart; `people.py` puts them on the palette.
- **Poses:** animate each outfit state with `animate_character`, **`mode="skeleton-v3"`**, `template_animation_id="walking-4-frames"`, south, north and east, named `walk` (9 generations). That's all an outfit needs: sitting is drawn in code (`seated_body`), since PixelLab's sit (`move` `sit`, and v3 "sits down cross-legged") came out as a crouch at this size. The library has moves for later poses: `sit_seat` (a bench), `wave`, `kneel`, `eat` (a mug); a hug or holding a present needs poses written by hand (the first call without poses returns the format, free).
- **Pets** are `create_character_pro_flash` with `template_id` `dog` or `cat`, **20x20** (stored at 32x32; at 24x24 they came out about three quarters of a person's height, too big), with the palette (6 generations), animated with skeleton-v3 and the palette: `walk-4-frames` (south, north, east), and custom `move` `sit` and `move` `sleep` (each needs an `action_description` too, e.g. *"sitting down"*, *"curling up asleep"*; 3 generations each). Standing still uses the character's own rotations (free; `fetch_pixellab.py` downloads south, east and north). The open mouth is drawn in code. Coats are recoloured step for step along each class's palette colours (`coat` in `KINDS`), so draw one clear two-tone coat. At 20x20 the first cat came out no smaller than at 24 and the 16x16 one was a mess; *"small kitten, compact little body, short tail"* at 20x20 gave one the dog's size (about 18x15 side on, the dog 21x15). PixelLab has no bird or lizard template: those need a drawn sprite turned into a character with `mode="pro"` (10-25 generations) and v3 animations.
- **Ground** is `create_topdown_tileset`, `mode="pro"`, `tile_size=16`, `view="low top-down"`, low detail, flat shading, with the palette (15 generations), chained so every set of a theme shares one ground tile (`upper_base_tile_id` / `lower_base_tile_id` = the grass base `46cfaa9c-1798-4fe1-85c3-727d74a6c451` in summer, the snow base `c26401ad-e9b3-4b60-b8f6-efe94b724a81` in winter). `transition_size=0.25` gives the raised bank along paths and water; the hedge is a tileset with the hedge as the raised upper terrain; the meadow is flat. `blob_tiles(name, margin, region)` turns a set into the game's 47 blob autotiles (`auto8` in `ground.txt`: the game looks at all eight neighbours): each tile is four 8 px quarters cut from the corner tile whose boundary runs the right way, offset so the bank sits `margin` px inside the cell; an inner corner is cut round the middle of a three-corner tile. What we learned: "cobbled path" came out as speckled noise at 16 px, so ask for a flat, plain path; PixelLab's ground tends to be speckled, so `tiles.py` calms it (`SWAP`, `CALM`, `SPRINKLE`); the frosty meadow was a dense carpet of stems and is drawn in code instead; the floor is drawn in code too.
- **Props** are `create_object_pro_flash`, `n_directions=1`, `view="low top-down"`, with the palette (5 generations), described as "for a top-down farming RPG ... no ground beneath, simple chunky pixel art with a dark outline" (buildings: "the building fills the canvas, the building only with no ground around it"). Pass the base person's south view as `style_image` on canvases of 32x32 and up (it has to fit inside). Canvas sizes used: small props 16x16 to 16x32, trees 24x32 (pine 16x32), the big tree 64x80, the Christmas tree 48x72, cottages 64x64 (at 48x48 they came out too small for their 3x2 footprint), fountain and stall 48x48, dragon 64x48, bed 24x40 (`view="high top-down"`), sofa and table 32x20, snowman 24x32. Animals in the scenery are sized against the pets: the possum is 20x20 (at 32x32 it came out bigger than the dog; at 16x16 a muddle), the deer 32x32 with the person as `style_image` (about 20x29, as tall as a person). PixelLab leaves a margin, so the drawing often comes out well short of the canvas: the bookshelf, sofa, fountains, big tree, Christmas tree and dragons did, and are enlarged in code (`ENLARGE` in `props.py`) instead of generated again. Winter props are made fresh from text, not edits of the summer ones: a gift only ever shows one theme, and the footprints are the maps'. **Watch for isometric results** on boxy things: ask for *"seen straight from the front and slightly above, the front face flat and square to the viewer, symmetrical, not isometric, not angled"*. The rug's red body came back transparent (taken for background), so the rug is drawn in code.
- **Animating props:** `animate_object` (v3, 1-2 generations) redraws the whole object on every frame, so faces, horns and snow shift about: tried for the dragon's breathing and the old possum, and both wobbled. Small loops like those are drawn in code (`props.py`) instead.
- **Limits:** at most 10 jobs at once (more are refused, so queue in waves); generations come from the monthly allowance (5,000 on the current plan). `wait_for_jobs` waits without polling.

## Native (desktop) build

You need a C++20 compiler and **CMake 3.24+**.

- **Windows:** Visual Studio 2022 or newer with the *Desktop development with C++* workload.
- **Linux:** GCC 13+ or Clang 17+, plus SDL's build dependencies (see below).

The first configure downloads SDL3 3.4.14, SDL3_image 3.4.4 and glm 1.0.3 and builds them, which takes a few minutes. If CMake can find installed copies of these libraries it uses them instead, which is much faster.

### Windows

```powershell
# Fast: use prebuilt SDL dev packages (SDL3-devel-3.4.14-VC.zip and
# SDL3_image-devel-3.4.4-VC.zip from the SDL release pages, extracted to C:\dev)
cmake -S . -B build -D CMAKE_PREFIX_PATH="C:/dev/SDL3-3.4.14;C:/dev/SDL3_image-3.4.4;C:/dev/glm-1.0.3-VC"
# ...or drop the -D to download and build them instead
cmake --build build
.\build\sdl3-demo\Debug\sdl3-demo.exe
```

Add `--config Release` to the build command for an optimised build in `build\sdl3-demo\Release\`.

In Visual Studio, use **File → Open → Folder…** on the repo root, pick the **x64 Debug** preset, choose **sdl3-demo.exe** as the startup item and press F5. To use the prebuilt libraries there, add `CMAKE_PREFIX_PATH` to a preset in a `CMakeUserPresets.json` (not committed).

### Linux

```bash
sudo apt install build-essential cmake ninja-build pkg-config \
  libx11-dev libxext-dev libxrandr-dev libxcursor-dev libxfixes-dev libxi-dev \
  libxss-dev libxtst-dev libxkbcommon-dev libwayland-dev libdecor-0-dev \
  libegl1-mesa-dev libgl1-mesa-dev libgles2-mesa-dev libdrm-dev libgbm-dev \
  libasound2-dev libpulse-dev libpipewire-0.3-dev libdbus-1-dev libudev-dev

cmake -S . -B build -G Ninja -D CMAKE_BUILD_TYPE=Debug
cmake --build build
./build/sdl3-demo/sdl3-demo
```

## Web build (Emscripten)

### 1. Install emsdk (once)

Use the same version as CI (6.0.13):

```bash
git clone https://github.com/emscripten-core/emsdk.git
cd emsdk
./emsdk install 6.0.13      # emsdk.bat on Windows
./emsdk activate 6.0.13
```

### 2. Build

Load the Emscripten environment in each new terminal, then configure with `emcmake`:

```bash
# Linux/macOS/Git Bash
source /path/to/emsdk/emsdk_env.sh
# Windows PowerShell:  C:\path\to\emsdk\emsdk_env.ps1   (cmd: emsdk_env.bat)

emcmake cmake -S . -B build-web -G Ninja     # Ninja or Makefiles; not a Visual Studio generator
cmake --build build-web
```

On Windows, Ninja comes with Visual Studio. If `ninja` isn't on your PATH, add `C:\Program Files\Microsoft Visual Studio\<version>\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja`, or use a *Developer PowerShell for VS*.

The web build always downloads and statically links its libraries, so it never picks up system packages. It defaults to Release. The output is one file, `build-web/sdl3-demo/index.html` (about 1.3 MB), with the wasm embedded (`-sSINGLE_FILE`) and **no assets**: it's the same for every gift, and on its own it only says it has no gift in it. Changing the code or the shell triggers a relink on the next build. **Rebuild it after any change to `sdl3-demo/` or `web/shell.html`**: every gift carries a copy of it, and new assets can need the new game (`auto8` ground and snow did), so `gift.py build` refuses to use a web build older than its sources. Gifts built earlier keep the game they were built with, and the new game still reads their assets.

### 3. Test locally

Build a gift into it first. `tools/sample-order.txt` is a made-up order (with an emoji and curly quotes, to test the clean-up): `gift.py import tools/sample-order.txt --id sample` (`tools/sample-order-4-stops.txt` is one with four memories and a landmark for each), then `gift.py build sample`. Then open the offline copy straight from disk, or play it with `tools/gift.py play <id>`, which serves it on localhost. `?auto` plays it through by itself.

To try it on your phone, make sure the phone is on the same Wi-Fi and serve the delivery folder with `python -m http.server 8000 --bind 0.0.0.0`. Then open `http://<your-PC's-LAN-IP>:8000/<file>.html`. Windows may ask to let Python through the firewall. The password page needs https (or localhost) to unlock, so test it on the phone after deploying. If you want to test touch on desktop, Chrome DevTools' device toolbar (Ctrl+Shift+M) emulates it.

## The order form

The buyer pays on Etsy for a package (Basic, or With photos: the Etsy variations, since they change the price), then fills in the form at `/order/`. The listing and the shop's **Message to Buyers** (Shop Manager, Settings: it's on the buyer's receipt and confirmation email; digital items have their own, on their Downloads page) give the link, the **order passphrase** and a "fill in by" date. Only buyers see that message, so the passphrase keeps out anyone who just saw the listing; the Etsy order number ties the answers to an order.

- **Its choices come from the game's own files.** `gift.py deploy` writes `order/options.js` and a picture of every hairstyle, outfit, extra, pet coat, landmark and theme (`order_site.write_options()`), from `looks.py`, `people.py`, `pets.py`, `content/landmarks/` and the themes, with `STOPS` and `LIMITS`. A new hairstyle or landmark appears on the form at the next deploy, with nothing in the form to edit.
- **A live preview, exactly as the game draws it.** Each person walks on the spot beside their choices (a bar across the top of the section on phones), with buttons to turn them round, and the hairstyle, clothes and extras tiles show that person with each one. Near the end, everyone stands together outside the player's cottage, in the chosen theme (snow falls in the winter one), with their names. The browser can't run `people.py`, so `tools/form_preview.py` gives it every part of a person (each outfit's walk, the hair under each hat, the beard, glasses and hats) with each pixel's colour, or its class and step along the buyer's colour ramp; `web/order/preview.js` only stacks the parts and looks the colours up. Deploy then draws 39 sample looks both ways and **stops if one pixel differs** from `people.sprites()`, so a change to how people are drawn can't leave the form showing something the build won't make (`tools/.venv/Scripts/python tools/form_preview.py check --all` runs it on its own). The scene is home's first layout (`content/places/home.txt`), drawn as the engine draws it, split into what stands behind and in front of everyone. Without the preview's art in `options.js`, the form works as before, with the fixed picture tiles.
- **It saves as they go** (in their browser, photos included where there's room), so they can leave and come back.
- **Photos are shrunk in the browser** to 1200 px before they're sent, which also drops the GPS position and camera details phones store in them.
- **It encrypts everything before sending.** `crypto.js` makes a fresh AES-256-GCM key, encrypts the order with it, and wraps the key with the shop's RSA public key (RSA-OAEP, SHA-256). Cloudflare only ever stores that envelope; only the private key on your PC opens it (`order_site.decrypt()`).
- **The order function** (`functions/api/[[route]].js`) checks the order number looks right, the passphrase matches, and the bot check passed (Cloudflare Turnstile, when set up), keeps one envelope per order number in R2 (a new one replaces it), and refuses changes once the order is locked. `POST /api/status` tells the form whether an order has been sent or locked. `gift.py fetch`, `lock` and `done` use its admin side, with the admin token (`done` deletes the envelope and keeps the lock).
- **A phone alert when a form comes in.** When the site has an `ALERT_URL` secret, each accepted send posts "A new order form came in" (or "was changed") there, with nothing from the order: no names, no order number. It uses [ntfy](https://ntfy.sh) (free, no account, an app for Android and iOS); the topic's long random name is what keeps it private. A failed alert never fails the buyer's send. Without an account, ntfy.sh rate-limits by IP, and Cloudflare's outgoing IPs are shared with other sites, so alerts sometimes got a 429 (Dec 2): the function sends a free ntfy.sh account's access token (`ALERT_TOKEN`) when it has one, and tries a 429 twice more. `gift.py alerts` makes a topic and prints the steps; `gift.py alerts --test` asks the site to send one and shows ntfy's reply if it fails.
- **Secrets stay off the repo.** The private key and admin token are in `~/.pixel-gift/` (`gift.py keys` makes them; **back up the private key**: without it no order can be opened). The public key is `tools/order-key.pub.pem`, committed, since it's on the form for anyone to see. The passphrase, admin token and Turnstile secret are the site's secrets (below).
- **Later:** the function could check each order number against the shop's Etsy orders itself (Etsy's API lets an app read its own shop's orders, scope `transactions_r`) and read the package from the order, so the passphrase could go. Etsy's API can't send messages, so delivery stays by hand.

**Trying it locally:** make test keys somewhere else (`PIXEL_GIFT_KEYS=<folder>` makes every command use that folder instead of `~/.pixel-gift/`, including the public key), `gift.py deploy --dry-run` to build `site/`, put `ORDER_PASSPHRASE=...` and `ADMIN_TOKEN=...` in `.dev.vars` (not committed; `ALERT_URL=...` too, pointed at a local stand-in, to try alerts), then `npx wrangler pages dev site --port 8788` runs the site with the order function and a local R2. Fill in the form at `http://127.0.0.1:8788/order/`, then `gift.py fetch --url http://127.0.0.1:8788`. Delete the test order from `orders/` afterwards. To try publishing too, `gift.py publish <id> --url http://127.0.0.1:8788` (the local R2 starts empty), then open `http://127.0.0.1:8788/g/<slug>/`.

## Deploying

The site is on **Cloudflare Pages** (free plan, which allows commercial use; Vercel's free plan doesn't), project and address in `tools/deploy.json`. `tools/gift.py deploy` builds `site/` and uploads it with `wrangler pages deploy`, from the repo, so the functions and `wrangler.toml`'s R2 bindings go with it. **Gifts aren't part of a deploy**: each one is a file in R2, published on its own (below), so deploying never touches them.

| Path | What |
|---|---|
| `/` | the landing page (`web/site/`): the parade, the montages, how it works |
| `/order/` | the order form, with its choices and pictures |
| `/privacy/` | the privacy note (`web/privacy.html`) |
| `/api/...` | the order function (and the admin side `gift.py` uses) |
| `/g/<slug>/` | one gift, encrypted, served from R2 by `functions/g/[[path]].js` |

**The landing page** is plain HTML, CSS and a little JavaScript, with no build step. `deploy` copies `web/site/` to the root and fills in the site's address. It adds the "Order on Etsy" buttons once `tools/deploy.json` has an `"etsy_url"` (until then the page says the shop opens soon). It also draws the parade from the game's current art (`tools/site_landing.py`: who walks is `CAST` there). The montages in `web/site/media/` are committed. Each is a few short clips of a sample gift at real speed, cross-faded, stopping short of the ending so the gift keeps its surprises. The same run makes the Etsy listing video. Make them again after the art or story changes (needs Node and Chrome; about seven minutes each):
```bash
tools/.venv/Scripts/python tools/make_montage.py winter
tools/.venv/Scripts/python tools/make_montage.py summer
```
Each writes `web/site/media/montage-<name>.mp4` (768x576, about 1 MB), its poster `still-<name>.png`, and `listing/etsy-<name>.mp4` (1536x1152, for Etsy, which takes 5 to 15 seconds; `listing/` isn't committed). Which moments it shows is `MONTAGES` in the script, as times into the play-through; when the art, story or sample orders change, those move, and `make_montage.py survey sample-winter` writes contact sheets to pick them again. The clips are recorded on a stand-in clock, frame by frame, so they're smooth and the same every time; ffmpeg comes with `imageio-ffmpeg` in `tools/requirements.txt`. The page plays the video muted and looping while it's on screen; with motion turned off it waits with its controls showing.

## Publishing gifts

```bash
tools/.venv/Scripts/python tools/gift.py publish <id>       # put one gift online (again, after a rebuild)
tools/.venv/Scripts/python tools/gift.py gifts              # what's online, next to the orders here
tools/.venv/Scripts/python tools/gift.py unpublish <id>     # take one offline
tools/.venv/Scripts/python tools/gift.py publish --all      # every built gift still within its two years (a restore)
```

`publish` uploads `orders/<id>/delivery/online.html` to the `GIFTS` bucket as `gifts/<slug>.html`, through the order function's admin side (with the admin token, like `fetch`), with the order's id and `online_until` date. Only that file changes, so a mistake can't take other gifts down. It refuses to publish:
- a gift whose `order.json` changed after its build,
- one built for another address (the card's QR code wouldn't match),
- one whose slug another order here shares,
- and the function refuses a link that's already published for a different order (`--replace` takes it over).

After `online_until` the link shows a "time online is up" page (410) instead of the gift. `gift.py gifts` lists these, along with anything online that has no order folder here, and gifts rebuilt since they were published.

**How the password works:** there's no server code. Each gift's page holds its assets encrypted with AES-GCM, with a key made from the password (PBKDF2-SHA256, 300,000 rounds). The page asks for the password and decrypts in the browser, so Cloudflare only ever stores ciphertext, and the same file works on any static host. The slug is random (10 characters), so a gift can't be found without its link, and `robots.txt` and `X-Robots-Tag` keep gifts out of search engines. The QR code on the card carries the password after `#`, which browsers never send to the server, so scanning opens the game straight away. A correct password is remembered on that device.

The passwords are two words and a number, chosen to be easy to type on a phone. That's enough on top of a secret link for a gift, but not for anything sensitive.

**A deploy replaces the site, not the gifts:** Pages swaps in the new landing page, form and functions (and keeps old deploys for rollback in the dashboard). Gifts stay in R2 as they are. Keep `orders/` backed up (it's not in git): it's what every gift is rebuilt from.

**First time:**

1. `npx wrangler login`, then `npx wrangler pages project create <name> --production-branch main`, and put the name and its `https://<name>.pages.dev` address in `tools/deploy.json` (and the name in `wrangler.toml`) before building any orders (the address goes into each card's QR code).
2. The stores: switch R2 on first (dashboard, Storage & databases, R2, Overview: a checkout for the R2 subscription, free within its allowance; it has no hard spending cap), then `npx wrangler r2 bucket create pixel-gift-orders` and `npx wrangler r2 bucket create pixel-gift-gifts` (the names in `wrangler.toml`).
   **On your own domain** (a subdomain, e.g. `gifts.example.com`, while the domain's main site stays where it is): after a first deploy, add the subdomain under the Pages project's *Custom domains* first, then add a CNAME record `gifts` pointing at `<name>.pages.dev` wherever the domain's DNS is managed (for a domain on Vercel's nameservers, Vercel's Domains page, or `vercel dns add example.com gifts CNAME <name>.pages.dev`). When Pages shows it as Active, put `https://gifts.example.com` in `tools/deploy.json` before building real orders, and add it to the Turnstile widget's hostnames.
3. The order keys: `gift.py keys`. Back up `~/.pixel-gift/order-key.pem`, commit `tools/order-key.pub.pem`.
4. The bot check: add a Turnstile widget for the site's address in the Cloudflare dashboard, and put its site key in `tools/deploy.json` as `"turnstile_site_key"`.
5. The site's secrets: `npx wrangler pages secret put ORDER_PASSPHRASE --project-name <name>` (the passphrase `keys` suggested, or your own), the same for `ADMIN_TOKEN` (from `~/.pixel-gift/admin-token.txt`) and `TURNSTILE_SECRET`.
6. Fill in the gaps in `web/privacy.html` (`deploy` warns while any are left), then `gift.py deploy`, then `gift.py publish <id>` for each gift.
7. On Etsy: the shop's Message to Buyers (and the one for digital items) with the form's link, the passphrase and a "fill in by" date.
8. Order alerts: `gift.py alerts` makes a topic; subscribe to it in the ntfy app, put `https://ntfy.sh/<topic>` in the site's `ALERT_URL` secret and a free ntfy.sh account's access token in `ALERT_TOKEN`, deploy, then `gift.py alerts --test`.

## Notes for adding content

- **Images:** SDL_image is built with PNG support only, to keep the web build small. Everything in `assets/` is PNG or text.
- **Audio:** browsers keep audio muted until the page has had a tap, click or key press. The title screen provides that gesture, and SDL resumes its audio automatically after it. Adding sound needs `SDL_INIT_AUDIO` (plus SDL_mixer or `SDL_LoadWAV`). The game has no audio yet.
- **New source files:** add headers and `.cpp` files to `add_executable` in `sdl3-demo/CMakeLists.txt`.
- **Frame rate:** game logic uses delta time (capped at 50 ms per frame), so it runs the same at 60 Hz, 120 Hz, or after the tab has been hidden.
