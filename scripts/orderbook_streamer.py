"""
xrpusdt_depth_recorder.py

Binance-recommended local order book for SPOT XRPUSDT (depth=20).
Writes one binary snapshot per second with layout:

[timestamp_ms (int64),
 bid1_price (float64), bid1_qty (float64),
 ...
 bid20_price, bid20_qty,
 ask1_price, ask1_qty,
 ...
 ask20_price, ask20_qty]

Timestamp: int (ms)
Prices/qtys: float (double)
"""

import asyncio
import aiohttp
import json
import struct
import time
from collections import deque

import websockets

# CONFIG
SYMBOL = "XRPUSDT"
SYMBOL_LOWER = SYMBOL.lower()
DEPTH_LIMIT = 20
WS_ENDPOINT = f"wss://stream.binance.com:9443/ws/{SYMBOL_LOWER}@depth"
REST_DEPTH_URL = "https://api.binance.com/api/v3/depth"  # spot REST endpoint
OUTFILE = "xrpusdt_depth20.bin"

# Struct format:
# int64 timestamp (ms) + 40 pairs (price, qty) as float64 => 1 + 40*2 = 81 numeric values
# packing: '<q' + 'd'*80
STRUCT_FMT = "<q" + "d" * (DEPTH_LIMIT * 2 * 2)
STRUCT_SIZE = struct.calcsize(STRUCT_FMT)

# simple helper to convert string price/qty to float
def _to_f(pq):
    p, q = pq
    return float(p), float(q)

# Orderbook representation using dict price->qty (floats). We'll extract sorted top-N when needed.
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

async def fetch_snapshot(session):
    """
    GET /api/v3/depth?symbol=SYMBOL&limit=DEPTH_LIMIT
    Returns JSON with: lastUpdateId, bids, asks
    """
    params = {"symbol": SYMBOL, "limit": str(DEPTH_LIMIT)}
    async with session.get(REST_DEPTH_URL, params=params, timeout=10) as resp:
        resp.raise_for_status()
        data = await resp.json()
        # expected keys: lastUpdateId, bids, asks
        return data

async def websocket_listener(ws_uri, event_queue: asyncio.Queue, stop_event: asyncio.Event):
    """
    Listens to the websocket and pushes JSON depth update events into event_queue.
    The raw depth update payload for spot is like:
    {
      "e": "depthUpdate",
      "E": 123456789,        # event time
      "s": "BNBBTC",
      "U": 157,              # first update id in event
      "u": 160,              # final update id in event
      "b": [ ["0.0024", "10"] ],  # bids to update
      "a": [ ["0.0026", "12"] ]   # asks to update
    }
    See Binance docs for details.
    """
    # connect
    async with websockets.connect(ws_uri, ping_interval=20, ping_timeout=10) as ws:
        # subscribe explicitly (optional if using raw stream with /ws/<streamname>)
        # For the raw /ws/<stream> connection, you receive messages for that stream without subscribing.
        # We'll just read messages below.
        while not stop_event.is_set():
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=30)
            except asyncio.TimeoutError:
                # keep loop alive; websockets library should handle pings/pongs automatically
                continue
            except websockets.ConnectionClosed:
                # connection dropped - signal to main to resync
                await event_queue.put({"_type": "ws_closed"})
                return
            # messages may be either combined stream objects or raw payload; for /ws/<stream> it's raw payload
            try:
                obj = json.loads(msg)
            except Exception:
                continue
            # Only depthUpdate events are relevant
            # If running on combined streams you'd get { "stream": "...", "data": {...} }
            if "stream" in obj and "data" in obj:
                payload = obj["data"]
            else:
                payload = obj
            if payload.get("e") == "depthUpdate":
                # push the event to the queue for processing
                await event_queue.put(payload)
            # ignore other events
    # when socket context exits, flag closed
    await event_queue.put({"_type": "ws_closed"})

