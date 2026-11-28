#pragma once
// The world: how the ground and props look, maps, collision, and routes for
// the pet. All of it is read from the gift's files, so new tiles, props and
// maps never need the game rebuilt:
//
//   assets/ground.txt   how each ground character is drawn from tiles.png, and
//                       whether it blocks (written by tools/make_art.py)
//   assets/sprites.txt  every sprite strip and its frame count (make_art.py)
//   assets/props.txt    the props maps can place: sprite, footprint, flags
//                       (written by tools/make_maps.py)
//   assets/maps/*.txt   one per map (make_maps.py), in this format:
//
//       outdoors                 flags first, one per line (all optional):
//       background 40 84 46        outdoors      the pet waits for the hero; no room shading
//       ambient bird               background    clear colour, r g b
//       ground                     hero_asleep   the hero starts in bed (a prop with "asleep")
//       TTTT,,,,==,,TT             pet_facing    which way the pet faces at the start
//       ...                        ambient       a sprite that flies over the partner's spot
//       props                    then the ground, one character per cell (ground.txt),
//       fountain 12 7            props by name with the top-left cell of their footprint,
//       ...                      and named markers (hero, pet, partner, stop1 ...)
//       markers
//       hero 7 6
//
// Each file's format is also described at its top.
#include <SDL3/SDL.h>
#include <glm/glm.hpp>
#include <string>
#include <vector>
#include <map>
#include <unordered_map>
#include <queue>
#include <functional>
#include <algorithm>
#include <cstring>
#include <cstdint>
#include <climits>
#include <cmath>
#include "engine/texture_cache.h"
#include "engine/text_file.h"

const int TILE = 32;

// The art is drawn at 16 px to a tile and doubled (tools/make_art.py), so one
// art pixel is ART_PX x ART_PX game pixels. Everything drawn snaps to that
// grid, or a sprite at an odd position would sit half an art pixel off the
// tiles around it.
const int ART_PX = 2;

inline float snapArt(float v)
{
	return std::floor(v / ART_PX + 0.5f) * ART_PX;
}

enum class Dir { Down, Up, Left, Right };

inline glm::vec2 dirVector(Dir d)
{
	switch (d)
	{
		case Dir::Up: return { 0, -1 };
		case Dir::Left: return { -1, 0 };
		case Dir::Right: return { 1, 0 };
		default: return { 0, 1 };
	}
}

inline Dir dirTowards(glm::vec2 v)
{
	if (std::abs(v.x) > std::abs(v.y)) return v.x < 0 ? Dir::Left : Dir::Right;
	return v.y < 0 ? Dir::Up : Dir::Down;
}

inline bool parseDir(const std::string& s, Dir& out)
{
	if (s == "down") out = Dir::Down;
	else if (s == "up") out = Dir::Up;
	else if (s == "left") out = Dir::Left;
	else if (s == "right") out = Dir::Right;
	else return false;
	return true;
}

// ---------------------------------------------------------------------------
// Ground kinds and props: assets/ground.txt and assets/props.txt
// ---------------------------------------------------------------------------
struct GroundKind
{
	// Auto picks one of 16 tiles by which of the four neighbours join; Auto8
	// one of 47 by all eight, so inner corners (a pond's bend, a path's turn)
	// get their own tiles (see blobIndex below).
	enum class Draw { None, Fixed, Random, Auto, Auto8 };
	Draw draw = Draw::None;      // None: nothing drawn (unknown characters, empty space)
	int first = 0, count = 1;    // its tiles in the atlas
	int animFirst = -1;          // a second animation frame: the same tile from this group (-1 = still)
	bool solid = true;           // unknown characters block
	bool road = false;           // the pet prefers walking on these
	bool wall = false;           // indoors: walls along the top cast a shadow on the floor...
	bool window = false;         // ...and windows let a pool of sunlight in
	std::string joins;           // Auto: neighbouring characters that count as the same
};

