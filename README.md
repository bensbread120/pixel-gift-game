# pixel-gift-game

A personalised gift you can play: a small top-down adventure that works like a playable card. The hero is woken by their pet, follows it (very unreliably) through a village past six memories, and finds their partner waiting with a picnic and a message. Each gift swaps in its own names, words, looks (hairstyle, clothes, colours, the pet), photos and village: summer, or snowy for Christmas.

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

1. **The buyer fills in the order form** at `/order/` on the site (`web/order/index.html`). It sends nothing: it makes a block of text that they paste into an Etsy message. Photos (for the *With photos* package) come attached to the same message.
2. **Import it.** Save the message text to a file, then:
   ```bash
   tools/.venv/Scripts/python tools/gift.py import message.txt
   ```
   This writes `orders/<date>-<name>/order.json`, with the gift's link and password, and warns about anything the game can't draw (emoji, accents) or that's too long. For photos, save them as `orders/<id>/photos/memory1.jpg` … `memory6.jpg`. A crop per photo (`"crops": {"memory1": [0.1, 0.2, 0.9, 0.9]}`) zooms in on the people.
3. **Build it**, and again after any fix to `order.json`:
   ```bash
   tools/.venv/Scripts/python tools/gift.py build <id>
   ```
   Output in `orders/<id>/delivery/`: `<Title>.html` (the offline copy: one file that opens from disk, no password), `online.html` (the same, encrypted), `card.png` (a printable A6 card with a QR code that opens the game already unlocked) and `message.txt` (the Etsy delivery message).
4. **Play it through** before delivering: `gift.py play <id> --auto` (autopilot), `--online` for the password page, `--desktop` for the native build.
5. **Deploy**: `gift.py deploy` publishes every gift that's still within its two years, plus the order form, to Cloudflare Pages (see *Deploying*).
6. **Deliver** on Etsy: send `message.txt` with the offline copy and the card attached. Then delete the buyer's photos (`orders/<id>/photos/`).

`orders/` and `site/` hold buyers' names, words and photos, so they're never committed. Back them up somewhere private: the password and link of every live gift are in `orders/<id>/order.json`.

**What a buyer can choose** is in `tools/looks.py`. For each person: a hairstyle (12, or bald), clothes (jumper, dress, hoodie, shirt, coat, Christmas jumper), extras (beard, glasses, beanie, Santa hat), and colours for skin, hair, top and trousers. Any look works for either person, so nothing asks about gender. For the pet: dog or cat, and a coat. In `order.json` these are each person's `hairstyle`, `clothes`, `extras` (a list, or comma-separated), `skin`, `hair`, `outfit` (the top's colour) and `trousers`, and the pet's `kind` and `coat`. A person without `hairstyle` or `clothes` (orders from before v2) gets their role's old look: the player long wavy hair and a dress, the partner short hair and a jumper. **The order form doesn't offer the new choices yet** (only the colours), so for now add them to `order.json` by hand. Text limits (what fits on screen) are `LIMITS` in `tools/gift.py`, also mirrored in the form.

`order.json` can also say `"theme"`: `summer` (the default) or `winter`, the snowy Christmas village (see *Themes* below). Each theme has its own story (`THEME_STORY` in `gift.py`: `picnic.txt` for summer, `winter.txt` for winter); `"story": "picnic"` picks one by hand. The order form doesn't offer the theme yet either.

## Project layout

- **`sdl3-demo/`** holds the game source. The name is historical, from the demo the game grew out of. **The game has no content compiled in:** it reads everything from the gift's files at startup, so new sprites, tiles, props, maps and story lines never need it rebuilt.
  - `story.h`: reads `assets/story.txt` (every beat of the story) and `assets/gift.txt` (the names, title, dedication, memory captions, long message and final line).
  - `sdl3-demo.cpp`: the game. It covers characters, the pet's guiding, the story director, drawing and input, and uses SDL's callback entry points so the same code runs natively and in the browser. The scene is drawn 1:1 into a 384x288 texture, then scaled up to the window in one piece with SDL's pixel-art scaling; the text and touch buttons go on top at the window's own resolution. (Drawing the tiles straight to the window at a scale like 2.6 made thin lines flicker across the screen while walking: tile edges fell between screen pixels and picked up a sliver of the next tile in `tiles.png`.) A character standing still uses `<name>_stand_<direction>` if the gift has one (the pets do), else the walk's first frame.
  - `world.h`: reads the ground kinds, props, sprites and maps, and does tile choice, collision and the pet's route-finding. The map format is at the top.
  - `ui.h`: the dialogue box, memory cards, the paged message, and the title card.
  - `input.h`: keyboard/touch input and the on-screen touch controls.
