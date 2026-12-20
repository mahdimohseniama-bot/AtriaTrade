import asyncio
import json
import time
from datetime import datetime, timezone

import aiohttp

API_URL = "https://api.wallex.ir/v1/depth?symbol=BTCTMN"
REQUEST_TIMEOUT_SECONDS = 8
POLL_INTERVAL_SECONDS = 1.0


def parse_depth(data):
    result = data.get("result") or {}
    bids = result.get("bid") or []
    asks = result.get("ask") or []

    if not bids or not asks:
        raise ValueError("Order book has no bid or ask levels")

    bid = float(bids[0]["price"])
    ask = float(asks[0]["price"])

    if bid <= 0 or ask <= 0 or ask < bid:
        raise ValueError(f"Invalid best prices: bid={bid}, ask={ask}")

    mid = (bid + ask) / 2.0
    spread_bps = (ask - bid) / mid * 10000.0

    bid_volume = sum(float(level.get("sum", 0)) for level in bids[:5])
    ask_volume = sum(float(level.get("sum", 0)) for level in asks[:5])
    total_volume = bid_volume + ask_volume
    imbalance = (bid_volume - ask_volume) / total_volume if total_volume else 0.0

    return bid, ask, mid, spread_bps, imbalance


async def main():
    timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS)
    headers = {"User-Agent": "AtriaTrade-Paper-Monitor/1.0"}
    tick = 0

    print("[INFO] Read-only Wallex order-book monitor started.", flush=True)
    print("[INFO] Press Ctrl+C to stop. No orders will be submitted.", flush=True)

    async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
        while True:
            started = time.monotonic()
            tick += 1
            stamp = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")

            try:
                async with session.get(API_URL) as response:
                    if response.status != 200:
                        body = (await response.text())[:200].replace("\\n", " ")
                        print(
                            f"[{stamp}] [HTTP_ERROR] status={response.status} body={body}",
                            flush=True,
                        )
                    else:
                        data = await response.json(content_type=None)
                        bid, ask, mid, spread, imbalance = parse_depth(data)
                        print(
                            f"[{stamp}] [TICK {tick:06d}] "
                            f"bid={bid:,.0f} ask={ask:,.0f} mid={mid:,.0f} "
                            f"spread={spread:.2f}bps imbalance={imbalance:+.3f}",
                            flush=True,
                        )

            except asyncio.CancelledError:
                raise
            except Exception as exc:
                print(
                    f"[{stamp}] [ERROR] {type(exc).__name__}: {exc}",
                    flush=True,
                )

            elapsed = time.monotonic() - started
            await asyncio.sleep(max(0.1, POLL_INTERVAL_SECONDS - elapsed))


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\\n[INFO] Monitor stopped by user.", flush=True)
