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

  run_mc(frames[0], 100000, 10);

  // std::cout << "expected:" <<std::endl;
  // for (size_t i = 0; i < 50; i++) {
  //   std::cout << frames[1].asks[i].price << " - " << frames[1].asks[i].size << std::endl;
  // }

  return 0;
}