- **`content/stories/`** holds story templates: `picnic.txt` (summer; its format is at the top) and `winter.txt` (the same walk in the snow: the fountain frozen, a Christmas tree, hot chocolate at the end).
- **`assets/`** holds the game's files, all generated: `tiles.png`, `sprites/`, `memories/`, `maps/`, plus the files that describe them, `ground.txt` (how each map character is drawn and whether it blocks), `sprites.txt` (frame counts), `props.txt` (what maps can place) and `story.txt`. Desktop builds read this folder directly; the build also copies it next to the exe. The web build carries none: `tools/gift.py` injects a gift's own copy.
- **`tools/`** has Python scripts that build all the art, the maps and the story (see below).
- **`art-src/pixellab/`** holds the PixelLab art everything is built from (about 1.2 MB, committed), and `sources.json`, the PixelLab id of every piece (see *PixelLab art*).
- **`art-src/photos/`** holds memory photos (`memory1.jpg` … `memory6.jpg`) for a gift. It **isn't committed**; missing photos get a drawn placeholder card.
- **`art-src/sprites/`** holds hand-edited sprites that replace the generated ones (see below); it's empty now. **`art-src/sprites-v1/`** keeps the hand-edited trees and fountain from the old half-resolution art, unused.
- **`assets/gift.txt`**: the placeholder gift's names and words. Each order gets its own, written by `tools/gift.py`.
- **`web/shell.html`** is the page wrapped around the web build. It also holds the password gate and writes a gift's assets into the game's filesystem.
- **`web/order/index.html`** is the buyer's order form; **`web/site-index.html`** the site's front page.
- **`tools/gift.py`** turns an order into a delivered gift (see *Making a gift*). `tools/looks.py` has the choices a buyer can make.

## Changing the story, art and maps

**Words:** a gift's words are in its `gift.txt` (for an order, edit `order.json` and rebuild it). The story every gift of a theme shares, every beat and line of dialogue, is a template in `content/stories/` (`picnic.txt`, `winter.txt`); `tools/make_story.py` fills in the placeholder gift's names into `assets/story.txt` (from `picnic.txt`), and `gift.py build` does the same for each order with its theme's story. Templates can use pronouns as well as names (`{partner.they}`, `{hero.their}`, ...), filled in from each person's choice. The built-in font is plain ASCII, so use straight quotes (`'`, `"`) and no emoji; `gift.py` cleans buyers' text.

**Art and maps** are built by scripts, so they can be tweaked and regenerated at any time. The art is drawn **1:1, 32 px to a tile** (one image pixel is one game pixel; the game's logical screen is 384x288, 12x9 tiles), from PixelLab art kept in `art-src/pixellab/` (see *PixelLab art*). The scripts need Python 3 and Pillow, installed into a local virtual environment once:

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

- `tools/make_art.py`: builds everything below into `assets/` for the template's placeholder gift, maps included (`gift.py` calls its `generate()` with each order's looks and theme). It also turns `art-src/photos/memoryN.*` into the pixel-art memory cards (kept chunky: one photo pixel is 2x2 game pixels), and draws a placeholder card for any memory without a photo. `CROPS` zooms in on a photo. To try a theme on the desktop, generate into a copy of `assets/` (`make_art.generate(assets='<dir>', theme='winter')` from Python) and run the game with `--assets <dir>`.
- `tools/people.py`: the hero and the partner, put together like a paper doll (see *How people are made*).
- `tools/pets.py`: the pet: dog or cat, walking, standing still, sitting (the dog pants, the cat gives a little mew now and then) and curled up asleep, in any coat.
- `tools/recolour.py`: moves a class of pixels (skin, hair, top, a coat) to a new colour, keeping the art's own shading.
- `tools/tiles.py`: the ground tiles, by theme. `GROUND` says what each map character means (its tiles, whether it blocks, whether the pet prefers it). Most ground comes from PixelLab corner tilesets, which `blob_tiles()` turns into the game's 47 blob autotiles (see *PixelLab art*). Water keeps only PixelLab's banks: the water itself is one seamless 32 px surface drawn in code (`water_surface`, colours in `WATER_LOOK`), the same in every tile, with the same two-pixel shadow along every bank, so edges and corners all match; its second frame slides the little wave crests a pixel and moves the glints. Fences, bridges, walls, stairs and the doormat are drawn in code, and so is what lies on the snow in winter (drifts, dry grass, twigs, bird tracks, rose hips) and the snow on fences and windows.
- `tools/props.py`: trees, buildings, landmarks and furniture (PixelLab objects, cropped), plus the other frames of animated props (fountain shimmer, or glints on the frozen one; the dragon breathing, its body swelling while its head stays still; the duck bobbing; the possum blinking), the little extras drawn in code (the pet's "!", the dragon's snores, the heart, the birds, the gingham or tartan blanket), and `bed_sleeping`, the bed with the hero's own head on the pillow.
- `tools/make_maps.py`: `PROPS` lists what maps can place (sprite, footprint, flags). The bedroom and living room are drawn by hand as text grids; their rugs are flat props (`RUGS`). The village is laid out with helpers: clearings, the route with its grassy margins (how far the hero can stray), the stream, landmarks, and markers for the pet's stops. `DECOR` adds a theme's own props (the snowman by the front door in winter).
- `tools/story.py`: fills in a story template's names and pronouns; used by `make_story.py` and `gift.py`.
- **Hand-edited sprites** go in `art-src/sprites/`. A PNG there named after a sprite (for example `pet_sit.png`) is used in place of the generated one, so re-running `make_art.py` never overwrites it. It's 1:1 with the game. To get a starting copy of the current art, run `tools/.venv/Scripts/python tools/make_art.py --export pet_sit hero_walk_down`. A strip's width must divide evenly into its frame count (listed in `assets/sprites.txt`). Otherwise any size works: characters are drawn bottom-centred on their tile, so a taller or wider sprite just sticks out further. Keep `.aseprite` source files next to the PNGs if you like, since only the `.png` is read. A hand-edited person or pet sprite replaces it for every gift, whatever its looks, so hand-edit props rather than people.
- `tools/preview.py`: contact sheets for checking: `preview.py sprites sheet.png` (every built sprite) and `preview.py people sheet.png` (every hairstyle on every outfit, to catch clashes; about 20 s).

