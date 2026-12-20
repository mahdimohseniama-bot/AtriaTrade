import asyncio
import json
import os
import time
from datetime import datetime, timezone
import aiohttp

API_URL = "https://api.wallex.ir/v1/depth?symbol=BTCTMN"
LOG_FILE = "logs/market_wallex.log"
POLL_INTERVAL = 2.0  # seconds

async def main():
    os.makedirs("logs", exist_ok=True)
    print("==================================================================================")
    print("[ATRIA-LOGGER] Structured Wallex Live Feed Initialized (Read-Only / Safe Mode)")
    print(f"Target: {API_URL} | Interval: {POLL_INTERVAL}s | Log: {LOG_FILE}")
    print("==================================================================================", flush=True)

    timeout = aiohttp.ClientTimeout(total=10)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        tick = 0
        while True:
            start_time = time.monotonic()
            tick += 1
            timestamp = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
            
            try:
                async with session.get(API_URL) as response:
                    if response.status != 200:
                        msg = f"[{timestamp}] [HTTP_WARN] Status: {response.status}"
                        print(msg, flush=True)
                        with open(LOG_FILE, "a", encoding="utf-8") as f:
                            f.write(msg + "\n")
                    else:
                        payload = await response.json(content_type=None)
                        result = payload.get("result", {})
                        bids = result.get("bid", [])
                        asks = result.get("ask", [])
                        
                        if bids and asks:
                            best_bid = float(bids[0]["price"])
                            best_ask = float(asks[0]["price"])
                            mid = (best_bid + best_ask) / 2.0
                            spread_bps = (best_ask - best_bid) / mid * 10000.0
                            
                            bid_vol = sum(float(x.get("sum", 0)) for x in bids[:5])
                            ask_vol = sum(float(x.get("sum", 0)) for x in asks[:5])
                            total_vol = bid_vol + ask_vol
                            imbalance = (bid_vol - ask_vol) / total_vol if total_vol else 0.0
                            
                            log_entry = {
                                "tick": tick,
                                "timestamp": timestamp,
                                "bid": best_bid,
                                "ask": best_ask,
                                "mid": mid,
                                "spread_bps": round(spread_bps, 2),
                                "imbalance": round(imbalance, 3)
                            }
                            
                            # Clean structured line output
                            line = (
                                f"[{timestamp}] [TICK #{tick:04d}] "
                                f"Bid: {best_bid:,.0f} | Ask: {best_ask:,.0f} | "
                                f"Mid: {mid:,.0f} | Spread: {spread_bps:.2f}bps | "
                                f"Imb: {imbalance:+.3f}"
                            )
                            print(line, flush=True)
                            with open(LOG_FILE, "a", encoding="utf-8") as f:
                                f.write(json.dumps(log_entry) + "\n")
                        else:
                            print(f"[{timestamp}] [WARN] Empty orderbook levels received.", flush=True)
            except Exception as e:
                err_msg = f"[{timestamp}] [ERROR] {type(e).__name__}: {e}"
                print(err_msg, flush=True)
                with open(LOG_FILE, "a", encoding="utf-8") as f:
                    f.write(err_msg + "\n")
            
            elapsed = time.monotonic() - start_time
            await asyncio.sleep(max(0.1, POLL_INTERVAL - elapsed))

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[INFO] Structured logger stopped cleanly by user.", flush=True)
