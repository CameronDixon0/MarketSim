"""
xrpusdt_depth_display.py

Binance combined websocket (depth + trade) order book for SPOT XRPUSDT (depth=20).
Displays the order book in the terminal with real-time updates.
Also saves snapshots to a binary file once per second.

Usage: python xrpusdt_depth_display.py
Press Ctrl+C to exit.
"""

import asyncio
import aiohttp
import json
import struct
import time
from collections import deque
import os
import sys
import signal

import websockets

# CONFIG
SYMBOL = "XRPUSDT"
SYMBOL_LOWER = SYMBOL.lower()
DEPTH_LIMIT = 50
# Use combined stream endpoint (one websocket)
WS_ENDPOINT = f"wss://stream.binance.com:9443/stream?streams={SYMBOL_LOWER}@depth/{SYMBOL_LOWER}@trade"
REST_DEPTH_URL = "https://api.binance.com/api/v3/depth"
OUTFILE = "timp.bin"

# Struct format:
# int64 timestamp (ms) + float32 volume + 40 pairs (price, qty) as float32 => 1 int64 + 81 float32
# packing: '<q' + 'f' + 'f'*80
STRUCT_FMT = "<qf" + "f" * (DEPTH_LIMIT * 2 * 2)
STRUCT_SIZE = struct.calcsize(STRUCT_FMT)

class LocalOrderBook:
    def __init__(self):
        self.bids = {}  # price -> qty
        self.asks = {}  # price -> qty

    def apply_snapshot(self, bids, asks):
        """bids/asks: list of (price_str, qty_str) from REST snapshot"""
        self.bids = {}
        self.asks = {}
        for p, q in bids:
            p_f, q_f = float(p), float(q)
            if q_f != 0.0:
                self.bids[p_f] = q_f
        for p, q in asks:
            p_f, q_f = float(p), float(q)
            if q_f != 0.0:
                self.asks[p_f] = q_f

    def apply_diff(self, bid_updates, ask_updates):
        """
        bid_updates / ask_updates: list of [price_str, qty_str]
        per Binance: if qty == 0 remove the price level, else set/update qty
        """
        for p_str, q_str in bid_updates:
            p = float(p_str); q = float(q_str)
            if q == 0.0:
                self.bids.pop(p, None)
            else:
                self.bids[p] = q
        for p_str, q_str in ask_updates:
            p = float(p_str); q = float(q_str)
            if q == 0.0:
                self.asks.pop(p, None)
            else:
                self.asks[p] = q

    def top_n(self, n):
        """
        Return (bids_list, asks_list)
        bids_list: list of (price: float, qty: float) sorted descending by price (best bid first)
        asks_list: list sorted ascending by price (best ask first)
        padded with (0.0, 0.0) if fewer than n levels.
        """
        bids_sorted = sorted(self.bids.items(), key=lambda x: -x[0])[:n]
        asks_sorted = sorted(self.asks.items(), key=lambda x: x[0])[:n]
        
        while len(bids_sorted) < n:
            bids_sorted.append((0.0, 0.0))
        while len(asks_sorted) < n:
            asks_sorted.append((0.0, 0.0))
        return bids_sorted, asks_sorted

def display_orderbook(bids, asks, symbol, update_freq=0.0, total_updates=0, snapshots_saved=0, traded_volume=0.0):
    """Display the order book in a formatted way"""
    # Clear screen (works on Unix/Linux/Mac and Windows)
    os.system('cls' if os.name == 'nt' else 'clear')
    
    # Count non-zero levels (depth)
    bid_depth = sum(1 for p, q in bids if p > 0 and q > 0)
    ask_depth = sum(1 for p, q in asks if p > 0 and q > 0)
    
    print(f"\n{'='*70}")
    print(f"{symbol} Order Book - {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Depth: {bid_depth} bids / {ask_depth} asks | Updates: {total_updates}")
    print(f"Frequency: {update_freq:.2f} updates/sec | Snapshots Saved: {snapshots_saved}")
    print(f"Traded Volume (last sec): {traded_volume:,.2f} XRP")
    print(f"{'='*70}\n")
    
    # Calculate spread if we have both bids and asks
    spread = ""
    if bids and asks:
        best_bid = bids[0][0]
        best_ask = asks[0][0]
        if best_bid > 0 and best_ask > 0:
            spread_val = best_ask - best_bid
            spread_pct = (spread_val / best_bid) * 100 if best_bid > 0 else 0
            spread = f"Spread: ${spread_val:.6f} ({spread_pct:.4f}%)"
    
    # Header
    print(f"{'BIDS (Buy Orders)':<35} | {'ASKS (Sell Orders)':<35}")
    print(f"{'Price':<15} {'Quantity':<15} | {'Price':<15} {'Quantity':<15}")
    print(f"{'-'*35} | {'-'*35}")
    
    # Display order book levels side by side
    max_levels = max(len(bids), len(asks))
    for i in range(max_levels):
        bid_str = ""
        ask_str = ""
        
        if i < len(bids):
            bid_price, bid_qty = bids[i]
            if bid_price > 0:
                bid_str = f"\033[92m{bid_price:<15.6f}\033[0m {bid_qty:<15.2f}"
            else:
                bid_str = f"{'':<35}"
        else:
            bid_str = f"{'':<35}"
        
        if i < len(asks):
            ask_price, ask_qty = asks[i]
            if ask_price > 0:
                ask_str = f"\033[91m{ask_price:<15.6f}\033[0m {ask_qty:<15.2f}"
            else:
                ask_str = f"{'':<35}"
        else:
            ask_str = f"{'':<35}"
        
        print(f"{bid_str} | {ask_str}")
    
    if spread:
        print(f"\n{spread}")
    print(f"\n{'='*70}")