### How people are made

Every person starts from one base body (PixelLab state `Idle`: bald, white t-shirt, grey shorts). Each outfit, hairstyle and extra is a PixelLab *state* of that body, so they all share its head and proportions. A person's sprite is:

1. **an outfit's frames**: its body, clothes and bald head in each pose (walking front, back and side; sitting). Walking left is walking right mirrored;
2. **the base's head**, pasted over each frame's own head (found by matching), so faces, hair and extras line up in every frame;
3. **a face**: neutral, blink, happy (eyes shut, for lying down and sleeping) or surprised, drawn onto the front head (`face()`);
4. **hair and extras**: each is cut from its state as the pixels that differ from the bald base (`layer()`), plus head pixels it takes away (`erased()`). Beard and glasses go under the hair, hats over it; under a hat, hair that would poke out above the brim is dropped and big hair is tucked in (`TUCK_UNDER_HATS`);
5. **colours**: each pixel gets a class (skin, blush, brow, hair, top, bottom, outline or fixed) and each class moves to the buyer's colour. Outfits are drawn green on top and blue below so the two can be told apart; brows follow the hair; blush follows the skin, softer on deeper skin.

Lying down is the standing front view with its eyes shut (on a mat or in bed, seen from above, that reads as lying). Sprites are 48x56 with the feet on the bottom row. A new hairstyle or extra is one PixelLab state, nothing else; a new outfit is a state plus its poses (see *PixelLab art*). Then add a line to `HAIRSTYLES`, `OUTFITS` or `EXTRAS` in `people.py`.

### Themes

A theme is new art on the same maps: `tiles.THEMES` and `props.THEMES` pick which tilesets and objects it uses for the same map characters and prop names. On top of that a theme can add a few props to a map (`DECOR` in `make_maps.py`), have snow fall outdoors (`weather`, which `make_art.py` writes to `ground.txt`), and has its own story (`THEME_STORY` in `gift.py`).

- **`summer`**: the green village, a picnic on gingham in a wheat field.
- **`winter`**: the same village in snow, for Christmas: cobbled paths, a cold stream, a frosty meadow, a snowy hedge; every tree, cottage and landmark redrawn in snow (wreaths on the doors, icicles, a frozen fountain that glints, a garland on the stall, a snowy dragon); a decorated Christmas tree where the big tree stands; a snowman by the front door; poinsettias indoors and snow at the windows; snow falling; tartan for the picnic. Things drawn in code know the theme by `'snow'` in `tiles.THEMES` and `FROZEN`, `BLANKET` and `SNOW_UNDER` in `props.py`.

