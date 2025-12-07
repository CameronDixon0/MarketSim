#include <iostream>
#include <random>
#include <vector>
#include "sim.hpp"
#include "types.hpp"
#include "helpers.hpp"

#define DEPTH 50
#define NUMTRADES 50 // Saw an average of 4 trades per second in december 2025
#define DECAY_POWER 0.1

double mid_price(frame& book) {
  if (book.ask_head == nullptr) return book.bid_head->price;
  if (book.bid_head == nullptr) return book.ask_head->price;
  return (double) (book.ask_head->price + book.bid_head->price) / 2;
}

void limit_order(frame& book, int64_t price, int64_t qty) {
  // Sell limit order
  if (qty < 0) {
    qty *= -1;
    // Sell as much as possible
    level* curr = book.bid_head;
    while (curr != nullptr && curr->price >= price) {
      if (qty <= curr->size) {
        curr->size -= qty;
        return;
      }
      // If the trade "covers" the current level, then delete it
      qty -= curr->size;
      book.bid_head = curr->next;
      free(curr);
      curr = book.bid_head;
    }
    if (curr == nullptr) return;
    // If there is any remaining qty in the trade, then add it to the bids
    curr = book.bid_head;
    while (curr->next != nullptr && curr->next->price < price) {
      curr = curr->next;
    }
    if (curr->price == price) {
      curr->size += qty;
    } else if (curr->next == nullptr) {
      level* tmp = (level*) malloc(sizeof(level));
      tmp->size = qty;
      tmp->price = price;
      curr->next = tmp;
    } else if (curr->next->price < price) {
      level* tmp = (level*) malloc(sizeof(level));
      tmp->size = qty;
      tmp->price = price;
      tmp->next = curr->next;
      curr->next = tmp;
    }
  }
  // Buy limit order
  // Buy as much as possible
  level* curr = book.ask_head;
  while (curr != nullptr && curr->price <= price) {
    if (qty <= curr->size) {
      curr->size -= qty;
      return;
    }
    // If the trade "covers" the current level, then delete it
    qty -= curr->size;
    book.ask_head = curr->next;
    free(curr);
    curr = book.ask_head;
  }
  if (curr == nullptr) return;
  // If there is any remaining qty in the trade, then add it to the bids
  curr = book.bid_head;
  while (curr->next != nullptr && curr->next->price < price) {
    curr = curr->next;
  }
  if (curr->price == price) {
    curr->size += qty;
  } else if (curr->next == nullptr) {
    level* tmp = (level*) malloc(sizeof(level));
    tmp->size = qty;
    tmp->price = price;
    curr->next = tmp;
  } else if (curr->next->price < price) {
    level* tmp = (level*) malloc(sizeof(level));
    tmp->size = qty;
    tmp->price = price;
    tmp->next = curr->next;
    curr->next = tmp;
  }
}

// void market_order(frame2& book, int64_t qty) {
//   // Sell
//   if (qty < 0) {
//     qty *= -1;
//     for (size_t i = 0; i < DEPTH; i++) {
//       if (book.bids[i].size >= qty) {
//         book.bids[i].size -= qty;
//         return;
//       }
//       qty -= book.bids[i].size;
//       book.bids[i].size = 0;
//     }
//   }
//   // Buy
//   for (size_t i = 0; i < DEPTH; i++) {
//     if (book.asks[i].size >= qty) {
//       book.asks[i].size -= qty;
//       return;
//     }
//     qty -= book.asks[i].size;
//     book.asks[i].size = 0;
//   }
// }

void decay_book(frame& book) {
  level* curr = book.ask_head;
  int i = 3;
  while (curr != nullptr) {
    i++;
    double decay = 1 - (double)(DECAY_POWER / i);
    curr->size = (int64_t) (curr->size * decay);
    curr = curr->next;
  }
  curr = book.bid_head;
  i = 3;
  while (curr != nullptr) {
    i++;
    double decay = 1 - (double)(DECAY_POWER / i);
    curr->size = (int64_t) (curr->size * decay);
    curr = curr->next;
  }
}

void predict_change(frame& book, size_t duration, std::vector<double>& sum1, std::vector<double>& sum2) {
  // int64_t start_price = book.ask_head->price;
  int64_t start_price = mid_price(book);
  // Testing
  level* curr = book.ask_head;
  // for (size_t i = 0; i < 50; i++) {
  //   std::cout << curr->price << " - " << curr->size << '\n';
  //   curr = curr->next;
  // }
  // std::cout << "end" << std::endl;

  // Random distributions
  std::random_device rd{};
  std::mt19937 gen{rd()};
  std::normal_distribution<double> price_dist{mid_price(book), mid_price(book) * 0.005f};
  std::normal_distribution<double> qty_dist{0, 15000};
  for (size_t t = 0; t < duration; t++) {
    for (size_t i = 0; i < NUMTRADES; i++) {
      decay_book(book);
      int64_t price = (int64_t) llroundf(price_dist(gen));
      int64_t qty = (int64_t) llroundf(qty_dist(gen));
      limit_order(book, price, qty);
    }
    // float ret = (float) (book.bid_head->price - start_price) / start_price;
    float ret = (double) (mid_price(book) - start_price) * 100 / start_price;
    sum1[t] += ret;
    sum2[t] += ret * ret;
  }
  // Testing
  curr = book.ask_head;
  // for (size_t i = 0; i < 50; i++) {
  //   std::cout << curr->price << " - " << curr->size << '\n';
  //   curr = curr->next;
  // }
}

bool run_mc(frame& book, size_t num, size_t duration, bool in_trade = false) {
  // Accumulations for mean and std
  std::vector<double> sum1(duration);
  std::vector<double> sum2(duration);

  // Do simulations
  for (size_t i = 0; i < num; i++) {
    if (i % 100000 == 0) std::cout << "%" << std::flush;
    // Make copy
    frame cpy{};
    copy_frame(book, cpy);

    predict_change(cpy, duration, sum1, sum2);

    free_lists(cpy);
  }

  // Calculate the mean and variance at each step
  for (size_t i = 0; i < duration; i++) {
    float e = sum1[i] / num;
    if (e < 0) return false;
    float e2 = sum2[i] / num;
    // Make sum 1 mean and sum 2 variance
    sum1[i] = e;
    sum2[i] = e2 - (e * e);
    // std::cout << sum1[i] << "% | " << sum2[i] << std::endl;
  }

  if (in_trade && sum1[sum1.size() - 1] > 0.01) return true;
  if (sum1[sum1.size() - 1] > 0.04) return true;

  // If expected good then true otherwise false
  return false;
}