async def fetch_snapshot(session):
    """
    GET /api/v3/depth?symbol=SYMBOL&limit=DEPTH_LIMIT
    Returns JSON with: lastUpdateId, bids, asks
    """
    params = {"symbol": SYMBOL, "limit": str(DEPTH_LIMIT)}
    async with session.get(REST_DEPTH_URL, params=params, timeout=10) as resp:
        resp.raise_for_status()
        data = await resp.json()
        return data

async def websocket_listener(ws_uri, event_queue: asyncio.Queue, stop_event: asyncio.Event):
    """
    Listens to the websocket and pushes JSON depth update and trade events into event_queue.
    If the ws closes, pushes {"_type": "ws_closed"}.
    """
    reconnect_delay = 1.0
    while not stop_event.is_set():
        try:
            async with websockets.connect(ws_uri, ping_interval=20, ping_timeout=10) as ws:
                reconnect_delay = 1.0
                while not stop_event.is_set():
                    try:
                        msg = await asyncio.wait_for(ws.recv(), timeout=30)
                    except asyncio.TimeoutError:
                        # send a ping implicitly by continuing; websockets lib handles pings
                        continue
                    except websockets.ConnectionClosed:
                        await event_queue.put({"_type": "ws_closed"})
                        break

                    try:
                        obj = json.loads(msg)
                    except Exception:
                        continue

                    # Combined stream messages have {"stream": "...", "data": {...}}
                    payload = obj.get("data", obj)

                    # Push both depthUpdate and trade events into the queue
                    ev_type = payload.get("e")
                    if ev_type in ("depthUpdate", "trade"):
                        await event_queue.put(payload)
                    # ignore other messages
        except Exception:
            # Transient connection error: notify main loop to try resync
            try:
                await event_queue.put({"_type": "ws_closed"})
            except Exception:
                pass
            await asyncio.sleep(reconnect_delay)
            reconnect_delay = min(reconnect_delay * 2, 30.0)

    # final marker
    try:
        await event_queue.put({"_type": "ws_closed"})
    except Exception:
        pass