`winter` is Christmassy, so it's wrong for a January or Valentine's gift. A plain winter theme would need the cottages, stall and lamppost without wreaths and garlands (about 30 generations) and the snowy oak in place of the Christmas tree (`bigtree_snow`, already made).

### PixelLab art

The sprites and tiles were generated with [PixelLab](https://pixellab.ai) through its MCP server (Claude can call it), and are kept in `art-src/pixellab/`, so building never needs PixelLab. `art-src/pixellab/sources.json` lists every piece by its PixelLab id; after adding or regenerating art there, add it to `sources.json` and download it:

```bash
tools/.venv/Scripts/python tools/fetch_pixellab.py            # everything
tools/.venv/Scripts/python tools/fetch_pixellab.py people     # one source
```

Downloads need no login: each id is the key to its own files. What we learned making the current set:

- **People** are one character group, id `a4f3fd2c-e085-469f-8be1-63c7ccbc5c54` (the bald base, made with `create_character`, v3, 52 px, low top-down). Make a new hairstyle, outfit or extra with `create_character_state` on that id (10 generations), describing only the change and "everything else the same, same pose", e.g. *"same bald person, now with a chin-length medium brown bob..."*. Hair in **medium brown**; outfits with a **plain green** top and **plain blue** trousers (or tights); shoes and accessories in their own colours. Name the state `hair_...`, `outfit_...` or `extra_...`; the download folder takes that name.
- **Poses:** animate each outfit state with `animate_character`, **`mode="skeleton-v3"`** (3 generations a direction): `template_animation_id="walking-4-frames"` for south, north and east, named `walk`; and `move={"name": "sit"}`, `frame_count=4`, south, named `sit`. Skeleton-v3 keeps the character's proportions and face; plain template mode redraws it smaller with a different face, and v3 custom barely moves the legs. The library has moves for later poses: `sit_seat` (a bench), `wave`, `kneel`, `eat` (a mug), `lie_down`; a hug or holding a present needs poses written by hand (the first call without poses returns the format, free).
- **Pets** are `create_character_pro_flash` with `template_id` `dog` or `cat`, 48x48, `style_image` set to a person's front view so they match (6 generations), animated with skeleton-v3: `walk-4-frames` (south, north, east), `move` `sit`, and `move` `sleep` (curled up; `lie_down` looks like crouching from the front). Standing still uses the character's own rotations (free; `fetch_pixellab.py` downloads south, east and north). The open mouth when sitting is a v3 animation from the seated frame (`custom_start_frame_url` = the last `sit` frame's link, south, 4 frames, 1 generation: *"sitting still facing the viewer, happily panting: the mouth opens with a little pink tongue out..."*), named `pant` for the dog and `meow` for the cat; v3 redraws the whole animal and its head drifts 2-3 px, so `pets.py` only takes the mouth from one frame (`MOUTH` in `KINDS`). Coats are recoloured, so draw one clear two-tone coat. PixelLab has no bird or lizard template: those need a drawn sprite turned into a character with `mode="pro"` (10-25 generations) and v3 animations.
- **Ground** is `create_topdown_tileset`, `mode="pro"`, 32 px, `view="low top-down"` (15 generations), chained so every set of a theme shares one ground tile (`upper_base_tile_id` / `lower_base_tile_id` = the grass base `15669006-a73a-4acd-b4b0-0676ab787097` in summer, the snow base `8a86b515-ea84-4165-9a96-04b8caf10167` in winter). `transition_size=0.25` gives the raised bank along paths and water; the hedge is a tileset with the hedge as the raised upper terrain; the meadow is flat. `blob_tiles(name, margin, region)` turns a set into the game's 47 blob autotiles (`auto8` in `ground.txt`: the game looks at all eight neighbours): each tile is four 16 px quarters cut from the corner tile whose boundary runs the right way, offset so the bank sits `margin` px inside the cell; an inner corner is cut round the middle of a three-corner tile. Plain floor tiles came from `create_tiles_pro` (`tile_view="top-down"`, `outline_mode="segmentation"`); only tiles with the same plank seams tile with each other (2, 5 and 7 of that set).
- **Winter versions** of the summer objects are `edit_image_pro_flash` with `image_url` set to the summer object's download link (5 generations up to 96 px, 6 up to 208 px): *"Winter version of this cottage: thick soft white snow piled on the roof... Keep exactly the same cottage: same silhouette, size, walls, door, windows, outline and composition. Transparent background, no ground."* They keep the outline and footprint, so they fit the same maps. Results are downloaded from `https://api.pixellab.ai/mcp/images/<job id>/download` (that's what `sources.json` lists for them). What we learned: edits keep the summer ground under a prop (the signpost's grass, the rock's dirt patch), so `props.py` and `tiles.py` turn those into snow (`recolour.to_snow`); the snow tile is almost one flat colour, so the code adds drifts and things lying on it; and asking for "thick snow on the hedge's top" drew a white band across every hedge tile, so describe an even texture instead (*"the flat clipped top of a dense dark green hedge... small scattered clumps of white snow resting on the leaves all over"*).
- **Props** are `create_map_object` (1 generation each), `view="low top-down"`, `single color outline`, `medium shading`, described as "cozy farming game style" and "no ground beneath" (or "the building only with no grass or ground around it"), or they come with a patch of grass. Canvas sizes used: trees 48x64, the big tree 128x160, cottages 112x112, fountain and stall 96x96, dragon 128x96, small props 32x32 to 32x64. Flat things (picnic blanket, rug) use `view="high top-down"`. **Watch for isometric results:** boxy things (the planter, basket, stall and table) first came out drawn at an angle, which clashes with the square grid. Ask for the front view outright and make two or three to pick from: *"...seen straight from the front and slightly above, the front face flat and square to the viewer, symmetrical, not isometric, not angled"*, or *"orthographic front view from slightly above, like a sprite in a top-down village RPG... left and right sides mirror each other"*.
- **Animating props:** `animate_object` (v3, 1-2 generations) redraws the whole object on every frame, so faces, horns and snow shift about: tried for the dragon's breathing and the possum, and both wobbled. Small loops like those are drawn in code (`props.py`) instead.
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

Build a gift into it first. `tools/sample-order.txt` is a made-up order (with an emoji and curly quotes, to test the clean-up): `gift.py import tools/sample-order.txt --id sample`, then `gift.py build sample`. Then open the offline copy straight from disk, or play it with `tools/gift.py play <id>`, which serves it on localhost. `?auto` plays it through by itself.

To try it on your phone, make sure the phone is on the same Wi-Fi and serve the delivery folder with `python -m http.server 8000 --bind 0.0.0.0`. Then open `http://<your-PC's-LAN-IP>:8000/<file>.html`. Windows may ask to let Python through the firewall. The password page needs https (or localhost) to unlock, so test it on the phone after deploying. If you want to test touch on desktop, Chrome DevTools' device toolbar (Ctrl+Shift+M) emulates it.

## Deploying

The site is static, on **Cloudflare Pages** (free plan), project and address in `tools/deploy.json`. `tools/gift.py deploy` builds `site/` and uploads it with `wrangler pages deploy`:

| Path | What |
|---|---|
| `/` | a short front page (`web/site-index.html`) |
| `/order/` | the order form |
| `/g/<slug>/` | one gift, encrypted, for each order still within its two years |

**How the password works:** there's no server code. Each gift's page holds its assets encrypted with AES-GCM, with a key made from the password (PBKDF2-SHA256, 300,000 rounds). The page asks for the password and decrypts in the browser, so Cloudflare only ever stores ciphertext, and the same file works on any static host. The slug is random (10 characters), so a gift can't be found without its link, and `robots.txt` and `X-Robots-Tag` keep gifts out of search engines. The QR code on the card carries the password after `#`, which browsers never send to the server, so scanning opens the game straight away. A correct password is remembered on that device.

The passwords are two words and a number, chosen to be easy to type on a phone. That's enough on top of a secret link for a gift, but not for anything sensitive.

**Every deploy is the whole site:** Pages replaces the previous deploy, so `deploy` always rebuilds `site/` from every order in `orders/`. Keep `orders/` (it's not in git). Gifts past their `online_until` date are left out at the next deploy.

**First time:** `npx wrangler login`, then `npx wrangler pages project create <name> --production-branch main`, and put the name and its `https://<name>.pages.dev` address in `tools/deploy.json` before building any orders (the address goes into each card's QR code).

## Notes for adding content

- **Images:** SDL_image is built with PNG support only, to keep the web build small. Everything in `assets/` is PNG or text.
- **Audio:** browsers keep audio muted until the page has had a tap, click or key press. The title screen provides that gesture, and SDL resumes its audio automatically after it. Adding sound needs `SDL_INIT_AUDIO` (plus SDL_mixer or `SDL_LoadWAV`). The game has no audio yet.
- **New source files:** add headers and `.cpp` files to `add_executable` in `sdl3-demo/CMakeLists.txt`.
- **Frame rate:** game logic uses delta time (capped at 50 ms per frame), so it runs the same at 60 Hz, 120 Hz, or after the tab has been hidden.