struct PropDef
{
	std::string name, sprite;
	int fw = 1, fh = 1;          // footprint in tiles
	bool solid = false;
	bool flat = false;           // drawn flat on the ground, under characters
	bool scenery = false;        // can't be looked at (trees)
	float frameTime = 0;         // seconds per frame for animated props (0 = still)
	float shadow = 0;            // drop shadow width, as a fraction of the footprint width (0 = none)
	std::string asleep;          // the sprite while the hero sleeps in it (the bed)
	std::string overlay;         // a sprite drawn on top of everything (the dragon's snores)...
	glm::vec2 overlayOffset{ 0 };// ...this far from the prop's image...
	float overlayFrameTime = 0;  // ...animated at this many seconds per frame
};

// Ground kinds and prop definitions, shared by every map.
struct Content
{
	std::string atlasFile = "tiles.png";
	int atlasCols = 16;
	std::string weather;         // what falls outdoors ("snow"), from the theme; empty for none
	GroundKind kinds[256];
	std::vector<PropDef> props;

	const GroundKind& kind(char ch) const { return kinds[static_cast<unsigned char>(ch)]; }

	const PropDef* prop(const std::string& name) const
	{
		for (const PropDef& p : props)
			if (p.name == name) return &p;
		return nullptr;
	}

	bool load()
	{
		*this = Content{};
		bool ground = loadGround();
		bool propsOk = loadProps();
		return ground && propsOk;
	}

private:
	static void bad(const char* file, size_t line, const std::string& text)
	{
		SDL_Log("%s line %d: can't read \"%s\"", file, static_cast<int>(line + 1), text.c_str());
	}

	bool loadGround()
	{
		std::vector<std::string> lines;
		if (!engine::readLines(engine::assetPath("ground.txt"), lines)) return false;
		std::map<std::string, std::pair<int, int>> groups; // name -> first tile, count
		for (size_t i = 0; i < lines.size(); i++)
		{
			if (engine::isComment(lines[i])) continue;
			std::vector<std::string> w = engine::words(lines[i]);
			if (w[0] == "atlas" && w.size() >= 3)
			{
				atlasFile = w[1];
				atlasCols = std::max(1, SDL_atoi(w[2].c_str()));
			}
			else if (w[0] == "group" && w.size() >= 4)
			{
				groups[w[1]] = { SDL_atoi(w[2].c_str()), std::max(1, SDL_atoi(w[3].c_str())) };
			}
			else if (w[0] == "weather" && w.size() >= 2)
			{
				weather = w[1];
			}
			else if (w[0] == "kind" && w.size() >= 4 && w[1].size() == 1 && groups.count(w[2]))
			{
				GroundKind k;
				k.first = groups[w[2]].first;
				k.count = groups[w[2]].second;
				k.solid = false;
				if (w[3] == "fixed") k.draw = GroundKind::Draw::Fixed;
				else if (w[3] == "random") k.draw = GroundKind::Draw::Random;
				else if (w[3] == "auto") k.draw = GroundKind::Draw::Auto;
				else if (w[3] == "auto8") k.draw = GroundKind::Draw::Auto8;
				else { bad("ground.txt", i, lines[i]); continue; }
				for (size_t j = 4; j < w.size(); j++)
				{
					if (w[j] == "solid") k.solid = true;
					else if (w[j] == "road") k.road = true;
					else if (w[j] == "wall") k.wall = true;
					else if (w[j] == "window") k.window = true;
					else if (w[j] == "joins" && j + 1 < w.size()) k.joins = w[++j];
					else if (w[j] == "anim" && j + 1 < w.size() && groups.count(w[j + 1])) k.animFirst = groups[w[++j]].first;
					else bad("ground.txt", i, lines[i]);
				}
				if (k.joins.empty()) k.joins = w[1];
				kinds[static_cast<unsigned char>(w[1][0])] = k;
			}
			else bad("ground.txt", i, lines[i]);
		}
		return true;
	}

