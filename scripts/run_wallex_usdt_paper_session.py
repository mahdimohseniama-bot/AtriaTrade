import time
import requests
from datetime import datetime

# ===========================================================================
# [ATRIA-ENGINE-V9.1] TRAILING-PROFIT REAL FORWARD TESTER
# ===========================================================================
SYMBOL = "USDTTMN"
INITIAL_CAPITAL = 12_000_000.0   # 12M TMN
TRADE_PCT = 0.20                 # 20%
MIN_SPREAD_ENTRY = 4.0           # Minimum spread in Tomans
MAX_HOLD_SECONDS = 180           # 3 minutes time limit
BASE_STOP_LOSS_TMN = 25.0        # Initial safety net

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
print("[ATRIA-ENGINE-V9.1] REAL-DEPTH SPREAD CAPTURE WITH DYNAMIC TRAILING")
print(f"Capital: {INITIAL_CAPITAL:,.0f} TMN | Allocation: {TRADE_PCT*100:.0f}% | Trailing Lock: ON")
print("===========================================================================")

tick = 0
last_bid = 0.0

def print_performance_summary():
    print("\n" + "="*75)
    print("                      SESSION PERFORMANCE SUMMARY")
    print("="*75)
    total_trades = len(trade_history)
    wins = [t for t in trade_history if t['pnl'] > 0]
    losses = [t for t in trade_history if t['pnl'] < 0]
    win_rate = (len(wins) / total_trades * 100.0) if total_trades > 0 else 0.0
    gross_profit = sum(t['pnl'] for t in wins)
    gross_loss = abs(sum(t['pnl'] for t in losses))
    net_realized_pnl = gross_profit - gross_loss

    # If position is still open at shutdown
    unrealized_now = 0.0
    if in_pos and last_bid > 0:
        unrealized_now = pos_qty * (last_bid - entry_price)

    final_equity = capital + unrealized_now
    profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else (999.0 if gross_profit > 0 else 0.0)
    avg_trade = (net_realized_pnl / total_trades) if total_trades > 0 else 0.0

    print(f"Completed Trades       : {total_trades}")
    print(f"Win Rate (Realized)    : {win_rate:.2f}% ({len(wins)} W / {len(losses)} L)")
    print(f"Realized PnL           : {net_realized_pnl:+,.1f} TMN")
    if in_pos:
        print(f"Open Position Status   : ACTIVE ({pos_qty:.2f} USDT @ {entry_price:,.0f})")
        print(f"Current Unrealized PnL : {unrealized_now:+,.1f} TMN (At Last Bid: {last_bid:,.0f})")
    print(f"Total Equity (NAV)     : {final_equity:,.1f} TMN (Delta: {final_equity - INITIAL_CAPITAL:+,.1f} TMN)")
    print(f"Max Peak-to-Valley DD  : {max_drawdown_pct:.3f}%")
    print(f"Profit Factor          : {profit_factor:.2f}")
    print(f"Expectancy Per Trade   : {avg_trade:+,.2f} TMN")
    print("="*75)

