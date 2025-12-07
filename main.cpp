#include <iostream>
#include "types.hpp"
#include "helpers.hpp"
#include "sim.hpp"
#include <random>
#include <vector>

int main(int argc, char* argv[]) {
  if (argc != 2) {
    std::cout << "needs an argument" << std::endl;
    return 1;
  }

  std::vector<frame> frames;
  // Read in the past data
  std::cout << "Reading in past data... " << std::flush;
  load_past_data(argv[1], frames, 50);
  std::cout << "Done." << std::endl;

  // for (size_t i = 0; i < 1; i++) {
  //   display_orderbook(frames[i], 20, false);
  // }

  // node* curr = frames[0].ask_head;
  // size_t i = 0;
  // while (curr != nullptr) {
  //   i++;
  //   std::cout << curr << std::endl;
  //   curr = curr->next;
  // }
  // std::cout << curr << std::endl;
  // std::cout << i << std::endl;

  int64_t entry_price = 0;
  double balance = 1000;
  bool in_trade = false;

  std::cout << frames.size() << std::endl;

  for (size_t idx = 0; idx < 50000; idx++) {
    std::cout << "\r Position: " << idx;
    if (!run_mc(frames[idx], 50000, 5, in_trade)) {
      if (!in_trade) continue;
      in_trade = false;
      double profit = 1000 * ((double) (frames[idx].bid_head->price - entry_price) / entry_price);
      balance += profit;
      std::cout << " - SELL @ " << frames[idx].bid_head->price << std::endl;
      std::cout << "Profit: " << profit << " | " << "Balance: " << balance << std::endl;
      continue;
    }
    if (in_trade) continue;
    entry_price = frames[idx].ask_head->price;
    std::cout << " - BUY @ " << entry_price << std::endl;
    in_trade = true;

    // int64_t start_price = mid_price(frames[start_idx]);
    // std::cout << "Result:" <<std::endl;
    // for (size_t i = start_idx; i < start_idx + 5; i++) {
    //   std::cout << (double) ((mid_price(frames[i]) - start_price) * 100 / start_price) << '%' << std::endl;
    // }
  }

  return 0;
}