	bool loadProps()
	{
		std::vector<std::string> lines;
		if (!engine::readLines(engine::assetPath("props.txt"), lines)) return false;
		for (size_t i = 0; i < lines.size(); i++)
		{
			if (engine::isComment(lines[i])) continue;
			std::vector<std::string> w = engine::words(lines[i]);
			if (w[0] != "prop" || w.size() < 5) { bad("props.txt", i, lines[i]); continue; }
			PropDef d;
			d.name = w[1];
			d.sprite = w[2];
			d.fw = std::max(1, SDL_atoi(w[3].c_str()));
			d.fh = std::max(1, SDL_atoi(w[4].c_str()));
			for (size_t j = 5; j < w.size(); j++)
			{
				if (w[j] == "solid") d.solid = true;
				else if (w[j] == "flat") d.flat = true;
				else if (w[j] == "scenery") d.scenery = true;
				else if (w[j] == "anim" && j + 1 < w.size()) d.frameTime = static_cast<float>(SDL_atof(w[++j].c_str()));
				else if (w[j] == "shadow" && j + 1 < w.size()) d.shadow = static_cast<float>(SDL_atof(w[++j].c_str()));
				else if (w[j] == "asleep" && j + 1 < w.size()) d.asleep = w[++j];
				else if (w[j] == "overlay" && j + 4 < w.size())
				{
					d.overlay = w[++j];
					d.overlayOffset.x = static_cast<float>(SDL_atof(w[++j].c_str()));
					d.overlayOffset.y = static_cast<float>(SDL_atof(w[++j].c_str()));
					d.overlayFrameTime = static_cast<float>(SDL_atof(w[++j].c_str()));
				}
				else bad("props.txt", i, lines[i]);
			}
			props.push_back(d);
		}
		return true;
	}
};

// ---------------------------------------------------------------------------
// Sprites: assets/sprites.txt and assets/sprites/<name>.png
// ---------------------------------------------------------------------------
// A sprite strip: `frames` equal-width frames side by side.
struct Sprite
{
	SDL_Texture* tex = nullptr;
	int frames = 1;
	float fw = 0, fh = 0; // frame size in game pixels
	float fps = 2.5f;     // when used as a pose (sitting, lying...)

	void draw(SDL_Renderer* r, float x, float y, int frame, float alpha = 1.0f) const
	{
		if (!tex) return;
		SDL_FRect src{ (frame % frames) * fw, 0, fw, fh };
		SDL_FRect dst{ snapArt(x), snapArt(y), fw, fh };
		if (alpha < 1.0f) SDL_SetTextureAlphaModFloat(tex, alpha);
		SDL_RenderTexture(r, tex, &src, &dst);
		if (alpha < 1.0f) SDL_SetTextureAlphaModFloat(tex, 1.0f);
	}
};

class SpriteBank
{
	std::unordered_map<std::string, Sprite> sprites;
	Sprite missing;

public:
	SDL_Texture* tiles = nullptr;

	// sprites.txt lines are "<name> <frames> [frames per second]"
	void load(SDL_Renderer* r, engine::TextureCache& cache, const Content& content)
	{
		sprites.clear();
		tiles = cache.load(r, content.atlasFile);
		std::vector<std::string> lines;
		engine::readLines(engine::assetPath("sprites.txt"), lines);
		for (const std::string& line : lines)
		{
			if (engine::isComment(line)) continue;
			std::vector<std::string> w = engine::words(line);
			Sprite s;
			s.frames = w.size() >= 2 ? std::max(1, SDL_atoi(w[1].c_str())) : 1;
			if (w.size() >= 3) s.fps = static_cast<float>(SDL_atof(w[2].c_str()));
			s.tex = cache.load(r, "sprites/" + w[0] + ".png");
			if (s.tex)
			{
				s.fw = static_cast<float>(s.tex->w / s.frames);
				s.fh = static_cast<float>(s.tex->h);
			}
			sprites[w[0]] = s;
		}
	}

	const Sprite& get(const std::string& name) const
	{
		auto it = sprites.find(name);
		return it == sprites.end() ? missing : it->second;
	}
};

