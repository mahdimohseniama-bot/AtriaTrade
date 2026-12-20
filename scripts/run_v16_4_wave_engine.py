import requests
import time
import sys
import os
import signal
from datetime import datetime

SYMBOL = "BTCTMN"
INITIAL_CAPITAL = 30_000_000.0
ALLOCATION_PCT = 0.50          # 15 Million TMN per trade
MAKER_FEE = 0.0020             # 0.20% Maker Entry
MAKER_EXIT_FEE = 0.0020        # 0.20% Maker Exit
ROUNDTRIP_FEE_BPS = 40.0       # 0.40% Total Roundtrip Fee

# Targets (in bps)
NET_PROFIT_TARGET_BPS = 25.0   # Net Profit wanted: +0.25% (+37,500 TMN)
GROSS_TARGET_BPS = ROUNDTRIP_FEE_BPS + NET_PROFIT_TARGET_BPS  # +65 bps gross
STOP_LOSS_BPS = -30.0          # -0.30% Max Safety SL
MAX_HOLD_SECONDS = 90          # Reduced to 90s to eliminate dead-time

capital = INITIAL_CAPITAL
trades_history = []
active_position = None
price_history = []

def fetch_order_book():
    try:
        url = f"https://api.wallex.ir/v1/depth?symbol={SYMBOL}"
        res = requests.get(url, timeout=4).json()
        result = res.get("result", {})
        bids = result.get("bid", [])
        asks = result.get("ask", [])
        if not bids or not asks:
            return None, None, 0, 0
        best_bid = float(bids[0]["price"] if isinstance(bids[0], dict) else bids[0][0])
        best_ask = float(asks[0]["price"] if isinstance(asks[0], dict) else asks[0][0])
        bid_vol = sum(float(b["quantity"] if isinstance(b, dict) else b[1]) for b in bids[:3])
        ask_vol = sum(float(a["quantity"] if isinstance(a, dict) else a[1]) for a in asks[:3])
        return best_bid, best_ask, bid_vol, ask_vol
    except Exception:
        return None, None, 0, 0

def print_summary():
    print("\n================================================================================")
    print("                      ATRIATRADE V16.4 PERFORMANCE AUDIT REPORT                 ")
    print("================================================================================")
    total_trades = len(trades_history)
    wins = [t for t in trades_history if t['net_pnl'] > 0]
    losses = [t for t in trades_history if t['net_pnl'] <= 0]
    win_rate = (len(wins) / total_trades * 100) if total_trades > 0 else 0.0
    total_net_pnl = sum(t['net_pnl'] for t in trades_history)
    total_fees = sum(t['total_fee'] for t in trades_history)
    
    print(f"Total Completed Trades : {total_trades}")
    print(f"Wins / Losses          : {len(wins)} / {len(losses)}")
    print(f"Win Rate               : {win_rate:.2f}%")
    print(f"Total Fees Paid        : {total_fees:,.2f} TMN")
    print(f"Net Realized PnL       : {total_net_pnl:+,.2f} TMN")
    print(f"Final Balance          : {capital:,.2f} TMN")
    print("--------------------------------------------------------------------------------")
    if trades_history:
        print("LAST 5 TRADES:")
        for t in trades_history[-5:]:
            print(f"[{t['exit_reason']}] In: {t['entry_price']:,.0f} | Out: {t['exit_price']:,.0f} | Net: {t['net_pnl']:+,.0f} TMN ({t['duration']}s)")
    print("================================================================================")

def signal_handler(sig, frame):
    print("\n[!] Ctrl+C detected. Generating audit report...")
    print_summary()
    sys.exit(0)

signal.signal(signal.SIGINT, signal_handler)

