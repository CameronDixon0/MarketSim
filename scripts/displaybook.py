import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
import struct
import os

# --- Configuration ---
DEPTH_LIMIT = 50  # 50 levels per side (100 pairs total)
STRUCT_FMT = "<qf" + "f" * (DEPTH_LIMIT * 2 * 2)  # int64 + float32 + 200 float32s
STRUCT_SIZE = struct.calcsize(STRUCT_FMT)
ORDERBOOK_FILE = "data/xrpusdt.bin"  # Replace with your actual file path

# --- Data reading ---
file_position = 0

def get_orderbook():
    global file_position
    
    if not os.path.exists(ORDERBOOK_FILE):
        return [], []
    
    try:
        with open(ORDERBOOK_FILE, 'rb') as f:
            f.seek(file_position)
            data = f.read(STRUCT_SIZE)
            
            if len(data) < STRUCT_SIZE:
                file_position = 0
                f.seek(0)
                data = f.read(STRUCT_SIZE)
                
                if len(data) < STRUCT_SIZE:
                    return [], []
            
            file_position += STRUCT_SIZE
            unpacked = struct.unpack(STRUCT_FMT, data)
            timestamp_ms = unpacked[0]
            volume = unpacked[1]
            
            bids = []
            asks = []
            offset = 2
            
            for i in range(DEPTH_LIMIT):
                price = unpacked[offset + i * 2]
                qty = unpacked[offset + i * 2 + 1]
                if price > 0 and qty > 0:
                    bids.append((price, qty))
            
            offset += DEPTH_LIMIT * 2
            
            for i in range(DEPTH_LIMIT):
                price = unpacked[offset + i * 2]
                qty = unpacked[offset + i * 2 + 1]
                if price > 0 and qty > 0:
                    asks.append((price, qty))
            
            return bids, asks
            
    except Exception as e:
        print(f"Error reading orderbook: {e}")
        return [], []

# --- Plot setup ---
fig, ax = plt.subplots(figsize=(10, 8))

def update(frame):
    ax.clear()
    bids, asks = get_orderbook()
    
    if not bids and not asks:
        ax.text(0.5, 0.5, 'No data available', 
                ha='center', va='center', transform=ax.transAxes)
        ax.set_xlabel("Size")
        ax.set_ylabel("Price")
        ax.set_title("Realtime Order Book")
        return
    
    bid_prices = [p for p, s in bids]
    bid_sizes = [s for p, s in bids]
    ask_prices = [p for p, s in asks]
    ask_sizes = [s for p, s in asks]
    
    # Use thin bars with height parameter
    bar_height = 0.0001
    ax.barh(bid_prices, bid_sizes, height=bar_height, color="green", alpha=0.7, label="Bids")
    ax.barh(ask_prices, ask_sizes, height=bar_height, color="red", alpha=0.7, label="Asks")
    
    ax.set_xlabel("Size")
    ax.set_ylabel("Price")
    ax.set_title("Realtime Order Book")
    ax.legend(loc="lower right")
    ax.grid(True, alpha=0.3, linestyle='--', linewidth=0.5)
    
    # Add spread info
    if bids and asks:
        best_bid = max(bid_prices)
        best_ask = min(ask_prices)
        ax.axhline(y=best_bid, color='green', linestyle='--', alpha=0.5, linewidth=0.8)
        ax.axhline(y=best_ask, color='red', linestyle='--', alpha=0.5, linewidth=0.8)

ani = FuncAnimation(fig, update, interval=1000, cache_frame_data=False)
plt.show()
