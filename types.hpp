#pragma once

struct level {
  float price;
  float size;
};

struct frame {
  level asks[50];
  level bids[50];
};
