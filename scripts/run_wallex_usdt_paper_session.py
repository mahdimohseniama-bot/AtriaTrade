import time
import requests
import sys
import os
from datetime import datetime

SYMBOL = "USDTTMN"
CAPITAL_INITIAL = 12000000.0
TRADE_ALLOCATION_PCT = 0.25
MAX_SPREAD_THRESHOLD = 45.0
FEE_RATE = 0.001
TAKE_PROFIT_DELTA = 1850.0
STOP_LOSS_DELTA = 650.0
MAX_HOLD_SECONDS = 900
BUFFER_SIZE = 5

LOG_DIR = "logs"
CSV_PATH = os.path.join(LOG_DIR, "paper_trades_v12_trend.csv")

os.makedirs(LOG_DIR, exist_ok=True)
if not os.path.exists(CSV_PATH):
    with open(CSV_PATH, "w") as f:
        f.write("timestamp,type,entry,exit,qty,gross_pnl,fees,net_pnl,duration,capital\n")

session = requests.Session()

def fetch_live_orderbook():
    url = f"https://api.wallex.ir/v1/depth?symbol={SYMBOL}"
    try:
        res = session.get(url, timeout=3.0)
        if res.status_code == 200:
            data = res.json()
            if data.get("success") and "result" in data:
                bids = data["result"]["bid"]
                asks = data["result"]["ask"]
                if bids and asks:
                    b0 = bids[0]
                    a0 = asks[0]
                    best_bid = float(b0["price"] if isinstance(b0, dict) else b0[0])
                    best_ask = float(a0["price"] if isinstance(a0, dict) else a0[0])
                    if best_bid > 0 and best_ask > 0:
                        return best_bid, best_ask
    except Exception:
        pass
    return None, None

def print_summary(trades, current_capital):
    total = len(trades)
    wins = [t for t in trades if t['net_pnl'] > 0]
    losses = [t for t in trades if t['net_pnl'] < 0]
    breakeven = [t for t in trades if t['net_pnl'] == 0]
    
    win_rate = (len(wins) / total * 100.0) if total > 0 else 0.0
    gross_pnl = sum(t['gross_pnl'] for t in trades)
    total_fees = sum(t['fees'] for t in trades)
    net_pnl = sum(t['net_pnl'] for t in trades)

    print("\n" + "=" * 75, flush=True)
    print("                      SESSION PERFORMANCE SUMMARY                          ", flush=True)
    print("=" * 75, flush=True)
    print(f"Completed Trades       : {total} ({len(wins)} W / {len(losses)} L / {len(breakeven)} BE)", flush=True)
    print(f"Net Win Rate           : {win_rate:.2f}%", flush=True)
    print(f"Gross Realized PnL     : {gross_pnl:+,.1f} TMN", flush=True)
    print(f"Total Paid Fees        : {total_fees:,.1f} TMN", flush=True)
    print(f"Net Realized PnL       : {net_pnl:+,.1f} TMN", flush=True)
    print(f"Total Equity (NAV)     : {current_capital:,.1f} TMN", flush=True)
    print("=" * 75, flush=True)