try:
    while True:
        tick += 1
        bid, b_qty, ask, a_qty = fetch_live_orderbook()
        now_str = datetime.now().strftime('%H:%M:%S')

        if not bid or not ask:
            print(f"[{tick:04d}] {now_str} | [FEED-SYNC] Awaiting depth snapshot...")
            time.sleep(1)
            continue

        last_bid = bid
        spread = ask - bid

        # Equity Tracking
        unrealized = pos_qty * (bid - entry_price) if in_pos else 0.0
        current_equity = capital + unrealized
        if current_equity > peak_capital:
            peak_capital = current_equity
        current_dd = ((peak_capital - current_equity) / peak_capital) * 100.0 if peak_capital > 0 else 0.0
        if current_dd > max_drawdown_pct:
            max_drawdown_pct = current_dd

        if not in_pos:
            if spread >= MIN_SPREAD_ENTRY or tick % 3 == 0:
                print(f"[{tick:04d}] {now_str} | Bid: {bid:,.0f} ({b_qty:,.0f}U) | Ask: {ask:,.0f} ({a_qty:,.0f}U) | Sprd: {spread:,.0f}T | Scanning...")

            # ENTRY: Spread valid AND strong bid queue
            if spread >= MIN_SPREAD_ENTRY and b_qty >= (a_qty * 0.8):
                entry_price = bid
                target_price = ask
                trade_budget = capital * TRADE_PCT
                pos_qty = trade_budget / entry_price
                entry_time = time.time()
                highest_bid_seen = bid
                active_stop_price = entry_price - BASE_STOP_LOSS_TMN
                in_pos = True
                print(f"--> [ENTRY EXECUTED] Limit Buy @ {entry_price:,.0f} | Target: {target_price:,.0f} | Initial Stop: {active_stop_price:,.0f}")
        else:
            elapsed = int(time.time() - entry_time)
            unrealized_pnl = pos_qty * (bid - entry_price)

            # DYNAMIC TRAILING PROFIT LOGIC:
            if bid > highest_bid_seen:
                highest_bid_seen = bid
                # If price reached >= 50% of the target spread, lock in breakeven + 2 Tomans
                halfway = entry_price + ((target_price - entry_price) * 0.5)
                if bid >= halfway and active_stop_price < entry_price + 2.0:
                    active_stop_price = entry_price + 2.0
                    print(f"--> [PROFIT-LOCK ENGAGED] Stop raised to {active_stop_price:,.0f} (Guaranteed Win)")

            print(f"[{tick:04d}] {now_str} | IN_POS | Bid: {bid:,.0f} | Target: {target_price:,.0f} | TrailStop: {active_stop_price:,.0f} | Upnl: {unrealized_pnl:+,.1f}T | Age: {elapsed}s")

            # 1. TAKE PROFIT REACHED
            if bid >= target_price:
                closed_pnl = pos_qty * (bid - entry_price)
                capital += closed_pnl
                trade_history.append({'pnl': closed_pnl, 'duration': elapsed})
                in_pos = False
                print(f"--> [TARGET HIT] Exited @ {bid:,.0f} | Real Profit: +{closed_pnl:,.1f} TMN | Capital: {capital:,.0f} TMN")
                with open(csv_path, "a") as f:
                    f.write(f"{datetime.now().isoformat()},TP,{entry_price},{bid},{pos_qty:.4f},{closed_pnl:.2f},{elapsed},{capital:.2f}\n")

            # 2. TRAILING STOP TRIGGERED
            elif bid <= active_stop_price:
                closed_pnl = pos_qty * (bid - entry_price)
                capital += closed_pnl
                trade_history.append({'pnl': closed_pnl, 'duration': elapsed})
                in_pos = False
                outcome_type = "TRAIL_PROFIT" if closed_pnl > 0 else "DEFENSIVE_STOP"
                print(f"--> [{outcome_type}] Triggered @ {bid:,.0f} | PnL: {closed_pnl:+,.1f} TMN | Capital: {capital:,.0f} TMN")
                with open(csv_path, "a") as f:
                    f.write(f"{datetime.now().isoformat()},{outcome_type},{entry_price},{bid},{pos_qty:.4f},{closed_pnl:.2f},{elapsed},{capital:.2f}\n")

            # 3. MAX TIME EXCEEDED
            elif elapsed >= MAX_HOLD_SECONDS:
                closed_pnl = unrealized_pnl
                capital += closed_pnl
                trade_history.append({'pnl': closed_pnl, 'duration': elapsed})
                in_pos = False
                print(f"--> [TIMEOUT EXIT] Exited @ {bid:,.0f} | PnL: {closed_pnl:+,.1f} TMN | Capital: {capital:,.0f} TMN")
                with open(csv_path, "a") as f:
                    f.write(f"{datetime.now().isoformat()},TIMEOUT,{entry_price},{bid},{pos_qty:.4f},{closed_pnl:.2f},{elapsed},{capital:.2f}\n")

        time.sleep(1)

except KeyboardInterrupt:
    print_performance_summary()
