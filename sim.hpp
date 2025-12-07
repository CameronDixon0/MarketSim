#pragma once
#include <vector>
#include "types.hpp"

// Gets the mid price of the order book
double mid_price(frame& book);

// Chooses a side (buy or sell) and simulates a limit order on the book. Turns into a market order if price crosses other side's best.
void limit_order(frame& book, int64_t price, int64_t qty);

// Chooses a side (buy or sell) and simulates a market order on the book
void market_order(frame& book, int64_t qty);

// Randomly decays each level of a book to represent traders cancelling their orders
void decay_book(frame& book);

// Runs a simulation from the current frame and adds the predicted return after n seconds to sum1[n] and the square of the return to sum2[n]
void predict_change(frame& book, size_t duration, std::vector<double>& sum1, std::vector<double>& sum2);

// Runs all the individual simulations and decides to buy or not based on the mean and variance after each second
bool run_mc(frame& book, size_t num, size_t duration, bool in_trade);