async def display_main():
    ws_uri = WS_ENDPOINT
    event_queue: asyncio.Queue = asyncio.Queue()
    stop_event = asyncio.Event()

    ws_task = asyncio.create_task(websocket_listener(ws_uri, event_queue, stop_event))

    buffered = deque()
    lob = LocalOrderBook()
    lastUpdateId = None

    async with aiohttp.ClientSession() as session:
        try:
            snapshot = await fetch_snapshot(session)
        except Exception as e:
            stop_event.set()
            ws_task.cancel()
            raise RuntimeError("Failed to fetch initial REST snapshot: " + repr(e))

        lastUpdateId = int(snapshot["lastUpdateId"])
        lob.apply_snapshot(snapshot.get("bids", []), snapshot.get("asks", []))

        # Drain any immediate events from queue into buffered
        while True:
            try:
                ev = event_queue.get_nowait()
                buffered.append(ev)
            except asyncio.QueueEmpty:
                break

        def _drain_buffer_and_validate():
            nonlocal lastUpdateId
            # filter depthUpdate events only for synchronization
            depth_events = [e for e in buffered if e.get("e") == "depthUpdate"]
            if not depth_events:
                return True
            first = depth_events[0]
            U = int(first["U"]); u = int(first["u"])
            # per Binance docs: ensure U <= lastUpdateId+1 <= u
            if not (U <= lastUpdateId + 1 <= u):
                return False
            for ev in depth_events:
                evU = int(ev["U"]); evu = int(ev["u"])
                if evu <= lastUpdateId:
                    continue
                lob.apply_diff(ev.get("b", []), ev.get("a", []))
                lastUpdateId = evu
            return True

        ok = _drain_buffer_and_validate()
        if not ok:
            attempts = 0
            while not ok and attempts < 5:
                await asyncio.sleep(0.5)
                snapshot = await fetch_snapshot(session)
                lastUpdateId = int(snapshot["lastUpdateId"])
                lob.apply_snapshot(snapshot.get("bids", []), snapshot.get("asks", []))
                ok = _drain_buffer_and_validate()
                attempts += 1
            if not ok:
                stop_event.set()
                ws_task.cancel()
                raise RuntimeError("Failed to synchronize orderbook after multiple attempts.")

        # Display loop settings
        display_interval = 0.5  # Update display twice per second
        save_interval = 1.0  # Save to file once per second
        last_display = time.time()
        last_save = time.time()
        
        # Update frequency tracking
        total_updates = 0
        snapshots_saved = 0
        update_times = deque(maxlen=100)  # Track last 100 update timestamps
        
        # Trade volume tracking (per second)
        current_second_volume = 0.0
        last_saved_volume = 0.0
        
        # Open output file
        f = open(OUTFILE, "ab")
        
        try:
            while True:
                try:
                    ev = await asyncio.wait_for(event_queue.get(), timeout=0.1)
                except asyncio.TimeoutError:
                    ev = None

                if ev is not None:
                    # special marker: websocket closed -> try resync
                    if ev.get("_type") == "ws_closed":
                        # Attempt to resync via REST snapshot
                        try:
                            snapshot = await fetch_snapshot(session)
                        except Exception:
                            # if fetch fails, wait a bit and continue loop
                            await asyncio.sleep(0.5)
                            continue
                        lastUpdateId = int(snapshot["lastUpdateId"])
                        lob.apply_snapshot(snapshot.get("bids", []), snapshot.get("asks", []))
                        buffered.clear()
                        while True:
                            try:
                                extra = event_queue.get_nowait()
                                buffered.append(extra)
                            except asyncio.QueueEmpty:
                                break
                        if not _drain_buffer_and_validate():
                            # if still not OK, wait and loop (websocket_listener will reconnect)
                            await asyncio.sleep(0.5)
                            continue

                    elif ev.get("e") == "depthUpdate":
                        U = int(ev["U"]); u = int(ev["u"])
                        if u <= lastUpdateId:
                            continue
                        if U > lastUpdateId + 1:
                            # Gap -> full resync
                            try:
                                snapshot = await fetch_snapshot(session)
                            except Exception:
                                await asyncio.sleep(0.5)
                                continue
                            lastUpdateId = int(snapshot["lastUpdateId"])
                            lob.apply_snapshot(snapshot.get("bids", []), snapshot.get("asks", []))
                            continue
                        lob.apply_diff(ev.get("b", []), ev.get("a", []))
                        lastUpdateId = u
                        
                        # Track this update
                        total_updates += 1
                        update_times.append(time.time())

                    elif ev.get("e") == "trade":
                        # Track trade volume
                        # Trade event format: {"e":"trade","E":123456789,"s":"XRPUSDT","t":12345,"p":"0.001","q":"100","T":123456785000}
                        qty = float(ev.get("q", 0) or 0)
                        current_second_volume += qty
                        # Note: we don't increment total_updates for trade events (separate)
                
                now = time.time()
                
                # Save to binary file once per second
                if now - last_save >= save_interval:
                    ts_ms = int(now * 1000)  # integer milliseconds
                    bids_top, asks_top = lob.top_n(DEPTH_LIMIT)
                    
                    # Use the accumulated volume for this second
                    volume_to_save = current_second_volume
                    last_saved_volume = volume_to_save
                    
                    # Reset volume counter for next second
                    current_second_volume = 0.0
                    
                    # Build values: ts, volume, then bids (price, qty), then asks (price, qty)
                    values = [ts_ms, volume_to_save]
                    for p, q in bids_top:
                        values.append(float(p))
                        values.append(float(q))
                    for p, q in asks_top:
                        values.append(float(p))
                        values.append(float(q))

                    # Pack and write to file
                    try:
                        buf = struct.pack(STRUCT_FMT, *values)
                        f.write(buf)
                        f.flush()
                        snapshots_saved += 1
                    except struct.error as e:
                        # If packing fails due to unexpected sizes, skip this save
                        print("Struct packing error:", e)
                    last_save = now
                
                # Display update
                if now - last_display >= display_interval:
                    # Calculate update frequency from recent updates
                    update_freq = 0.0
                    if len(update_times) >= 2:
                        time_span = update_times[-1] - update_times[0]
                        if time_span > 0:
                            update_freq = (len(update_times) - 1) / time_span
                    
                    bids_top, asks_top = lob.top_n(DEPTH_LIMIT)
                    display_orderbook(bids_top, asks_top, SYMBOL, update_freq, total_updates, snapshots_saved, last_saved_volume)
                    last_display = now

        finally:
            f.close()
            stop_event.set()
            ws_task.cancel()

async def main():
    loop = asyncio.get_event_loop()

    # allow graceful shutdown on SIGINT/SIGTERM
    stop = asyncio.Event()

    def _signal_handler(sig, frame):
        stop.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, lambda s, f: _signal_handler(s, f))
        except Exception:
            pass

    try:
        print("Starting order book display for XRPUSDT (combined stream)...")
        print("Press Ctrl+C to exit\n")
        await display_main()
    except KeyboardInterrupt:
        print("\n\nStopping order book display...")
    except Exception as e:
        print("Recorder terminated with error:", e)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nExit requested by user.")
        sys.exit(0)
