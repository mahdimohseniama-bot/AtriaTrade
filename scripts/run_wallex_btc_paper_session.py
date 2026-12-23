import time
import requests
import sys
import os
from datetime import datetime

SYMBOL = "BTCTMN"
CAPITAL_INITIAL = 12000000.0
TRADE_ALLOCATION_PCT = 0.25
FEE_RATE = 0.001  # 0.1% per leg (0.2% roundtrip)
BUFFER_SIZE = 5

# Scalping Parameters optimized for BTC/TMN
TP_PCT = 0.0035           # +0.35% Take Profit (~ +0.15% Net profit)
SL_PCT = 0.0025           # -0.25% Stop Loss
BE_TRIGGER_PCT = 0.0018   # At +0.18%, move stop to breakeven
MAX_HOLD_SECONDS = 900    # 15 minutes max hold time
MAX_SPREAD_RATIO = 0.0015 # 0.15% max spread threshold

LOG_DIR = "logs"
CSV_PATH = os.path.join(LOG_DIR, "paper_trades_v13_btc.csv")

os.makedirs(LOG_DIR, exist_ok=True)
if not os.path.exists(CSV_PATH):
    with open(CSV_PATH, "w") as f:
        f.write("timestamp,symbol,type,entry,exit,qty,gross_pnl,fees,net_pnl,duration,capital\n")

session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 (Linux; Android 10; Termux) AppleWebKit/537.36",
    "Cache-Control": "no-cache"
})

def fetch_live_orderbook():
    url = f"https://api.wallex.ir/v1/depth?symbol={SYMBOL}"
    try:
        res = session.get(url, timeout=3.5)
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

    print("\n" + "=" * 78, flush=True)
    print("                 BTC/TMN SESSION PERFORMANCE SUMMARY                      ", flush=True)
    print("=" * 78, flush=True)
    print(f"Instrument             : {SYMBOL}", flush=True)
    print(f"Completed Trades       : {total} (Wins: {len(wins)} | Losses: {len(losses)} | BE: {len(breakeven)})", flush=True)
    print(f"Win Rate               : {win_rate:.2f}%", flush=True)
    print(f"Gross Realized PnL     : {gross_pnl:+,.1f} TMN", flush=True)
    print(f"Total Fees Paid        : {total_fees:,.1f} TMN", flush=True)
    print(f"Net Realized PnL       : {net_pnl:+,.1f} TMN", flush=True)
    print(f"Final Total Equity     : {current_capital:,.1f} TMN", flush=True)
    print("=" * 78, flush=True)

