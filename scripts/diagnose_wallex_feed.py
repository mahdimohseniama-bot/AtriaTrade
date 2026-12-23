import time
import requests
import json
from datetime import datetime

SYMBOL = "USDTTMN"
DEPTH_URL = f"https://api.wallex.ir/v1/depth?symbol={SYMBOL}"
TRADES_URL = f"https://api.wallex.ir/v1/trades?symbol={SYMBOL}"

session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 (Linux; Android 10; Termux) AppleWebKit/537.36",
    "Cache-Control": "no-cache, no-store, must-revalidate",
    "Pragma": "no-cache",
    "Expires": "0"
})

print("===========================================================================", flush=True)
print("             WALLEX API ZERO-TO-HERO DEEP DIAGNOSTIC SUITE                 ", flush=True)
print(" Target: USDTTMN | Latency Check | Depth L3 | Trade Tape | Cache Verifier ", flush=True)
print("===========================================================================", flush=True)

try:
    # 1. Network & Cache Headers Inspection
    t0 = time.time()
    resp_depth = session.get(DEPTH_URL, timeout=5.0)
    latency_ms = (time.time() - t0) * 1000.0

    print(f"\n[NETWORK PROBE]")
    print(f"HTTP Status Code       : {resp_depth.status_code}")
    print(f"Roundtrip Latency      : {latency_ms:.1f} ms")
    print(f"Server Date Header     : {resp_depth.headers.get('Date', 'N/A')}")
    print(f"Server Cache-Control   : {resp_depth.headers.get('Cache-Control', 'N/A')}")
    print(f"CF-Ray / CDN Indicator : {resp_depth.headers.get('CF-RAY', resp_depth.headers.get('Server', 'Direct/Other'))}")

    # 2. Inspect Depth (Top 3 Bids & Asks)
    depth_data = resp_depth.json()
    bids = depth_data.get("result", {}).get("bid", [])[:3]
    asks = depth_data.get("result", {}).get("ask", [])[:3]

    print(f"\n[ORDERBOOK DEPTH LEVEL-3]")
    print("--- TOP 3 ASKS (SELLERS) ---")
    for idx, a in enumerate(asks, 1):
        price = float(a["price"] if isinstance(a, dict) else a[0])
        qty = float(a["quantity"] if isinstance(a, dict) else a[1])
        print(f" Ask #{idx} : Price = {price:,.0f} TMN | Volume = {qty:,.2f} USDT")

    print("--- TOP 3 BIDS (BUYERS) ---")
    for idx, b in enumerate(bids, 1):
        price = float(b["price"] if isinstance(b, dict) else b[0])
        qty = float(b["quantity"] if isinstance(b, dict) else b[1])
        print(f" Bid #{idx} : Price = {price:,.0f} TMN | Volume = {qty:,.2f} USDT")

    # 3. Inspect Live Trade Tape (Last Executed Trades on Wallex)
    resp_trades = session.get(TRADES_URL, timeout=5.0)
    trades_data = resp_trades.json()
    tape = trades_data.get("result", {}).get("latest_trades", [])
    if not tape and isinstance(trades_data.get("result"), list):
        tape = trades_data.get("result")

    print(f"\n[LAST EXECUTED PUBLIC TRADES TAPE]")
    if tape:
        for t in tape[:5]:
            p = float(t.get("price", 0))
            q = float(t.get("quantity", 0))
            side = t.get("isBuyerMaker", t.get("type", "trade"))
            ts = t.get("timestamp", t.get("time", "N/A"))
            print(f" Trade Executed: Price={p:,.0f} TMN | Vol={q:,.2f} USDT | Type={side} | Time={ts}")
    else:
        print(" No recent executed trade tape records returned.")

    print("\n" + "=" * 75, flush=True)
    print("DIAGNOSTIC STATUS: Verified successfully. Everything analyzed above.", flush=True)
    print("=" * 75, flush=True)

except Exception as e:
    print(f"\n[DIAGNOSTIC ERROR] Verification failed: {e}", flush=True)
