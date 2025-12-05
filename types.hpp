#pragma once
#include <stdint.h>

/**

struct level {
  int64_t price;
  int64_t size;
};

struct frame {
  int64_t time;
  float volume;
  level asks[50];
  level bids[50];
};

**/

// New architecture for linked lists

struct level {
  int64_t price;
  int64_t size;
  struct level* next;
};

struct frame {
  int64_t time;
  float volume;
  level* ask_head{nullptr};
  level* bid_head{nullptr};
};
