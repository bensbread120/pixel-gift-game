#pragma once
// The story and the gift's words, both read from the gift's files at startup:
//
//   assets/story.txt  every beat of the story in order: what happens, who says
//                     what, and the things you can look at. tools/gift.py writes
//                     it for each gift from a template in content/stories/, with
//                     the names and pronouns already filled in. The format is
//                     described at the top of content/stories/picnic.txt.
//   assets/gift.txt   the words a gift changes: the three names (for the speaker
//                     labels), the title, the dedication, the memory cards, the
//                     long message and the final line.
//
// One build of the game serves every gift. The built-in font is plain ASCII,
// so the text sticks to straight quotes and no emoji; tools/gift.py cleans it.
#include <SDL3/SDL.h>
#include <glm/glm.hpp>
#include <map>
#include <string>
#include <vector>
#include "engine/texture_cache.h"
#include "engine/text_file.h"
#include "world.h"

enum class Op
{
	Title,     // title screen over map a, looking at marker b; waits for any key or tap
	Map,       // fade to another map (a)
	Caption,   // centred text at the top for a couple of seconds
	Say,       // dialogue box: a = who (hero, partner, pet or a name), text; waits for a tap
	Wake,      // the hero gets out of bed, facing dir
	PetGo,     // the pet walks to marker a and waits there; doesn't block
	WaitNear,  // free roam until the hero is within `radius` tiles of marker a (and the pet has arrived)
	WaitOn,    // free roam until the hero steps on ground of kind `kind`
	Memory,    // show memory card n
	Ending,    // the end scene: everyone takes a pose around prop a
	Message,   // the long message, then the final card and "play again"
	Label,     // a named point to skip to while testing (a)
};

struct EndingPose
{
	std::string sprite;
	glm::vec2 offset{ 0 };    // from the prop's top-left
};

struct Beat
{
	Op op = Op::Label;
	std::string a, b;          // names: map, marker, label, speaker, prop (see Op)
	std::string text;
	char kind = 0;             // WaitOn
	int n = 0;                 // Memory, counting from 0
	float radius = 2.3f;       // WaitNear, in tiles
	bool excited = false;      // PetGo: a "!" over the pet when it arrives
	Dir dir = Dir::Right;      // Wake
	EndingPose poses[3];       // Ending: hero, pet, partner
};

