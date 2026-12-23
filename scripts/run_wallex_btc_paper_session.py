#!/usr/bin/env python3
"""
AtriaTrade - Wallex BTC Paper Trading Session V19 Pro
Engineered for Wallex Real Spreads & Real Orderbook Liquidity
"""

import sys
import os
import time
import signal
import requests
from datetime import datetime

SYMBOL = "BTCTMN"
API_URL = "https://api.wallex.ir/v1/depth?symbol=BTCTMN"
CSV_FILE = "logs/paper_trades_v17_btc.csv"

FEE_RATE = 0.0010           # 0.1% per leg (0.2% round-trip)
ALLOCATION_PCT = 0.25       # 25% allocation
FAST_WINDOW = 5
SLOW_WINDOW = 14
MAX_SPREAD_RATIO = 0.0028   # Adjusted for Wallex realistic spread (0.28%)
TP_PCT = 0.0085             # +0.85% Gross TP
SL_PCT = 0.0040             # -0.40% Hard Stop
TRAIL_TRIGGER_PCT = 0.0042  # +0.42% Gross trigger to lock BE+Profit
TRAIL_LOCK_NET_PCT = 0.0012 # Lock +0.12% Net profit
STAGNATION_SECONDS = 300    # 5 mins momentum stagnation exit
MAX_HOLD_SECONDS = 600      # 10 mins hard limit

def get_persisted_capital(default_cap=11958163.32):
    if not os.path.exists(CSV_FILE):
        return default_cap
    try:
        with open(CSV_FILE, "r") as f:
            lines = [l.strip() for l in f.readlines() if l.strip()]
            if len(lines) > 1:
                last_line = lines[-1].split(",")
                return float(last_line[-1])
    except Exception:
        pass
    return default_cap

CURRENT_CAPITAL = get_persisted_capital()

os.makedirs("logs", exist_ok=True)
if not os.path.exists(CSV_FILE):
    with open(CSV_FILE, "w") as f:
        f.write("timestamp,symbol,type,entry,exit,qty,gross_pnl,fees,net_pnl,duration,capital\n")

running = True
position = None
mid_prices = []

def record_trade(trade_type, entry, exit_p, qty, gross, fees, net, dur):
    global CURRENT_CAPITAL
    now = datetime.now().isoformat()
    with open(CSV_FILE, "a") as f:
        f.write(f"{now},{SYMBOL},{trade_type},{entry:.1f},{exit_p:.1f},{qty:.6f},{gross:.2f},{fees:.2f},{net:.2f},{dur},{CURRENT_CAPITAL:.2f}\n")

def handle_sigint(sig, frame):
    global running, position, CURRENT_CAPITAL
    print("\n[SIGINT] Terminating session safely...")
    running = False
    if position:
        try:
            r = requests.get(API_URL, timeout=4).json()
            exit_price = float(r['result']['bid'][0]['price'])
        except Exception:
            exit_price = position['entry']
        duration = int(time.time() - position['entry_time'])
        gross_pnl = (exit_price - position['entry']) * position['qty']
        fees = (position['entry'] + exit_price) * position['qty'] * FEE_RATE
        net_pnl = gross_pnl - fees
        CURRENT_CAPITAL += net_pnl
        record_trade("FORCE_EXIT_SIGINT", position['entry'], exit_price, position['qty'], gross_pnl, fees, net_pnl, duration)
        print(f"[EXIT] Forced closed: {exit_price:,.0f} | Net: {net_pnl:+.2f} TMN | Balance: {CURRENT_CAPITAL:,.2f} TMN")
    sys.exit(0)

signal.signal(signal.SIGINT, handle_sigint)

print("=" * 65)
print(f"[*] ATRIA V19 ACTIVE | Capital: {CURRENT_CAPITAL:,.2f} TMN")
print(f"[*] Dynamic Spread Limit: {MAX_SPREAD_RATIO*100:.2f}% | TP: +{TP_PCT*100:.2f}% | SL: -{SL_PCT*100:.2f}%")
print("=" * 65)

confirmation_count = 0

