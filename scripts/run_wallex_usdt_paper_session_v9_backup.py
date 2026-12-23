import time
import requests
from datetime import datetime

# ===========================================================================
# [ATRIA-ENGINE-V9.2] HIGH-FREQUENCY MICRO-SCALP TICK RUNNER
# ===========================================================================
SYMBOL = "USDTTMN"
INITIAL_CAPITAL = 12_000_000.0   # 12M TMN
TRADE_PCT = 0.20                 # 20%
MIN_SPREAD_ENTRY = 1.0           # Trigger on micro-spreads (>= 1 TMN)
MAX_HOLD_SECONDS = 35            # Ultra-fast micro-scalp lifecycle
BASE_STOP_LOSS_TMN = 6.0         # Tight micro stop-loss
ESTIMATED_FEE_RATE = 0.001       # 0.1% Wallex base taker/maker reference

session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/122.0",
    "Accept": "application/json",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache"
})

def fetch_live_orderbook():
    ts = int(time.time() * 1000)
    url = f"https://api.wallex.ir/v1/depth?symbol={SYMBOL}&_={ts}"
    try:
        r = session.get(url, timeout=2.0)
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
peak_capital = INITIAL_CAPITAL
max_drawdown_pct = 0.0

in_pos = False
entry_price = 0.0
target_price = 0.0
pos_qty = 0.0
entry_time = None
highest_bid_seen = 0.0
active_stop_price = 0.0

trade_history = []
csv_path = "logs/paper_trades_v9.csv"

print("===========================================================================")
print("[ATRIA-ENGINE-V9.2] REAL-DEPTH HIGH-FREQUENCY MICRO-SCALP ENGINE")
print(f"Capital: {INITIAL_CAPITAL:,.0f} TMN | Size: {TRADE_PCT*100:.0f}% | Fast-Turnover: ON")
print("===========================================================================")

tick = 0
last_bid = 0.0

def print_performance_summary():
    print("\n" + "="*75)
    print("                      SESSION PERFORMANCE SUMMARY")
    print("="*75)
    total_trades = len(trade_history)
    wins = [t for t in trade_history if t['gross_pnl'] > 0]
    losses = [t for t in trade_history if t['gross_pnl'] < 0]
    evens = [t for t in trade_history if t['gross_pnl'] == 0]
    win_rate = (len(wins) / total_trades * 100.0) if total_trades > 0 else 0.0
    
    total_gross_pnl = sum(t['gross_pnl'] for t in trade_history)
    total_est_fees = sum(t['est_fees'] for t in trade_history)
    net_realized_pnl = total_gross_pnl - total_est_fees

    unrealized_gross = 0.0
    if in_pos and last_bid > 0:
        unrealized_gross = pos_qty * (last_bid - entry_price)

    final_equity = capital + unrealized_gross
    profit_factor = (sum(t['gross_pnl'] for t in wins) / abs(sum(t['gross_pnl'] for t in losses))) if losses and abs(sum(t['gross_pnl'] for t in losses)) > 0 else (999.0 if wins else 0.0)
    avg_trade_gross = (total_gross_pnl / total_trades) if total_trades > 0 else 0.0

    print(f"Completed Trades       : {total_trades} (Wins: {len(wins)} | Loss: {len(losses)} | Even: {len(evens)})")
    print(f"Win Rate (Realized)    : {win_rate:.2f}%")
    print(f"Gross Realized PnL     : {total_gross_pnl:+,.1f} TMN")
    print(f"Total Estimated Fees   : -{total_est_fees:,.1f} TMN (Ref 0.1%/side)")
    print(f"Net Realized (Fee-Adj) : {net_realized_pnl:+,.1f} TMN")
    if in_pos:
        print(f"Open Position Status   : ACTIVE ({pos_qty:.2f} USDT @ {entry_price:,.0f})")
        print(f"Current Unrealized PnL : {unrealized_gross:+,.1f} TMN")
    print(f"Total Equity (NAV)     : {final_equity:,.1f} TMN (Delta: {final_equity - INITIAL_CAPITAL:+,.1f} TMN)")
    print(f"Max Peak-to-Valley DD  : {max_drawdown_pct:.3f}%")
    print(f"Profit Factor          : {profit_factor:.2f}")
    print(f"Expectancy / Trade     : {avg_trade_gross:+,.2f} TMN (Gross)")
    print("="*75)