def main():
    print("===========================================================================", flush=True)
    print("             ATRIA-TRADE ENGINE V12: LIVE STREAMING MONITOR                ", flush=True)
    print(f" Target Gross : +{TAKE_PROFIT_DELTA:,.1f} TMN | Stop Loss : -{STOP_LOSS_DELTA:,.1f} TMN", flush=True)
    print(f" Max Spread   : {MAX_SPREAD_THRESHOLD:,.1f} TMN   | Max Hold  : {MAX_HOLD_SECONDS}s", flush=True)
    print("===========================================================================", flush=True)
    print("[INFO] Starting real-time feed...", flush=True)

    capital = CAPITAL_INITIAL
    in_position = False
    entry_price = 0.0
    qty = 0.0
    entry_time = None
    recent_prices = []
    trade_history = []

    try:
        while True:
            t0 = time.time()
            bid, ask = fetch_live_orderbook()
            now_str = datetime.now().strftime("%H:%M:%S")

            if bid is None or ask is None:
                print(f"[{now_str}] [WARN] Waiting for valid depth snapshot...", flush=True)
                time.sleep(1.0)
                continue

            spread = ask - bid
            mid = (ask + bid) / 2.0
            recent_prices.append(mid)
            if len(recent_prices) > BUFFER_SIZE:
                recent_prices.pop(0)

            ma = sum(recent_prices) / len(recent_prices)

            if not in_position:
                spread_ok = spread <= MAX_SPREAD_THRESHOLD
                # Trigger on slight upward tick above moving average after buffer fill
                breakout_signal = (len(recent_prices) >= BUFFER_SIZE) and (mid >= ma + 8.0)

                state_desc = "WAIT"
                if spread > MAX_SPREAD_THRESHOLD:
                    state_desc = "WIDE_SPREAD"
                elif breakout_signal:
                    state_desc = "BREAKOUT"

                print(f"[{now_str}] [{state_desc}] Bid:{bid:,.0f} | Ask:{ask:,.0f} | Sprd:{spread:.1f} | MA:{ma:,.0f} | Buf:{len(recent_prices)}/{BUFFER_SIZE}", flush=True)

                if spread_ok and breakout_signal:
                    in_position = True
                    entry_price = ask
                    trade_val = capital * TRADE_ALLOCATION_PCT
                    qty = trade_val / entry_price
                    entry_time = time.time()
                    print(f"[{now_str}] >>> [ENTRY BUY] Price: {entry_price:,.1f} | Qty: {qty:.4f} USDT | Spread: {spread:.1f}", flush=True)

            else:
                elapsed = int(time.time() - entry_time)
                gross_pnl = (bid - entry_price) * qty
                fees = (entry_price * qty * FEE_RATE) + (bid * qty * FEE_RATE)
                net_pnl = gross_pnl - fees

                target = entry_price + TAKE_PROFIT_DELTA
                stop = entry_price - STOP_LOSS_DELTA

                print(f"[{now_str}] [POS] NetPnL:{net_pnl:+,.0f} | Bid:{bid:,.0f} | Tgt:{target:,.0f} | Stp:{stop:,.0f} | Hold:{elapsed}s", flush=True)

                exit_type = None
                if bid >= target:
                    exit_type = "TAKE_PROFIT"
                elif bid <= stop:
                    exit_type = "STOP_LOSS"
                elif elapsed >= MAX_HOLD_SECONDS:
                    exit_type = "TIMEOUT"

                if exit_type:
                    capital += net_pnl
                    exit_price = bid
                    print(f"[{now_str}] <<< [EXIT {exit_type}] ExitPrice: {exit_price:,.1f} | NetPnL: {net_pnl:+,.1f} TMN | Capital: {capital:,.1f}", flush=True)

                    trade_record = {
                        "type": exit_type,
                        "entry": entry_price,
                        "exit": exit_price,
                        "qty": qty,
                        "gross_pnl": gross_pnl,
                        "fees": fees,
                        "net_pnl": net_pnl,
                        "duration": elapsed,
                        "capital": capital
                    }
                    trade_history.append(trade_record)

                    with open(CSV_PATH, "a") as f:
                        f.write(f"{datetime.now().isoformat()},{exit_type},{entry_price:.1f},{exit_price:.1f},{qty:.4f},{gross_pnl:.2f},{fees:.2f},{net_pnl:.2f},{elapsed},{capital:.2f}\n")

                    in_position = False
                    entry_time = None
                    recent_prices.clear()

            sleep_left = max(0.0, 1.0 - (time.time() - t0))
            time.sleep(sleep_left)

    except KeyboardInterrupt:
        print("\n[INFO] Session terminated by user (SIGINT received).", flush=True)
        print_summary(trade_history, capital)
        sys.exit(0)

if __name__ == "__main__":
    main()
