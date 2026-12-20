import requests
import time
import sys
import os
import signal
from datetime import datetime

SYMBOL = "BTCTMN"
INITIAL_CAPITAL = 30_000_000.0  # 30 Million TMN
ALLOCATION_PCT = 0.50          # 50% = 15 Million TMN per trade
MAKER_FEE = 0.0020             # 0.20%
TAKER_FEE = 0.0035             # 0.35%
TARGET_PROFIT_BPS = 12.0       # +0.12% Net Target
STOP_LOSS_BPS = -15.0          # -0.15% Stop Loss
TIMEOUT_SECONDS = 300          # 5 Minutes Max Hold

capital = INITIAL_CAPITAL
trades_history = []
active_position = None

def fetch_order_book():
    try:
        url = f"https://api.wallex.ir/v1/depth?symbol={SYMBOL}"
        res = requests.get(url, timeout=5).json()
        result = res.get("result", {})
        bids = result.get("bid", [])
        asks = result.get("ask", [])
        if not bids or not asks:
            return None, None
        best_bid = float(bids[0]["price"] if isinstance(bids[0], dict) else bids[0][0])
        best_ask = float(asks[0]["price"] if isinstance(asks[0], dict) else asks[0][0])
        return best_bid, best_ask
    except Exception as e:
        return None, None

def print_summary():
    print("\n================================================================================")
    print("                      ATRIATRADE V16.3 SESSION AUDIT REPORT                     ")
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
        print("LAST 5 TRADES RECAP:")
        for t in trades_history[-5:]:
            print(f"[{t['exit_reason']}] Entry: {t['entry_price']:,.0f} | Exit: {t['exit_price']:,.0f} | Net: {t['net_pnl']:+,.0f} TMN ({t['duration']}s)")
    print("================================================================================")

def signal_handler(sig, frame):
    print("\n[!] Ctrl+C detected. Generating audit report...")
    print_summary()
    sys.exit(0)

signal.signal(signal.SIGINT, signal_handler)

def run_engine():
    global capital, active_position
    print("================================================================================")
    print(f"[ATRIA-V16.3] FIXED-CAPITAL WAVE SCALPER INITIALIZED | SYMBOL: {SYMBOL}")
    print(f"Capital: {capital:,.0f} TMN | Allocation: {int(ALLOCATION_PCT*100)}% ({capital*ALLOCATION_PCT:,.0f} TMN)")
    print(f"Maker Fee: {MAKER_FEE*100}% | Target Net: +{TARGET_PROFIT_BPS} bps | Stop Loss: {STOP_LOSS_BPS} bps")
    print("Press Ctrl+C at any time to generate the full Trade Audit and Analysis Report.")
    print("================================================================================")
    
    tick_count = 0
    while True:
        tick_count += 1
        bid, ask = fetch_order_book()
        if not bid or not ask:
            time.sleep(3)
            print(f"[{tick_count:04d}] Market data fetch warning, retrying...")
            continue
            
        mid_price = (bid + ask) / 2.0
        
        if active_position is None:
            # Entry Logic: Buy at Best Bid (Maker)
            trade_budget = INITIAL_CAPITAL * ALLOCATION_PCT
            pos_qty = trade_budget / bid
            buy_fee = trade_budget * MAKER_FEE
            
            active_position = {
                "entry_price": bid,
                "qty": pos_qty,
                "buy_fee": buy_fee,
                "target_price": bid * (1.0 + (TARGET_PROFIT_BPS / 10000.0)),
                "stop_price": bid * (1.0 + (STOP_LOSS_BPS / 10000.0)),
                "entry_time": time.time()
            }
            print(f"[{tick_count:04d}] [OPEN_MAKER] Bought {pos_qty:.6f} BTC @ {bid:,.0f} TMN | Target: {active_position['target_price']:,.0f}")
        else:
            # Management & Exit Logic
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
            elif elapsed >= TIMEOUT_SECONDS:
                exit_reason = "EXIT_TIMEOUT"
                exit_price = bid  # Exit at current bid (Maker/Soft exit)
                
            if exit_reason:
                gross_revenue = exit_price * qty
                sell_fee = gross_revenue * MAKER_FEE # Optimized maker exit on timeout/target
                total_fee = active_position["buy_fee"] + sell_fee
                net_pnl = (gross_revenue - (ep * qty)) - total_fee
                
                capital += net_pnl
                
                trade_record = {
                    "entry_price": ep,
                    "exit_price": exit_price,
                    "net_pnl": net_pnl,
                    "total_fee": total_fee,
                    "duration": int(elapsed),
                    "exit_reason": exit_reason
                }
                trades_history.append(trade_record)
                print(f"[{tick_count:04d}] [{exit_reason}] Sold @ {exit_price:,.0f} | Hold: {int(elapsed)}s | Net PnL: {net_pnl:+,.0f} TMN | Balance: {capital:,.0f} TMN")
                active_position = None
            else:
                print(f"[{tick_count:04d}] HOLDING | Bid: {bid:,.0f} | Elapsed: {int(elapsed)}s / {TIMEOUT_SECONDS}s")
                
        time.sleep(5)

if __name__ == "__main__":
    run_engine()