// ---------------------------------------------------------------------------
// Maps
// ---------------------------------------------------------------------------
struct Prop
{
	const PropDef* def;
	const Sprite* sprite;
	glm::ivec2 cell;  // footprint top-left
	float phase = 0;  // so animated props don't all move in sync

	// world position of the image: bottom-aligned to the footprint, centred across it
	glm::vec2 imagePos() const
	{
		float footW = def->fw * TILE, footBottom = (cell.y + def->fh) * TILE;
		return { cell.x * TILE + (footW - sprite->fw) / 2, footBottom - sprite->fh };
	}
	float sortY() const { return static_cast<float>((cell.y + def->fh) * TILE); }
};

struct Map
{
	std::string name;
	const Content* content = nullptr;
	int cols = 0, rows = 0;
	std::vector<std::string> ground;
	std::vector<int> tileA, tileB;   // atlas index per cell (B = 2nd animation frame), -1 = nothing
	std::vector<uint8_t> solid;
	std::vector<Prop> props;
	std::map<std::string, glm::ivec2> markers;
	SDL_Color background{ 0, 0, 0, 255 };
	bool outdoors = false;
	bool heroAsleep = false;
	Dir petFacing = Dir::Down;
	std::string ambient;

	char groundAt(int c, int r) const { return inside(c, r) ? ground[r][c] : ' '; }
	bool inside(int c, int r) const { return c >= 0 && r >= 0 && c < cols && r < rows; }
	bool isSolid(int c, int r) const { return !inside(c, r) || solid[r * cols + c]; }
	float width() const { return static_cast<float>(cols * TILE); }
	float height() const { return static_cast<float>(rows * TILE); }
	bool hasMarker(const std::string& m) const { return markers.count(m) > 0; }

	glm::ivec2 marker(const std::string& m) const
	{
		auto it = markers.find(m);
		if (it != markers.end()) return it->second;
		// a one-character name falls back to the first cell of that ground (e.g. stairs)
		if (m.size() == 1)
			for (int r = 0; r < rows; r++)
				for (int c = 0; c < cols; c++)
					if (ground[r][c] == m[0]) return { c, r };
		SDL_Log("Map %s has no marker \"%s\"", name.c_str(), m.c_str());
		return { 0, 0 };
	}

	const Prop* propAt(int c, int r) const
	{
		for (const Prop& p : props)
			if (c >= p.cell.x && c < p.cell.x + p.def->fw && r >= p.cell.y && r < p.cell.y + p.def->fh && !p.def->scenery)
				return &p;
		return nullptr;
	}

	bool load(const std::string& mapName, const SpriteBank& sprites, const Content& world)
	{
		*this = Map{};
		name = mapName;
		content = &world;
		std::vector<std::string> lines;
		if (!engine::readLines(engine::assetPath("maps/" + mapName + ".txt"), lines)) return false;

		enum class Section { Flags, Ground, Props, Markers } section = Section::Flags;
		std::vector<std::pair<std::string, glm::ivec2>> placed;
		for (const std::string& line : lines)
		{
			if (line == "ground") { section = Section::Ground; continue; }
			if (line == "props") { section = Section::Props; continue; }
			if (line == "markers") { section = Section::Markers; continue; }
			if (section == Section::Ground)
			{
				// ground rows can start with # (a wall), so only blank lines are skipped
				if (!line.empty()) ground.push_back(line);
				continue;
			}
			if (engine::isComment(line)) continue;
			std::vector<std::string> w = engine::words(line);
			if (section == Section::Flags)
			{
				if (w[0] == "outdoors") outdoors = true;
				else if (w[0] == "hero_asleep") heroAsleep = true;
				else if (w[0] == "pet_facing" && w.size() >= 2) parseDir(w[1], petFacing);
				else if (w[0] == "ambient" && w.size() >= 2) ambient = w[1];
				else if (w[0] == "background" && w.size() >= 4)
					background = { static_cast<Uint8>(SDL_atoi(w[1].c_str())), static_cast<Uint8>(SDL_atoi(w[2].c_str())),
					               static_cast<Uint8>(SDL_atoi(w[3].c_str())), 255 };
				else SDL_Log("maps/%s.txt: unknown flag \"%s\"", mapName.c_str(), line.c_str());
			}
			else if (w.size() >= 3)
			{
				glm::ivec2 cell{ SDL_atoi(w[1].c_str()), SDL_atoi(w[2].c_str()) };
				if (section == Section::Markers) markers[w[0]] = cell;
				else placed.push_back({ w[0], cell });
			}
		}
		rows = static_cast<int>(ground.size());
		cols = rows ? static_cast<int>(ground[0].size()) : 0;
		for (std::string& r : ground) r.resize(cols, ' ');

		buildTiles();
		buildProps(placed, sprites);
		return true;
	}

private:
	static unsigned hash(int c, int r) { return static_cast<unsigned>(c * 73856093 ^ r * 19349663); }