def run_engine():
    global capital, active_position
    print("================================================================================")
    print(f"[ATRIA-V16.4] SMART PRO-SCALPER INITIALIZED | SYMBOL: {SYMBOL}")
    print(f"Capital: {capital:,.0f} TMN | Allocation: {capital*ALLOCATION_PCT:,.0f} TMN")
    print(f"Fee Hurdle: {ROUNDTRIP_FEE_BPS} bps | Target Gross: +{GROSS_TARGET_BPS} bps (Net +{NET_PROFIT_TARGET_BPS} bps)")
    print(f"Max Hold Time: {MAX_HOLD_SECONDS}s | Safety SL: {STOP_LOSS_BPS} bps")
    print("================================================================================")
    
    tick = 0
    cooldown = 0
    while True:
        tick += 1
        bid, ask, b_vol, a_vol = fetch_order_book()
        if not bid or not ask:
            time.sleep(3)
            continue
            
        price_history.append(bid)
        if len(price_history) > 30:
            price_history.pop(0)
            
        if active_position is None:
            if cooldown > 0:
                cooldown -= 1
                time.sleep(3)
                continue
                
            # Smart Entry Filter:
            # 1. Price is at or below recent 15-tick average (buying the dip)
            # 2. Buy pressure exists (bid volume > ask volume * 1.1)
            recent_avg = sum(price_history) / len(price_history)
            is_dip = bid <= recent_avg
            has_orderflow_support = b_vol >= (a_vol * 1.05)
            
            if is_dip and has_orderflow_support and len(price_history) >= 10:
                trade_budget = INITIAL_CAPITAL * ALLOCATION_PCT
                pos_qty = trade_budget / bid
                buy_fee = trade_budget * MAKER_FEE
                
                target_p = bid * (1.0 + (GROSS_TARGET_BPS / 10000.0))
                stop_p = bid * (1.0 + (STOP_LOSS_BPS / 10000.0))
                
                active_position = {
                    "entry_price": bid,
                    "qty": pos_qty,
                    "buy_fee": buy_fee,
                    "target_price": target_p,
                    "stop_price": stop_p,
                    "entry_time": time.time()
                }
                print(f"[{tick:04d}] [ENTRY] Bought {pos_qty:.6f} BTC @ {bid:,.0f} | Target: {target_p:,.0f} (+{GROSS_TARGET_BPS} bps)")
            else:
                if tick % 6 == 0:
                    print(f"[{tick:04d}] SCANNING... Bid: {bid:,.0f} | Vol-Imbalance: {b_vol:.2f}/{a_vol:.2f}")
        else:
            elapsed = time.time() - active_position["entry_time"]
            ep = active_position["entry_price"]
            qty = active_position["qty"]
            
            exit_reason = None
            exit_price = 0.0
            
            if ask >= active_position["target_price"]:
                exit_reason = "TARGET_HIT"
                exit_price = active_position["target_price"]
            elif bid <= active_position["stop_price"]:
                exit_reason = "STOP_LOSS"
                exit_price = active_position["stop_price"]
            elif elapsed >= MAX_HOLD_SECONDS:
                exit_reason = "TIMEOUT_EXIT"
                exit_price = bid
                
            if exit_reason:
                gross_rev = exit_price * qty
                sell_fee = gross_rev * MAKER_EXIT_FEE
                total_fee = active_position["buy_fee"] + sell_fee
                net_pnl = (gross_rev - (ep * qty)) - total_fee
                
                capital += net_pnl
                trades_history.append({
                    "entry_price": ep,
                    "exit_price": exit_price,
                    "net_pnl": net_pnl,
                    "total_fee": total_fee,
                    "duration": int(elapsed),
                    "exit_reason": exit_reason
                })
                
                status_color = "WIN" if net_pnl > 0 else "LOSS"
                print(f"[{tick:04d}] [{exit_reason} - {status_color}] Sold @ {exit_price:,.0f} | Hold: {int(elapsed)}s | Net PnL: {net_pnl:+,.0f} TMN | Bal: {capital:,.0f}")
                active_position = None
                cooldown = 4  # Wait 12-15 seconds before next trade to avoid churn
            else:
                print(f"[{tick:04d}] IN TRADE | Cur: {bid:,.0f} | Target: {active_position['target_price']:,.0f} | Time: {int(elapsed)}s/{MAX_HOLD_SECONDS}s")
                
        time.sleep(3)

if __name__ == "__main__":
    run_engine()
