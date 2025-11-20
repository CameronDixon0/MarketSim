import struct
import sqlite3
from collections import defaultdict
from tqdm import tqdm

record_struct = struct.Struct("<200f")

conn = sqlite3.connect("data/past_data.db")
cur = conn.cursor()

# -- load all bids in one query --
bids = defaultdict(list)
for item_id, price, size in tqdm(cur.execute(
    "SELECT item_id, price, size FROM bids ORDER BY item_id, price DESC"
)):
    bids[item_id].append((float(price), float(size)))

# -- load all asks in one query --
asks = defaultdict(list)
for item_id, price, size in tqdm(cur.execute(
    "SELECT item_id, price, size FROM asks ORDER BY item_id, price ASC"
)):
    asks[item_id].append((float(price), float(size)))

# -- get distinct item_ids --
item_ids = sorted(set(bids.keys()) | set(asks.keys()))
item_ids = [i for i in item_ids if i >= 2]

with open("data/past_data", "wb") as f:
    for raw_id in tqdm(item_ids):
        item_id = raw_id - 2

        bid_rows = bids[raw_id][:50]
        ask_rows = asks[raw_id][:50]

        # pad
        bid_rows += [(0.0, 0.0)] * (50 - len(bid_rows))
        ask_rows += [(0.0, 0.0)] * (50 - len(ask_rows))

        # flatten
        record_floats = (
            [p for p, s in bid_rows] +
            [s for p, s in bid_rows] +
            [p for p, s in ask_rows] +
            [s for p, s in ask_rows]
        )

        f.write(record_struct.pack(*record_floats))

conn.close()