try:
    while True:
        tick += 1
        bid, b_qty, ask, a_qty = fetch_live_orderbook()
        now_str = datetime.now().strftime('%H:%M:%S')

        if not bid or not ask:
            print(f"[{tick:04d}] {now_str} | [FEED-SYNC] Awaiting depth snapshot...")
            time.sleep(0.8)
            continue

        last_bid = bid
        spread = ask - bid
        imbalance = (b_qty / a_qty) if a_qty > 0 else 1.0

        unrealized = pos_qty * (bid - entry_price) if in_pos else 0.0
        current_equity = capital + unrealized
        if current_equity > peak_capital:
            peak_capital = current_equity
        current_dd = ((peak_capital - current_equity) / peak_capital) * 100.0 if peak_capital > 0 else 0.0
        if current_dd > max_drawdown_pct:
            max_drawdown_pct = current_dd

        if not in_pos:
            # High frequency entry condition: Spread present and buying pressure / equilibrium
            print(f"[{tick:04d}] {now_str} | Bid: {bid:,.0f} ({b_qty:,.0f}U) | Ask: {ask:,.0f} ({a_qty:,.0f}U) | Sprd: {spread:,.0f}T | Imb: {imbalance:.2f} | Scanning...")

            # Enter if spread >= 1 and book is not heavily ask-skewed
            if spread >= MIN_SPREAD_ENTRY and imbalance >= 0.90:
                entry_price = bid
                target_price = ask
                trade_budget = capital * TRADE_PCT
                pos_qty = trade_budget / entry_price
                entry_time = time.time()
                highest_bid_seen = bid
                active_stop_price = entry_price - BASE_STOP_LOSS_TMN
                in_pos = True
                print(f"--> [MICRO-ENTRY] Buy @ {entry_price:,.0f} | Target: {target_price:,.0f} | Stop: {active_stop_price:,.0f} | Qty: {pos_qty:.2f}U")
        else:
            elapsed = int(time.time() - entry_time)
            unrealized_pnl = pos_qty * (bid - entry_price)

            if bid > highest_bid_seen:
                highest_bid_seen = bid
                # Micro trailing profit: lock +1 TMN if price moved
                if bid > entry_price and active_stop_price < entry_price:
                    active_stop_price = entry_price
                    print(f"--> [BREAKEVEN-LOCK] Stop adjusted to Entry {active_stop_price:,.0f}")

            print(f"[{tick:04d}] {now_str} | IN_POS | Bid: {bid:,.0f} | Target: {target_price:,.0f} | Stop: {active_stop_price:,.0f} | Upnl: {unrealized_pnl:+,.1f}T | Age: {elapsed}s")

            # Exit triggers
            if bid >= target_price:
                closed_pnl = pos_qty * (bid - entry_price)
                fees = (entry_price * pos_qty * ESTIMATED_FEE_RATE) + (bid * pos_qty * ESTIMATED_FEE_RATE)
                capital += closed_pnl
                trade_history.append({'gross_pnl': closed_pnl, 'est_fees': fees, 'duration': elapsed})
                in_pos = False
                print(f"--> [TARGET HIT] Exited @ {bid:,.0f} | Gross: +{closed_pnl:,.1f} TMN | Capital: {capital:,.0f} TMN")
                with open(csv_path, "a") as f:
                    f.write(f"{datetime.now().isoformat()},TP,{entry_price},{bid},{pos_qty:.4f},{closed_pnl:.2f},{fees:.2f},{elapsed},{capital:.2f}\n")

            elif bid <= active_stop_price:
                closed_pnl = pos_qty * (bid - entry_price)
                fees = (entry_price * pos_qty * ESTIMATED_FEE_RATE) + (bid * pos_qty * ESTIMATED_FEE_RATE)
                capital += closed_pnl
                trade_history.append({'gross_pnl': closed_pnl, 'est_fees': fees, 'duration': elapsed})
                in_pos = False
                outcome_type = "TRAIL_PROFIT" if closed_pnl > 0 else "MICRO_STOP"
                print(f"--> [{outcome_type}] Triggered @ {bid:,.0f} | PnL: {closed_pnl:+,.1f} TMN | Capital: {capital:,.0f} TMN")
                with open(csv_path, "a") as f:
                    f.write(f"{datetime.now().isoformat()},{outcome_type},{entry_price},{bid},{pos_qty:.4f},{closed_pnl:.2f},{fees:.2f},{elapsed},{capital:.2f}\n")

            elif elapsed >= MAX_HOLD_SECONDS:
                closed_pnl = unrealized_pnl
                fees = (entry_price * pos_qty * ESTIMATED_FEE_RATE) + (bid * pos_qty * ESTIMATED_FEE_RATE)
                capital += closed_pnl
                trade_history.append({'gross_pnl': closed_pnl, 'est_fees': fees, 'duration': elapsed})
                in_pos = False
                print(f"--> [FAST-TURNOVER TIMEOUT] Exited @ {bid:,.0f} | PnL: {closed_pnl:+,.1f} TMN | Capital: {capital:,.0f} TMN")
                with open(csv_path, "a") as f:
                    f.write(f"{datetime.now().isoformat()},TIMEOUT,{entry_price},{bid},{pos_qty:.4f},{closed_pnl:.2f},{fees:.2f},{elapsed},{capital:.2f}\n")

        time.sleep(0.7)

except KeyboardInterrupt:
    print_performance_summary()
