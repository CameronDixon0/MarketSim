#include <iostream>
#include "types.hpp"
#include "helpers.hpp"
#include <vector>

/**

Model params:
- Market order rate | volume, volatility
- Market order size mean
- Market order size s.d.
- Limit order rate | volume, volatility
- Limit order size mean
- Limit order size s.d.
- Limit order price mean
- Limit order price s.d.
- Probability of order book position staying | volume, volatility

*/

int main(int argc, char* argv[]) {
  if (argc != 2) return 1;

  std::vector<frame> frames;
  frames.reserve(4087767);

  // Read in the past data
  std::cout << "Reading in past data... " << std::flush;
  load_past_data(argv[1], frames);
  std::cout << "Done." << std::endl;


  return 0;
}
