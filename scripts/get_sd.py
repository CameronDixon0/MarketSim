import pandas as pd
import matplotlib.pyplot as plt

def main(input_path, output_path):
    # Columns because input CSV has no headers
    cols = [
        "id",
        "price",
        "qty",
        "quoteQty",
        "time_microseconds",
        "isBuyerMaker",
        "isBestPrice"
    ]

    df = pd.read_csv(input_path, names=cols)

    # Convert timestamp to seconds
    df["second"] = df["time_microseconds"] // 1_000_000

    close_df = (
        df.groupby("second")
                 .tail(1)[["second", "price"]]
                 .rename(columns={"price": "close_price"})
                 .sort_values("second")
    )

    std_df = (
        df.groupby("second")["price"]
          .std()
          .reset_index(name="price_std")
    )

    merged = close_df.merge(std_df, on="second", how="left")

    merged["price_std_rel"] = merged["price_std"] / merged["close_price"]

    std_df = merged.dropna(subset=["price_std"])
    avg_price_std = std_df["price_std"].mean()
    print("Average per-second standard deviation of trade prices:", avg_price_std)

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Per-second stats, volatility, and scatterplot")
    parser.add_argument("input_csv")
    parser.add_argument("output_csv")
    args = parser.parse_args()
    main(args.input_csv, args.output_csv)
