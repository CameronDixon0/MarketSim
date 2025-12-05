#pragma once
#include "types.hpp"
#include <vector>

void load_past_data(char* location, std::vector<frame>& out, size_t depth);

void display_orderbook(frame& book, size_t depth, bool clear = false);

void copy_frame(frame& from, frame& to);

void free_lists(frame& f);
