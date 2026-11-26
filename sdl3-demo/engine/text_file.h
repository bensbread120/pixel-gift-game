#pragma once
#include <SDL3/SDL.h>
#include <string>
#include <vector>

namespace engine {

// Read a text file into lines, without their line endings (\n or \r\n).
// Returns false, and logs why, if the file can't be read.
inline bool readLines(const std::string& path, std::vector<std::string>& lines)
{
	lines.clear();
	size_t size = 0;
	char* data = static_cast<char*>(SDL_LoadFile(path.c_str(), &size));
	if (!data)
	{
		SDL_Log("Couldn't load %s: %s", path.c_str(), SDL_GetError());
		return false;
	}
	std::string text(data, size);
	SDL_free(data);
	size_t pos = 0;
	while (pos < text.size())
	{
		size_t end = text.find('\n', pos);
		if (end == std::string::npos) end = text.size();
		std::string line = text.substr(pos, end - pos);
		if (!line.empty() && line.back() == '\r') line.pop_back();
		lines.push_back(std::move(line));
		pos = end + 1;
	}
	return true;
}

// The words of a line, split on spaces and tabs.
inline std::vector<std::string> words(const std::string& line)
{
	std::vector<std::string> out;
	size_t i = 0;
	while (i < line.size())
	{
		while (i < line.size() && (line[i] == ' ' || line[i] == '\t')) i++;
		size_t start = i;
		while (i < line.size() && line[i] != ' ' && line[i] != '\t') i++;
		if (i > start) out.push_back(line.substr(start, i - start));
	}
	return out;
}

// True for lines with nothing to read: blank, or a comment starting with #.
inline bool isComment(const std::string& line)
{
	size_t i = line.find_first_not_of(" \t");
	return i == std::string::npos || line[i] == '#';
}

} // namespace engine