async def recorder_main(outfile_path: str):
    ws_uri = WS_ENDPOINT  # raw stream /ws/<streamName> returns the stream's messages directly
    event_queue: asyncio.Queue = asyncio.Queue()
    stop_event = asyncio.Event()

    # Start the websocket listener task (it will buffer events into event_queue)
    ws_task = asyncio.create_task(websocket_listener(ws_uri, event_queue, stop_event))

    # We'll buffer events that arrive before we have a snapshot
    buffered = deque()

    # Create local order book
    lob = LocalOrderBook()
    lastUpdateId = None

    async with aiohttp.ClientSession() as session:
        # 1) Collect events for a short time (we'll poll the queue and buffer everything until snapshot is fetched)
        # Start a small task to drain incoming events into buffer until snapshot is acquired.
        # We'll attempt to fetch snapshot immediately; but we must have buffered events that arrived earlier.
        # So: read queue non-blocking until we fetch snapshot.
        # Fetch REST snapshot (this may take ~100-500ms)
        try:
            snapshot = await fetch_snapshot(session)
        except Exception as e:
            stop_event.set()
            ws_task.cancel()
            raise RuntimeError("Failed to fetch initial REST snapshot: " + repr(e))

        # snapshot contains: lastUpdateId, bids, asks
        lastUpdateId = int(snapshot["lastUpdateId"])
        lob.apply_snapshot(snapshot.get("bids", []), snapshot.get("asks", []))

        # After getting snapshot, we must apply any buffered events with u > lastUpdateId.
        # But because we did not buffer before opening snapshot here (we opened ws already which
        # was filling event_queue), drain event_queue to a small list and then process in order.
        # We'll collect all currently queued events first (non-blocking)
        while True:
            try:
                ev = event_queue.get_nowait()
                buffered.append(ev)
            except asyncio.QueueEmpty:
                break

        # now process buffered events in order
        # per Binance docs:
        #  - drop any event where u <= lastUpdateId
        #  - the first event to process must have U <= lastUpdateId + 1 <= u
        #  - otherwise resync (throw away book and re-fetch snapshot)
        # We'll implement that check.
        def _drain_buffer_and_validate():
            nonlocal lastUpdateId
            # filter only depthUpdate events (ignore control dicts)
            depth_events = [e for e in buffered if e.get("e") == "depthUpdate"]
            if not depth_events:
                return True  # nothing to apply
            first = depth_events[0]
            U = int(first["U"]); u = int(first["u"])
            if not (U <= lastUpdateId + 1 <= u):
                return False
            # apply all depth events with u > lastUpdateId, in order
            for ev in depth_events:
                evU = int(ev["U"]); evu = int(ev["u"])
                if evu <= lastUpdateId:
                    continue  # already applied in snapshot
                # apply the diff
                lob.apply_diff(ev.get("b", []), ev.get("a", []))
                lastUpdateId = evu
            return True

        ok = _drain_buffer_and_validate()
        if not ok:
            # if validation failed, do a resync loop: fetch snapshot + re-validate
            # to avoid tight loop on repeated failure, do a small backoff
            # (rare in normal conditions)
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
                raise RuntimeError("Failed to synchronize orderbook after multiple attempts. Aborting.")

        # At this point, book is in sync. Now process live events as they come,
        # while also writing snapshot to disk once per second.
        # We'll maintain a simple loop that:
        #   - waits for the next event_queue item with timeout=1 second
        #   - processes all available events in order, handling continuity checks
        #   - every full second writes top-20 to disk

        # Open output file once
        f = open(outfile_path, "ab")

        try:
            # next write time
            write_interval = 1.0
            last_write = time.time()
            while True:
                try:
                    ev = await asyncio.wait_for(event_queue.get(), timeout=write_interval)
                except asyncio.TimeoutError:
                    ev = None

                if ev is None:
                    # no event in this interval --> just write snapshot
                    pass
                else:
                    # special events
                    if ev.get("_type") == "ws_closed":
                        # websocket closed unexpectedly -> try to resync
                        print("WebSocket closed; attempting resync...")
                        # fetch snapshot and clear buffer
                        snapshot = await fetch_snapshot(session)
                        lastUpdateId = int(snapshot["lastUpdateId"])
                        lob.apply_snapshot(snapshot.get("bids", []), snapshot.get("asks", []))
                        # drain remaining queue items into buffer and validate as above
                        buffered.clear()
                        while True:
                            try:
                                extra = event_queue.get_nowait()
                                buffered.append(extra)
                            except asyncio.QueueEmpty:
                                break
                        if not _drain_buffer_and_validate():
                            # If still invalid, try again with backoff
                            await asyncio.sleep(0.5)
                            continue
                        # continue main loop
                    elif ev.get("e") == "depthUpdate":
                        # normal depth update; apply continuity checks:
                        U = int(ev["U"]); u = int(ev["u"])
                        # If event.u <= lastUpdateId -> already applied; ignore
                        if u <= lastUpdateId:
                            continue
                        # If event.U > lastUpdateId + 1 -> gap -> resync
                        if U > lastUpdateId + 1:
                            # gap: need to resync snapshot and re-apply
                            print(f"Gap detected (event.U={U} > lastUpdateId+1={lastUpdateId+1}). Resyncing snapshot...")
                            snapshot = await fetch_snapshot(session)
                            lastUpdateId = int(snapshot["lastUpdateId"])
                            lob.apply_snapshot(snapshot.get("bids", []), snapshot.get("asks", []))
                            # do not apply this event now; it will be processed by normal queue flow
                            continue
                        # else we can apply event
                        lob.apply_diff(ev.get("b", []), ev.get("a", []))
                        lastUpdateId = u
                    else:
                        # ignore other events
                        continue

                # decide if it's time to write snapshot
                now = time.time()
                if now - last_write >= write_interval - 1e-6:
                    # produce binary record and write
                    ts_ms = int(now * 1000)  # integer milliseconds
                    bids_top, asks_top = lob.top_n(DEPTH_LIMIT)
                    # build values: ts, then bids (price, qty), then asks (price, qty)
                    values = [ts_ms]
                    # ensure floats for prices/qtys
                    for p, q in bids_top:
                        values.append(float(p))
                        values.append(float(q))
                    for p, q in asks_top:
                        values.append(float(p))
                        values.append(float(q))

                    # pad to full length (shouldn't be needed because top_n pads)
                    expected_vals = 1 + (DEPTH_LIMIT * 2 * 2)
                    if len(values) < expected_vals:
                        values += [0.0] * (expected_vals - len(values))

                    buf = struct.pack(STRUCT_FMT, *values)
                    if len(buf) != STRUCT_SIZE:
                        raise RuntimeError("Packed struct size mismatch.")
                    f.write(buf)
                    f.flush()
                    last_write = now

        finally:
            f.close()
            stop_event.set()
            ws_task.cancel()

async def main():
    try:
        await recorder_main(OUTFILE)
    except Exception as e:
        print("Recorder terminated with error:", e)

if __name__ == "__main__":
    asyncio.run(main())