while running:
    try:
        res = requests.get(API_URL, timeout=4).json()
        if not res.get("success", False):
            time.sleep(1)
            continue
        
        bid = float(res['result']['bid'][0]['price'])
        ask = float(res['result']['ask'][0]['price'])
        mid = (bid + ask) / 2.0
        spread_ratio = (ask - bid) / mid

        mid_prices.append(mid)
        if len(mid_prices) > SLOW_WINDOW + 5:
            mid_prices.pop(0)

        # 1. Monitoring In-Trade
        if position:
            entry_p = position['entry']
            qty = position['qty']
            hold_sec = int(time.time() - position['entry_time'])
            gross_pnl = (bid - entry_p) * qty
            total_fees = (entry_p + bid) * qty * FEE_RATE
            net_pnl = gross_pnl - total_fees
            gross_pct = (bid - entry_p) / entry_p

            # Trailing Profit Activation
            if gross_pct >= TRAIL_TRIGGER_PCT and not position.get('trailing_active', False):
                position['trailing_active'] = True
                position['hard_sl_price'] = entry_p * (1.0 + (FEE_RATE * 2.0) + TRAIL_LOCK_NET_PCT)

            exit_reason = None
            if bid >= position['tp_price']:
                exit_reason = "TAKE_PROFIT"
            elif bid <= position['hard_sl_price']:
                exit_reason = "STOP_LOSS_TRAIL" if position.get('trailing_active', False) else "STOP_LOSS"
            elif hold_sec >= STAGNATION_SECONDS and gross_pct < (FEE_RATE * 2.0):
                exit_reason = "TIME_STAGNATION"
            elif hold_sec >= MAX_HOLD_SECONDS:
                exit_reason = "MAX_HOLD_EXPIRED"

            if exit_reason:
                CURRENT_CAPITAL += net_pnl
                record_trade(exit_reason, entry_p, bid, qty, gross_pnl, total_fees, net_pnl, hold_sec)
                print(f"\n[{exit_reason}] Exit:{bid:,.0f} | Net:{net_pnl:+,.1f} TMN | Cap:{CURRENT_CAPITAL:,.2f} TMN")
                position = None
                confirmation_count = 0
                time.sleep(2)
                continue

            mode = "TRAIL" if position.get('trailing_active', False) else "SL"
            sys.stdout.write(f"\r\033[K[IN_TRADE] Bid:{bid:,.0f} | Net:{net_pnl:+,.1f} TMN ({gross_pct*100:+.2f}%) | {mode} | T:{hold_sec}s")
            sys.stdout.flush()
            time.sleep(1)
            continue

        # 2. Scanning Mode
        if len(mid_prices) >= SLOW_WINDOW:
            fast_ma = sum(mid_prices[-FAST_WINDOW:]) / FAST_WINDOW
            slow_ma = sum(mid_prices[-SLOW_WINDOW:]) / SLOW_WINDOW
            
            cond_bull = fast_ma > slow_ma
            cond_spread = spread_ratio <= MAX_SPREAD_RATIO
            cond_momentum = mid >= fast_ma

            if cond_bull and cond_spread and cond_momentum:
                confirmation_count += 1
            else:
                confirmation_count = 0

            status_txt = f"[SCAN] Mid:{mid:,.0f} | Spd:{spread_ratio*100:.2f}% | Conf:{confirmation_count}/2"
            sys.stdout.write(f"\r\033[K{status_txt}")
            sys.stdout.flush()

            if confirmation_count >= 2:
                trade_capital = CURRENT_CAPITAL * ALLOCATION_PCT
                qty = trade_capital / ask
                position = {
                    'entry': ask,
                    'qty': qty,
                    'entry_time': time.time(),
                    'tp_price': ask * (1.0 + TP_PCT),
                    'hard_sl_price': ask * (1.0 - SL_PCT),
                    'trailing_active': False
                }
                print(f"\n[BUY_ENTER] Qty:{qty:.6f} BTC @ {ask:,.0f} | TP:{position['tp_price']:,.0f} | SL:{position['hard_sl_price']:,.0f}")
                confirmation_count = 0

        time.sleep(1)

    except Exception as e:
        sys.stdout.write(f"\r\033[K[WARN] Tick Err: {e}")
        sys.stdout.flush()
        time.sleep(2)