namespace story {

// Things the hero can look at by facing them and pressing the action button:
// a prop by name, or ground by its character.
struct Inspect
{
	std::string map, what, text;
};

struct Memory
{
	std::string image;   // assets/memories/<image>.png
	std::string title;
	std::string caption;
};

inline std::string HERO_NAME, PARTNER_NAME, PET_NAME;
inline std::string TITLE, DEDICATION, FINAL_LINE, MESSAGE;
inline std::vector<Memory> MEMORIES;
inline std::vector<Inspect> INSPECTS;
inline std::vector<Beat> BEATS;

// The name shown over a line of dialogue.
inline const std::string& speakerName(const std::string& who)
{
	if (who == "hero") return HERO_NAME;
	if (who == "partner") return PARTNER_NAME;
	if (who == "pet") return PET_NAME;
	return who;
}

// gift.txt values: "\n" is a line break and "\\" a backslash.
inline std::string unescape(const std::string& s)
{
	std::string out;
	for (size_t i = 0; i < s.size(); i++)
	{
		if (s[i] == '\\' && i + 1 < s.size())
		{
			char c = s[++i];
			out += c == 'n' ? '\n' : c;
		}
		else out += s[i];
	}
	return out;
}

// gift.txt is "key: value" lines. Unknown keys are ignored, and missing ones
// keep their defaults, so a half-written file still runs.
inline bool loadGift(std::map<std::string, std::string>& words)
{
	std::vector<std::string> lines;
	if (!engine::readLines(engine::assetPath("gift.txt"), lines)) return false;
	for (const std::string& line : lines)
	{
		size_t colon = line.find(':');
		if (engine::isComment(line) || colon == std::string::npos) continue;
		size_t start = colon + 1 + (colon + 1 < line.size() && line[colon + 1] == ' ');
		words[line.substr(0, colon)] = unescape(line.substr(start));
	}
	return true;
}

// One beat per line: "<op> <words...>", with any text after " | ".
inline bool loadStory()
{
	std::vector<std::string> lines;
	if (!engine::readLines(engine::assetPath("story.txt"), lines)) return false;
	for (size_t i = 0; i < lines.size(); i++)
	{
		const std::string& line = lines[i];
		if (engine::isComment(line)) continue;
		size_t bar = line.find(" | ");
		std::vector<std::string> w = engine::words(bar == std::string::npos ? line : line.substr(0, bar));
		std::string text = bar == std::string::npos ? std::string() : line.substr(bar + 3);
		const std::string& op = w[0];
		Beat b;
		bool ok = true;
		if (op == "title" && w.size() >= 3) { b.op = Op::Title; b.a = w[1]; b.b = w[2]; }
		else if (op == "label" && w.size() >= 2) { b.op = Op::Label; b.a = w[1]; }
		else if (op == "map" && w.size() >= 2) { b.op = Op::Map; b.a = w[1]; }
		else if (op == "caption") { b.op = Op::Caption; b.text = text; }
		else if (op == "say" && w.size() >= 2)
		{
			b.op = Op::Say;
			for (size_t j = 1; j < w.size(); j++) b.a += (j > 1 ? " " : "") + w[j];
			b.text = text;
		}
		else if (op == "wake") { b.op = Op::Wake; if (w.size() >= 2) ok = parseDir(w[1], b.dir); }
		else if (op == "pet_go" && w.size() >= 2) { b.op = Op::PetGo; b.a = w[1]; b.excited = w.size() >= 3 && w[2] == "excited"; }
		else if (op == "wait_near" && w.size() >= 2)
		{
			b.op = Op::WaitNear;
			b.a = w[1];
			if (w.size() >= 3) b.radius = static_cast<float>(SDL_atof(w[2].c_str()));
		}
		else if (op == "wait_on" && w.size() >= 2 && w[1].size() == 1) { b.op = Op::WaitOn; b.kind = w[1][0]; }
		else if (op == "memory" && w.size() >= 2) { b.op = Op::Memory; b.n = SDL_atoi(w[1].c_str()) - 1; ok = b.n >= 0; }
		else if (op == "ending" && w.size() >= 11)
		{
			b.op = Op::Ending;
			b.a = w[1];
			for (int k = 0; k < 3; k++)
				b.poses[k] = { w[2 + k * 3], { static_cast<float>(SDL_atof(w[3 + k * 3].c_str())), static_cast<float>(SDL_atof(w[4 + k * 3].c_str())) } };
		}
		else if (op == "message") { b.op = Op::Message; }
		else if (op == "inspect" && w.size() >= 3) { INSPECTS.push_back({ w[1], w[2], text }); continue; }
		else ok = false;
		if (!ok)
		{
			SDL_Log("story.txt line %d: can't read \"%s\"", static_cast<int>(i + 1), line.c_str());
			continue;
		}
		BEATS.push_back(b);
	}
	return true;
}

// Read story.txt and gift.txt. Safe to call again (the desktop reload key).
inline bool load()
{
	HERO_NAME = "Hero";
	PARTNER_NAME = "Partner";
	PET_NAME = "Pet";
	TITLE = "A Little Adventure";
	DEDICATION.clear();
	FINAL_LINE = "The end";
	MESSAGE.clear();
	MEMORIES.clear();
	INSPECTS.clear();
	BEATS.clear();

	bool storyOk = loadStory();
	if (BEATS.empty()) BEATS.push_back({ Op::Message }); // nothing to play: say so rather than crash
	std::map<std::string, std::string> words;
	bool giftOk = loadGift(words);

	auto take = [&](const char* key, std::string& into) {
		auto it = words.find(key);
		if (it != words.end()) into = it->second;
	};
	take("hero", HERO_NAME);
	take("partner", PARTNER_NAME);
	take("pet", PET_NAME);
	take("title", TITLE);
	take("dedication", DEDICATION);
	take("final_line", FINAL_LINE);
	take("message", MESSAGE);
	if (!storyOk) MESSAGE = "This gift's story is missing (assets/story.txt).";

	// memory<N>_title and memory<N>_caption, for as many memories as the
	// story shows or the gift has words for
	int count = 0;
	for (const Beat& b : BEATS)
		if (b.op == Op::Memory) count = std::max(count, b.n + 1);
	for (const auto& [key, value] : words)
		if (key.compare(0, 6, "memory") == 0) count = std::max(count, SDL_atoi(key.c_str() + 6));
	MEMORIES.resize(count);
	for (int i = 0; i < count; i++)
	{
		std::string k = "memory" + std::to_string(i + 1);
		MEMORIES[i].image = k;
		take((k + "_title").c_str(), MEMORIES[i].title);
		take((k + "_caption").c_str(), MEMORIES[i].caption);
	}
	return storyOk && giftOk;
}

} // namespace story
