#!/usr/bin/env python3
"""
[ATRIA-ENGINE-V10.0] HIGH-VOLUME MOMENTUM & TREND HARVESTER
Designed for Significant Per-Trade Profits (Hundreds of Thousands TMN)
"""

import os
import sys
import time
import requests
from datetime import datetime

SYMBOL = "USDTTMN"
INITIAL_CAPITAL = 30_000_000.0   # 30M TMN Simulated Capital
ALLOCATION_PCT = 0.50            # 50% per trade (15M TMN)
TARGET_PROFIT_TMN = 350.0        # Target price jump (~175,000 to 250,000 TMN Net Gain)
STOP_LOSS_TMN = 120.0            # Strict structural stop loss
MAKER_FEE = 0.002                # 0.2%
TAKER_FEE = 0.002                # 0.2%

session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64)",
    "Accept": "application/json",
    "Cache-Control": "no-cache"
})

def fetch_orderbook():
    try:
        url = f"https://api.wallex.ir/v1/depth?symbol={SYMBOL}&_={int(time.time()*1000)}"
        r = session.get(url, timeout=2.5)
        if r.status_code == 200:
            res = r.json().get("result", {})
            bids = res.get("bid", [])
            asks = res.get("ask", [])
            if bids and asks:
                b_price = float(bids[0]["price"] if isinstance(bids[0], dict) else bids[0][0])
                b_qty = float(bids[0]["quantity"] if isinstance(bids[0], dict) else bids[0][1])
                a_price = float(asks[0]["price"] if isinstance(asks[0], dict) else asks[0][0])
                a_qty = float(asks[0]["quantity"] if isinstance(asks[0], dict) else asks[0][1])
                return b_price, b_qty, a_price, a_qty
    except Exception:
        pass
    return None, None, None, None

capital = INITIAL_CAPITAL
in_pos = False
entry_price = 0.0
target_price = 0.0
stop_price = 0.0
pos_qty = 0.0
entry_fee = 0.0
entry_time = 0

trade_history = []
tick = 0
prev_bid = 0.0

print("=" * 75)
print("[ATRIA-ENGINE-V10.0] HIGH-VOLUME MOMENTUM ENGINE")
print(f"Simulated Capital: {INITIAL_CAPITAL:,.0f} TMN | Allocation: {ALLOCATION_PCT*100:.0f}%")
print(f"Target Profit Move: +{TARGET_PROFIT_TMN} TMN | Risk Move: -{STOP_LOSS_TMN} TMN")
print("=" * 75)

try:
    while True:
        tick += 1
        bid, b_qty, ask, a_qty = fetch_orderbook()
        now_str = datetime.now().strftime('%H:%M:%S')

        if not bid or not ask:
            time.sleep(1)
            continue

        if not in_pos:
            # Entry condition: Momentum detected and healthy orderbook pressure
            if prev_bid > 0 and bid > prev_bid and b_qty >= a_qty:
                entry_price = ask  # Taker buy at current ask for guaranteed fill
                target_price = entry_price + TARGET_PROFIT_TMN
                stop_price = entry_price - STOP_LOSS_TMN
                
                trade_volume_tmn = capital * ALLOCATION_PCT
                pos_qty = trade_volume_tmn / entry_price
                entry_fee = trade_volume_tmn * TAKER_FEE
                capital -= (trade_volume_tmn + entry_fee)
                
                entry_time = time.time()
                in_pos = True
                print(f"\n--> [BUY ORDER FILLED] Price: {entry_price:,.0f} | Qty: {pos_qty:.2f}U | Vol: {trade_volume_tmn:,.0f} TMN")
                print(f"    Target: {target_price:,.0f} (+{TARGET_PROFIT_TMN}T) | Stop: {stop_price:,.0f} (-{STOP_LOSS_TMN}T)")
            else:
                if tick % 4 == 0:
                    print(f"[{tick:04d}] {now_str} | Bid: {bid:,.0f} | Ask: {ask:,.0f} | Imbalance: {b_qty/a_qty:.2f}x | Waiting for Momentum...")
        else:
            elapsed = int(time.time() - entry_time)
            gross_unrealized = pos_qty * (bid - entry_price)
            net_unrealized = gross_unrealized - (entry_fee + (bid * pos_qty * TAKER_FEE))
            
            print(f"[{tick:04d}] {now_str} | IN_POSITION | Current Bid: {bid:,.0f} | Net PnL: {net_unrealized:+,.1f} TMN | Hold: {elapsed}s")

            exit_reason = None
            if bid >= target_price:
                exit_reason = "TAKE_PROFIT"
            elif bid <= stop_price:
                exit_reason = "STOP_LOSS"
            elif elapsed >= 600:  # 10 minutes timeout
                exit_reason = "TIME_EXPIRY"

            if exit_reason:
                exit_price = bid
                exit_volume = exit_price * pos_qty
                exit_fee = exit_volume * TAKER_FEE
                net_pnl = (exit_volume - (entry_price * pos_qty)) - (entry_fee + exit_fee)
                capital += exit_volume - exit_fee
                
                trade_history.append({'pnl': net_pnl, 'reason': exit_reason})
                in_pos = False
                prefix = "+" if net_pnl > 0 else ""
                print(f"\n--> [{exit_reason}] Exited @ {exit_price:,.0f} | Net PnL: {prefix}{net_pnl:,.1f} TMN | Balance: {capital:,.0f} TMN\n")

        prev_bid = bid
        time.sleep(1)

except KeyboardInterrupt:
    print("\n" + "=" * 50)
    print(f"Final Balance: {capital:,.0f} TMN")
    print(f"Total Trades: {len(trade_history)}")
    print("=" * 50)
