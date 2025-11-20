#include "types.hpp"
#include <fstream>
#include <vector>

void load_past_data(char* location, std::vector<frame>& out) {
  std::ifstream in_file(location, std::ios::in | std::ios::binary);
  for (size_t i = 0; i < 4087667; i++) {
    frame f{};
    for (size_t j = 0; j < 50; j++) {
      in_file.read(reinterpret_cast<char*>(&f.bids[j].price), 4);
    }
    for (size_t j = 0; j < 50; j++) {
      in_file.read(reinterpret_cast<char*>(&f.bids[j].size), 4);
    }
    for (size_t j = 0; j < 50; j++) {
      in_file.read(reinterpret_cast<char*>(&f.asks[j].price), 4);
    }
    for (size_t j = 0; j < 50; j++) {
      in_file.read(reinterpret_cast<char*>(&f.asks[j].size), 4);
    }
    out.push_back(f);
  }
}