	int mask(int c, int r, const std::string& same) const
	{
		auto is = [&](int cc, int rr) {
			if (!inside(cc, rr)) return true; // continues off the edge of the map
			return same.find(ground[rr][cc]) != std::string::npos;
		};
		return (is(c, r - 1) ? 1 : 0) | (is(c + 1, r) ? 2 : 0) | (is(c, r + 1) ? 4 : 0) | (is(c - 1, r) ? 8 : 0);
	}

	// All eight neighbours: N 1, E 2, S 4, W 8, NE 16, SE 32, SW 64, NW 128.
	int mask8(int c, int r, const std::string& same) const
	{
		auto is = [&](int cc, int rr) {
			if (!inside(cc, rr)) return true;
			return same.find(ground[rr][cc]) != std::string::npos;
		};
		return mask(c, r, same) | (is(c + 1, r - 1) ? 16 : 0) | (is(c + 1, r + 1) ? 32 : 0) |
		       (is(c - 1, r + 1) ? 64 : 0) | (is(c - 1, r - 1) ? 128 : 0);
	}

	// Blob autotiles: a diagonal neighbour only matters when both of its sides
	// join too (otherwise that corner is an outer corner anyway), which leaves
	// 47 different masks. Their tiles are kept in the order of the masks, as
	// tools/tiles.py makes them.
	static int blobMask(int m)
	{
		if ((m & 3) != 3) m &= ~16;     // NE needs N and E
		if ((m & 6) != 6) m &= ~32;     // SE needs S and E
		if ((m & 12) != 12) m &= ~64;   // SW needs S and W
		if ((m & 9) != 9) m &= ~128;    // NW needs N and W
		return m;
	}

	static int blobIndex(int m)
	{
		static int index[256];
		static bool built = false;
		if (!built)
		{
			for (int i = 0, n = 0; i < 256; i++)
				if (blobMask(i) == i) index[i] = n++;
			built = true;
		}
		return index[blobMask(m)];
	}

	void buildTiles()
	{
		tileA.assign(rows * cols, -1);
		tileB.assign(rows * cols, -1);
		solid.assign(rows * cols, 0);
		for (int r = 0; r < rows; r++)
		{
			for (int c = 0; c < cols; c++)
			{
				int i = r * cols + c;
				const GroundKind& k = content->kind(ground[r][c]);
				int t = -1;
				switch (k.draw)
				{
					case GroundKind::Draw::Fixed: t = k.first; break;
					case GroundKind::Draw::Random: t = k.first + static_cast<int>(hash(c, r) % static_cast<unsigned>(k.count)); break;
					case GroundKind::Draw::Auto: t = k.first + mask(c, r, k.joins); break;
					case GroundKind::Draw::Auto8: t = k.first + std::min(blobIndex(mask8(c, r, k.joins)), k.count - 1); break;
					default: break;
				}
				tileA[i] = t;
				tileB[i] = t >= 0 && k.animFirst >= 0 ? k.animFirst + (t - k.first) : t;
				solid[i] = k.solid;
			}
		}
	}