def main():
    print("===========================================================================", flush=True)
    print("          ATRIA-TRADE ENGINE V14: FAST-SCALP BTC/TMN AUTO-TRAIL            ", flush=True)
    print(f" Target Gross : +{TP_PCT*100:.2f}% | Stop Loss : -{SL_PCT*100:.2f}% | BE Lock : +{BE_TRIGGER_PCT*100:.2f}%", flush=True)
    print(f" Initial NAV  : {CAPITAL_INITIAL:,.0f} TMN | Allocation : {TRADE_ALLOCATION_PCT*100:.0f}%", flush=True)
    print("===========================================================================", flush=True)

    capital = CAPITAL_INITIAL
    in_position = False
    entry_price = 0.0
    qty = 0.0
    entry_time = None
    target_price = 0.0
    stop_price = 0.0
    be_active = False
    price_buffer = []
    trade_history = []
    current_bid = 0.0

    try:
        while True:
            t0 = time.time()
            bid, ask = fetch_live_orderbook()
            now_str = datetime.now().strftime("%H:%M:%S")

            if bid is None or ask is None:
                print(f"[{now_str}] [WARN] Fetching orderbook snapshot...", flush=True)
                time.sleep(1.0)
                continue

            current_bid = bid
            spread = ask - bid
            mid = (ask + bid) / 2.0
            spread_ratio = spread / mid

            price_buffer.append(mid)
            if len(price_buffer) > BUFFER_SIZE:
                price_buffer.pop(0)

            ma = sum(price_buffer) / len(price_buffer)

            if not in_position:
                spread_ok = spread_ratio <= MAX_SPREAD_RATIO
                breakout_threshold = ma * 0.00015
                breakout_signal = (len(price_buffer) >= BUFFER_SIZE) and (mid >= ma + breakout_threshold)

                state_desc = "WAIT"
                if not spread_ok:
                    state_desc = "WIDE_SPRD"
                elif breakout_signal:
                    state_desc = "BREAKOUT"

                print(f"[{now_str}] [{state_desc}] Bid:{bid:,.0f} | Ask:{ask:,.0f} | Sprd:{spread:,.0f} ({spread_ratio*100:.3f}%) | MA:{ma:,.0f}", flush=True)

                if spread_ok and breakout_signal:
                    in_position = True
                    entry_price = ask
                    trade_val = capital * TRADE_ALLOCATION_PCT
                    qty = trade_val / entry_price
                    entry_time = time.time()
                    target_price = entry_price * (1.0 + TP_PCT)
                    stop_price = entry_price * (1.0 - SL_PCT)
                    be_active = False

                    print(f"[{now_str}] >>> [ENTRY BUY BTC] Price:{entry_price:,.0f} | Qty:{qty:.6f} BTC | Tgt:{target_price:,.0f} | Stp:{stop_price:,.0f}", flush=True)

            else:
                elapsed = int(time.time() - entry_time)
                gross_pnl = (bid - entry_price) * qty
                fees = (entry_price * qty * FEE_RATE) + (bid * qty * FEE_RATE)
                net_pnl = gross_pnl - fees
                pnl_pct = ((bid - entry_price) / entry_price) * 100.0

                # Breakeven Protection Activation
                if not be_active and (bid >= entry_price * (1.0 + BE_TRIGGER_PCT)):
                    be_active = True
                    stop_price = entry_price * 1.0005 # Lock small positive to cover fee partially
                    print(f"[{now_str}] [TRAIL ACTIVATED] Stop moved to Breakeven+ : {stop_price:,.0f}", flush=True)

                trail_tag = "BE_LOCK" if be_active else "NORMAL"
                print(f"[{now_str}] [POS BTC|{trail_tag}] PnL:{net_pnl:+,.0f} TMN ({pnl_pct:+.2f}%) | Bid:{bid:,.0f} | Stp:{stop_price:,.0f} | Hold:{elapsed}s", flush=True)

                exit_type = None
                if bid >= target_price:
                    exit_type = "TAKE_PROFIT"
                elif bid <= stop_price:
                    exit_type = "TRAILING_STOP" if be_active else "STOP_LOSS"
                elif elapsed >= MAX_HOLD_SECONDS:
                    exit_type = "TIMEOUT"

                if exit_type:
                    capital += net_pnl
                    exit_price = bid
                    print(f"[{now_str}] <<< [EXIT {exit_type}] ExitPrice:{exit_price:,.0f} | NetPnL:{net_pnl:+,.1f} TMN | Capital:{capital:,.1f}", flush=True)

                    record = {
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
                    trade_history.append(record)

                    with open(CSV_PATH, "a") as f:
                        f.write(f"{datetime.now().isoformat()},{SYMBOL},{exit_type},{entry_price:.1f},{exit_price:.1f},{qty:.6f},{gross_pnl:.2f},{fees:.2f},{net_pnl:.2f},{elapsed},{capital:.2f}\n")

                    in_position = False
                    entry_time = None
                    price_buffer.clear()

            sleep_left = max(0.0, 1.0 - (time.time() - t0))
            time.sleep(sleep_left)

    except KeyboardInterrupt:
        print("\n[INFO] User interrupted process (SIGINT).", flush=True)
        if in_position and current_bid > 0:
            print("[INFO] Closing open position at current market Bid...", flush=True)
            elapsed = int(time.time() - entry_time)
            gross_pnl = (current_bid - entry_price) * qty
            fees = (entry_price * qty * FEE_RATE) + (current_bid * qty * FEE_RATE)
            net_pnl = gross_pnl - fees
            capital += net_pnl
            record = {
                "type": "FORCE_EXIT_SIGINT",
                "entry": entry_price,
                "exit": current_bid,
                "qty": qty,
                "gross_pnl": gross_pnl,
                "fees": fees,
                "net_pnl": net_pnl,
                "duration": elapsed,
                "capital": capital
            }
            trade_history.append(record)
            with open(CSV_PATH, "a") as f:
                f.write(f"{datetime.now().isoformat()},{SYMBOL},FORCE_EXIT_SIGINT,{entry_price:.1f},{current_bid:.1f},{qty:.6f},{gross_pnl:.2f},{fees:.2f},{net_pnl:.2f},{elapsed},{capital:.2f}\n")
            print(f"[INFO] Position closed at {current_bid:,.0f}. Net PnL: {net_pnl:+,.1f} TMN", flush=True)
            
        print_summary(trade_history, capital)
        sys.exit(0)

if __name__ == "__main__":
    main()
