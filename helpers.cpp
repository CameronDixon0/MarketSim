#include "types.hpp"
#include <cmath>
#include <fstream>
#include <iostream>
#include <stdint.h>
#include <vector>

#define PRICE_SCALE 10000
#define SIZE_SCALE 10

/**

// For my data
void load_past_data(char* location, std::vector<frame>& out, size_t depth) {
  std::ifstream in_file(location, std::ios::in | std::ios::binary);
  while (true) {
    frame f{};
    if (!in_file.read(reinterpret_cast<char*>(&f.time), 8)) return;
    if (!in_file.read(reinterpret_cast<char*>(&f.volume), 4)) return;
    for (size_t j = 0; j < depth; j++) {
      // Price
      float tmp;
      if (!in_file.read(reinterpret_cast<char*>(&tmp), 4)) return;
      f.bids[j].price = (int64_t) llroundf(tmp * PRICE_SCALE);
      // Size
      if (!in_file.read(reinterpret_cast<char*>(&tmp), 4)) return;
      f.bids[j].size = (int64_t) llroundf(tmp * SIZE_SCALE);
    }
    for (size_t j = 0; j < depth; j++) {
      // Price
      float tmp;
      if (!in_file.read(reinterpret_cast<char*>(&tmp), 4)) return;
      f.asks[j].price = (int64_t) llroundf(tmp * PRICE_SCALE);
      // Size
      if (!in_file.read(reinterpret_cast<char*>(&tmp), 4)) return;
      f.asks[j].size = (int64_t) llroundf(tmp * SIZE_SCALE);
    }
    out.push_back(f);
  }
}

**/

// For new list list
void load_past_data(char* location, std::vector<frame>& out, size_t depth) {
  std::ifstream in_file(location, std::ios::in | std::ios::binary);
  while (true) {
    frame f{};
    if (!in_file.read(reinterpret_cast<char*>(&f.time), 8)) return;
    if (!in_file.read(reinterpret_cast<char*>(&f.volume), 4)) return;
    // Bids
    f.bid_head = (level*) malloc(sizeof(level));
    level* next_bid = f.bid_head;
    for (size_t j = 0; j < depth; j++) {
      float tmp;
      // Price
      if (!in_file.read(reinterpret_cast<char*>(&tmp), 4)) return;
      next_bid->price = (int64_t) llroundf(tmp * PRICE_SCALE);
      // Size
      if (!in_file.read(reinterpret_cast<char*>(&tmp), 4)) return;
      next_bid->size = (int64_t) llroundf(tmp * SIZE_SCALE);
      // Move to next
      if (j < depth - 1) {
        next_bid->next = (level*) malloc(sizeof(level));
        next_bid = next_bid->next;
      } else {
        next_bid->next = nullptr;
      }
    }
    // Asks
    f.ask_head = (level*) malloc(sizeof(level));
    level* next_ask = f.ask_head;
    for (size_t j = 0; j < depth; j++) {
      float tmp;
      // Price
      if (!in_file.read(reinterpret_cast<char*>(&tmp), 4)) return;
      next_ask->price = (int64_t) llroundf(tmp * PRICE_SCALE);
      // Size
      if (!in_file.read(reinterpret_cast<char*>(&tmp), 4)) return;
      next_ask->size = (int64_t) llroundf(tmp * SIZE_SCALE);
      // Move to next
      if (j < depth - 1) {
        next_ask->next = (level*) malloc(sizeof(level));
        next_ask = next_ask->next;
      } else {
        next_ask->next = nullptr;
      }
    }
    out.push_back(f);
  }
}

void display_orderbook(frame& book, size_t depth, bool clear = false) {
  if (clear) system("clear");
  std::cout << "======================================================================" << '\n';
  std::cout << "|XRPUSDT Order Book - " << book.time << "                                  |" << '\n';
  std::cout << "======================================================================" << '\n';
    
  std::cout << "|BIDS                              | ASKS                            |" << '\n';
  std::cout << "|Price        Quantity             | Price        Quantity           |" << '\n';
  std::cout << "|----------------------------------|---------------------------------|" << '\n';
    
  level* curr_bid = book.bid_head;
  level* curr_ask = book.ask_head;
  for (size_t i = 0; i < depth; i++) {
    std::cout << "|" << "\033[92m" << curr_bid->price << "\033[0m" 
              << "       " << curr_bid->size 
              << "                 | "
              << "\033[31m" << curr_ask->price << "\033[0m" 
              << "        " << curr_ask->size << "              |\n";
    curr_bid = curr_bid->next;
    curr_ask = curr_ask->next;
  }
    
  std::cout << "======================================================================" << std::endl;
}

void copy_frame(frame& from, frame& to) {
  to.time = from.time;
  to.volume = from.volume;
  to.ask_head = (level*) malloc(sizeof(frame));
  level* b = to.ask_head;
  level* a = from.ask_head;
  while (a != nullptr) {
    b->price = a->price;
    b->size = a->size;
    if (a->next != nullptr) {
      b->next = (level*) malloc(sizeof(frame));
      b = b->next;
      a = a->next;
    } else {
      b->next = nullptr;
      break;
    }
  }
  to.bid_head = (level*) malloc(sizeof(frame));
  b = to.bid_head;
  a = from.bid_head;
  while (a != nullptr) {
    b->price = a->price;
    b->size = a->size;
    if (a->next != nullptr) {
      b->next = (level*) malloc(sizeof(frame));
      b = b->next;
      a = a->next;
    } else {
      b->next = nullptr;
      break;
    }
  }
}

void free_lists(frame& f) {
  level* curr = f.ask_head;
  while (curr != nullptr) {
    level* next = curr->next;
    free(curr);
    curr = next;
  }
  curr = f.bid_head;
  while (curr != nullptr) {
    level* next = curr->next;
    free(curr);
    curr = next;
  }
}
