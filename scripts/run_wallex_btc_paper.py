#!/usr/bin/env python3
"""
[ATRIA-ENGINE-V11.0] WALLEX BITCOIN (BTCTMN) MOMENTUM HARVESTER
Designed for Active Volatility and High Natural Price Swings
"""

import os
import sys
import time
import requests
from datetime import datetime

SYMBOL = "BTCTMN"
INITIAL_CAPITAL = 30_000_000.0   # 30M TMN Simulated Capital
ALLOCATION_PCT = 0.50            # 50% per trade (15M TMN)
PROFIT_TARGET_PCT = 0.004        # +0.40% Price Move Target
STOP_LOSS_PCT = 0.002            # -0.20% Strict Structural Stop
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
        r = session.get(url, timeout=3.0)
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

print("=" * 80)
print(f"[ATRIA-ENGINE-V11.0] WALLEX {SYMBOL} MOMENTUM TESTER")
print(f"Simulated Capital: {INITIAL_CAPITAL:,.0f} TMN | Allocation: {ALLOCATION_PCT*100:.0f}%")
print(f"Target: +{PROFIT_TARGET_PCT*100:.2f}% | Stop Loss: -{STOP_LOSS_PCT*100:.2f}%")
print("=" * 80)

try:
    while True:
        tick += 1
        bid, b_qty, ask, a_qty = fetch_orderbook()
        now_str = datetime.now().strftime('%H:%M:%S')

        if not bid or not ask:
            time.sleep(1)
            continue

        if not in_pos:
            spread = ask - bid
            spread_pct = (spread / ask) * 100
            
            # Entry on upward tick momentum with book volume confirmation
            if prev_bid > 0 and bid > prev_bid and b_qty >= (a_qty * 0.8):
                entry_price = ask
                target_price = entry_price * (1 + PROFIT_TARGET_PCT)
                stop_price = entry_price * (1 - STOP_LOSS_PCT)
                
                trade_volume_tmn = capital * ALLOCATION_PCT
                pos_qty = trade_volume_tmn / entry_price
                entry_fee = trade_volume_tmn * TAKER_FEE
                capital -= (trade_volume_tmn + entry_fee)
                
                entry_time = time.time()
                in_pos = True
                print(f"\n--> [BUY ORDER FILLED] Pair: {SYMBOL} | Entry: {entry_price:,.0f} TMN")
                print(f"    Qty: {pos_qty:.6f} BTC | Vol: {trade_volume_tmn:,.0f} TMN")
                print(f"    Target: {target_price:,.0f} TMN (+{PROFIT_TARGET_PCT*100:.2f}%) | Stop: {stop_price:,.0f} TMN (-{STOP_LOSS_PCT*100:.2f}%)")
            else:
                if tick % 4 == 0:
                    imbalance = (b_qty / a_qty) if a_qty > 0 else 1.0
                    print(f"[{tick:04d}] {now_str} | Bid: {bid:,.0f} | Ask: {ask:,.0f} | Spread: {spread_pct:.2f}% | Imbalance: {imbalance:.2f}x")
        else:
            elapsed = int(time.time() - entry_time)
            gross_unrealized = pos_qty * (bid - entry_price)
            exit_fee_sim = bid * pos_qty * TAKER_FEE
            net_unrealized = gross_unrealized - (entry_fee + exit_fee_sim)
            
            print(f"[{tick:04d}] {now_str} | IN_POSITION | Current Bid: {bid:,.0f} | Net PnL: {net_unrealized:+,.1f} TMN | Hold: {elapsed}s")

            exit_reason = None
            if bid >= target_price:
                exit_reason = "TAKE_PROFIT"
            elif bid <= stop_price:
                exit_reason = "STOP_LOSS"
            elif elapsed >= 900:  # 15 minutes timeout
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
                print(f"\n--> [{exit_reason}] Exited @ {exit_price:,.0f} TMN | Net PnL: {prefix}{net_pnl:,.1f} TMN | Balance: {capital:,.0f} TMN\n")

        prev_bid = bid
        time.sleep(1)

except KeyboardInterrupt:
    print("\n" + "=" * 50)
    print(f"Final Balance: {capital:,.0f} TMN")
    print(f"Total Trades: {len(trade_history)}")
    print("=" * 50)
