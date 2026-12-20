#!/usr/bin/env python3
"""
[ATRIA-ENGINE-V11.2] HIGH-FREQUENCY BTC SCALPER WITH TRAILING PROFIT LOCK
"""

import os
import sys
import time
import requests
from datetime import datetime

SYMBOL = "BTCTMN"
INITIAL_CAPITAL = 30_000_000.0   # 30M TMN Simulated Capital
ALLOCATION_PCT = 0.50            # 15M TMN per trade
PROFIT_TARGET_PCT = 0.0028       # +0.28% Full TP (~42,000 TMN Net Profit)
MIN_PROFIT_LOCK_PCT = 0.0012     # +0.12% Move triggers Breakeven / Profit-Lock
STOP_LOSS_PCT = 0.0015           # -0.15% Strict Stop Loss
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
trailing_high = 0.0
pos_qty = 0.0
entry_fee = 0.0
entry_time = 0

trade_history = []
tick = 0
prev_bid = 0.0

print("=" * 80)
print(f"[ATRIA-ENGINE-V11.2] HIGH-FREQUENCY BTC SCALPER (PROFIT-LOCK ENABLED)")
print(f"Simulated Capital: {INITIAL_CAPITAL:,.0f} TMN | Allocation: {ALLOCATION_PCT*100:.0f}%")
print(f"Target: +{PROFIT_TARGET_PCT*100:.2f}% | Trail-Lock: +{MIN_PROFIT_LOCK_PCT*100:.2f}% | Stop: -{STOP_LOSS_PCT*100:.2f}%")
print("=" * 80)

def print_summary(current_bid=0.0):
    print("\n" + "=" * 60)
    print("           [ATRIA-ENGINE] SESSION PERFORMANCE REPORT")
    print("=" * 60)
    completed = len(trade_history)
    wins = sum(1 for t in trade_history if t['pnl'] > 0)
    win_rate = (wins / completed * 100) if completed > 0 else 0.0
    realized_pnl = sum(t['pnl'] for t in trade_history)
    
    unrealized_pnl = 0.0
    open_val = 0.0
    if in_pos and current_bid > 0:
        gross_un = pos_qty * (current_bid - entry_price)
        exit_fee_est = current_bid * pos_qty * TAKER_FEE
        unrealized_pnl = gross_un - (entry_fee + exit_fee_est)
        open_val = pos_qty * current_bid - exit_fee_est

    total_equity = capital + open_val
    delta_equity = total_equity - INITIAL_CAPITAL

    print(f" Total Completed Trades : {completed}")
    print(f" Win Rate               : {win_rate:.1f}% ({wins} Wins / {completed - wins} Losses)")
    print(f" Realized Net PnL       : {realized_pnl:+,.1f} TMN")
    if in_pos:
        print(f" Open Position          : ACTIVE ({pos_qty:.6f} BTC @ {entry_price:,.0f})")
        print(f" Unrealized Net PnL     : {unrealized_pnl:+,.1f} TMN")
    else:
        print(f" Open Position          : NONE (Flat)")
    print(f" Cash Balance           : {capital:,.0f} TMN")
    print(f" Total Net Equity (NAV) : {total_equity:,.0f} TMN ({delta_equity:+,.1f} TMN)")
    print("=" * 60)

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
            
            # Smart Momentum Entry: Bid ticking up and buy wall supporting
            if prev_bid > 0 and bid > prev_bid and b_qty >= (a_qty * 0.7):
                entry_price = ask
                target_price = entry_price * (1 + PROFIT_TARGET_PCT)
                stop_price = entry_price * (1 - STOP_LOSS_PCT)
                trailing_high = entry_price
                
                trade_volume_tmn = capital * ALLOCATION_PCT
                pos_qty = trade_volume_tmn / entry_price
                entry_fee = trade_volume_tmn * TAKER_FEE
                capital -= (trade_volume_tmn + entry_fee)
                
                entry_time = time.time()
                in_pos = True
                print(f"\n--> [BUY ORDER FILLED] Pair: {SYMBOL} | Entry: {entry_price:,.0f} TMN")
                print(f"    Qty: {pos_qty:.6f} BTC | Vol: {trade_volume_tmn:,.0f} TMN")
                print(f"    TP: {target_price:,.0f} (+{PROFIT_TARGET_PCT*100:.2f}%) | SL: {stop_price:,.0f} (-{STOP_LOSS_PCT*100:.2f}%)")
            else:
                if tick % 4 == 0:
                    imbalance = (b_qty / a_qty) if a_qty > 0 else 1.0
                    print(f"[{tick:04d}] {now_str} | Bid: {bid:,.0f} | Ask: {ask:,.0f} | Spread: {spread_pct:.2f}% | Imbalance: {imbalance:.2f}x")
        else:
            elapsed = int(time.time() - entry_time)
            if bid > trailing_high:
                trailing_high = bid
                # If price moved nicely, lock profit (Trailing Stop)
                if trailing_high >= entry_price * (1 + MIN_PROFIT_LOCK_PCT):
                    new_stop = trailing_high * 0.9990  # Trail tightly
                    if new_stop > stop_price:
                        stop_price = new_stop

            gross_unrealized = pos_qty * (bid - entry_price)
            exit_fee_sim = bid * pos_qty * TAKER_FEE
            net_unrealized = gross_unrealized - (entry_fee + exit_fee_sim)
            
            print(f"[{tick:04d}] {now_str} | IN_POSITION | Bid: {bid:,.0f} | Net PnL: {net_unrealized:+,.1f} TMN | Hold: {elapsed}s")

            exit_reason = None
            if bid >= target_price:
                exit_reason = "TAKE_PROFIT"
            elif bid <= stop_price:
                exit_reason = "TRAILING_STOP" if stop_price > entry_price else "STOP_LOSS"
            elif elapsed >= 300 and net_unrealized > 5000:  # Timeout profit harvest
                exit_reason = "PROFIT_HARVEST_TIMEOUT"
            elif elapsed >= 600:
                exit_reason = "MAX_TIME_EXPIRY"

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
    current_bid = bid if 'bid' in locals() and bid else 0.0
    print_summary(current_bid)