	void buildProps(const std::vector<std::pair<std::string, glm::ivec2>>& placed, const SpriteBank& sprites)
	{
		for (const auto& [propName, cell] : placed)
		{
			const PropDef* def = content->prop(propName);
			if (!def)
			{
				SDL_Log("maps/%s.txt: no prop called \"%s\" in props.txt", name.c_str(), propName.c_str());
				continue;
			}
			props.push_back({ def, &sprites.get(def->sprite), cell, static_cast<float>(hash(cell.x, cell.y) % 100) / 100.0f });
			if (def->solid)
				for (int y = cell.y; y < cell.y + def->fh; y++)
					for (int x = cell.x; x < cell.x + def->fw; x++)
						if (inside(x, y)) solid[y * cols + x] = 1;
		}
	}

public:
	// Cheapest walkable route between two cells, preferring roads (paths and
	// floors) so the pet sticks to them. Returns the cells after `from`, ending at `to`.
	std::vector<glm::ivec2> route(glm::ivec2 from, glm::ivec2 to) const
	{
		auto idx = [&](glm::ivec2 p) { return p.y * cols + p.x; };
		std::vector<int> cost(rows * cols, INT32_MAX), prev(rows * cols, -1);
		using Item = std::pair<int, int>;
		std::priority_queue<Item, std::vector<Item>, std::greater<Item>> open;
		if (!inside(from.x, from.y) || !inside(to.x, to.y)) return {};
		cost[idx(from)] = 0;
		open.push({ 0, idx(from) });
		const glm::ivec2 steps[4] = { { 1, 0 }, { -1, 0 }, { 0, 1 }, { 0, -1 } };
		while (!open.empty())
		{
			auto [d, i] = open.top();
			open.pop();
			if (i == idx(to)) break;
			if (d > cost[i]) continue;
			glm::ivec2 p{ i % cols, i / cols };
			for (glm::ivec2 s : steps)
			{
				glm::ivec2 n = p + s;
				if (!inside(n.x, n.y) || (isSolid(n.x, n.y) && n != to)) continue;
				int step = content->kind(ground[n.y][n.x]).road ? 1 : 4;
				int nd = d + step;
				if (nd < cost[idx(n)])
				{
					cost[idx(n)] = nd;
					prev[idx(n)] = i;
					open.push({ nd, idx(n) });
				}
			}
		}
		std::vector<glm::ivec2> path;
		for (int i = idx(to); i != -1 && i != idx(from); i = prev[i])
			path.push_back({ i % cols, i / cols });
		std::reverse(path.begin(), path.end());
		return path;
	}

	// Move a collider by `delta`, one axis at a time, stopping flush against
	// solid cells. Sliding along walls works because the axes are separate.
	glm::vec2 move(glm::vec2 pos, glm::vec2 delta, SDL_FRect box) const
	{
		for (int axis = 0; axis < 2; axis++)
		{
			glm::vec2 next = pos;
			next[axis] += delta[axis];
			float x0 = next.x + box.x, y0 = next.y + box.y, x1 = x0 + box.w, y1 = y0 + box.h;
			int c0 = static_cast<int>(std::floor(x0 / TILE)), c1 = static_cast<int>(std::floor((x1 - 0.01f) / TILE));
			int r0 = static_cast<int>(std::floor(y0 / TILE)), r1 = static_cast<int>(std::floor((y1 - 0.01f) / TILE));
			bool blocked = false;
			for (int r = r0; r <= r1 && !blocked; r++)
				for (int c = c0; c <= c1; c++)
					if (isSolid(c, r)) { blocked = true; break; }
			if (!blocked)
			{
				pos = next;
				continue;
			}
			// slide up to the edge of the blocking cell
			if (axis == 0)
				pos.x = delta.x > 0 ? (c1 * TILE) - box.x - box.w : ((c0 + 1) * TILE) - box.x;
			else
				pos.y = delta.y > 0 ? (r1 * TILE) - box.y - box.h : ((r0 + 1) * TILE) - box.y;
		}
		return pos;
	}
};
