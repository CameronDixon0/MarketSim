#include <iostream>
#include <random>
#include <vector>
#include "sim.hpp"
#include "types.hpp"
#include "helpers.hpp"

#define DEPTH 50
#define NUMTRADES 10 // Saw an average of 4 trades per second in december 2025

float mid_price(frame& book) {
  return (float) (book.ask_head->price + book.bid_head->price) / 2;
}

int64_t generate_price(frame& book) {
  std::random_device rd{};
  std::mt19937 gen{rd()};
  std::normal_distribution<float> price{mid_price(book), mid_price(book) * 0.0005f};
  return (int64_t) llroundf(price(gen));
}

int64_t generate_qty(frame& book) {
  std::random_device rd{};
  std::mt19937 gen{rd()};
  std::normal_distribution<float> qty{0, 1680};
  return (int64_t) llroundf(qty(gen));
}

// TODO: delete levels with no qty????
void limit_order(frame& book, int64_t price, int64_t qty) {
  // Sell limit order
  if (qty < 0) {
    qty *= -1;
    // Sell as much as possible
    level* curr = book.bid_head;
    while (curr->price >= price) {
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
  while (curr->price <= price) {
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
  for (size_t i = 0; i < DEPTH; i++) {
    // Decay
  }
}

void predict_change(frame& book, size_t duration, std::vector<float>& sum1, std::vector<float>& sum2) {
  int64_t start_price = book.ask_head->price;
  // Testing
  level* curr = book.ask_head;
  // for (size_t i = 0; i < 50; i++) {
  //   std::cout << curr->price << " - " << curr->size << '\n';
  //   curr = curr->next;
  // }
  // std::cout << "end" << std::endl;
  for (size_t t = 0; t < duration; t++) {
    decay_book(book);
    for (size_t i = 0; i < NUMTRADES; i++) {
      int64_t price = generate_price(book);
      int64_t qty = generate_qty(book);
      limit_order(book, price, qty);
    }
    float ret = (float) (book.bid_head->price - start_price) / start_price;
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

bool run_mc(frame& book, size_t num, size_t duration) {
  // Accumulations for mean and std
  std::vector<float> sum1(duration);
  std::vector<float> sum2(duration);

  // Do simulations
  for (size_t i = 0; i < num; i++) {
    if (i % 5000 == 0) std::cout << "%" << std::flush;
    // Make copy
    frame cpy{};
    copy_frame(book, cpy);

    predict_change(cpy, duration, sum1, sum2);

    free_lists(cpy);
  }

  // Calculate the mean and variance at each step
  for (size_t i = 0; i < duration; i++) {
    float e = sum1[i] / num;
    float e2 = sum2[i] / num;
    // Make sum 1 mean and sum 2 variance
    sum1[i] = e;
    sum2[i] = e2 - (e * e);
    std::cout << sum1[i] << " | " << sum2[i] << std::endl;
  }

  // If expected good then true otherwise false
  return false;
}
