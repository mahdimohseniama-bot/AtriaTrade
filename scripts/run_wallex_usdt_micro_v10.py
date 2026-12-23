import os
import time
import requests
from datetime import datetime

# ===========================================================================
# ATRIA-ENGINE V10 - HIGH-FREQUENCY SPREAD SCALPER (PAPER / FORWARD TEST)
# Ctrl+C => full summary. Per-second log. CSV log of every trade.
# ===========================================================================
SYMBOL = "USDTTMN"
INITIAL_CAPITAL = 12_000_000.0
TRADE_PCT = 0.20                # share of capital per trade
MIN_SPREAD = 3.0                # min spread (TMN) to place a buy
MIN_EDGE = 2.0                  # min target profit per USDT (TMN)
ENTRY_TIMEOUT = 30              # cancel unfilled buy after N sec
REPEG_DIST = 5.0                # cancel buy if best bid ran this far above it
MAX_HOLD = 120                  # force exit after N sec in position
STOP_LOSS = 15.0                # hard stop (TMN per USDT below entry)
LOCK_FRACTION = 0.5             # at this part of the way to target, lock stop at entry+1
POLL = 0.4                      # seconds between depth requests
LOG_EVERY = 1.0                 # status line every N seconds

# FEES: set the real rate of your Wallex account here (per side, 0.001 = 0.1%).
# FEE_RATE is applied to the simulated capital. ASSUMED_FEE_RATE is always
# tracked separately so the summary shows "net after fee" next to gross.
FEE_RATE = 0.0
ASSUMED_FEE_RATE = 0.001

CSV_PATH = "logs/paper_trades_v10.csv"
os.makedirs("logs", exist_ok=True)
if not os.path.exists(CSV_PATH):
    with open(CSV_PATH, "w") as f:
        f.write("time,reason,entry,exit,qty,gross_pnl,fee_applied,fee_assumed,hold_s,capital\n")

session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/122.0",
    "Accept": "application/json",
    "Cache-Control": "no-cache",
})


def _px(level):
    return float(level["price"] if isinstance(level, dict) else level[0])


def _qty(level):
    return float(level["quantity"] if isinstance(level, dict) else level[1])


def fetch_book():
    url = f"https://api.wallex.ir/v1/depth?symbol={SYMBOL}&_={int(time.time() * 1000)}"
    try:
        r = session.get(url, timeout=2.5)
        if r.status_code == 429:
            return "RATE"
        if r.status_code == 200:
            res = r.json().get("result", {})
            bids, asks = res.get("bid", []), res.get("ask", [])
            if bids and asks:
                return _px(bids[0]), _qty(bids[0]), _px(asks[0]), _qty(asks[0])
    except Exception:
        pass
    return None


capital = INITIAL_CAPITAL
peak = INITIAL_CAPITAL
max_dd = 0.0
state = "IDLE"                  # IDLE -> BUY_PENDING -> IN_POS
buy_px = qty = entry = target = stop = 0.0
order_t = entry_t = 0.0
trades = []
last_bid = 0.0
start_t = time.time()
errors = 0
cancels = 0


def close_trade(reason, exit_px, elapsed):
    global capital, state
    gross = qty * (exit_px - entry)
    fee_applied = FEE_RATE * qty * (entry + exit_px)
    fee_assumed = ASSUMED_FEE_RATE * qty * (entry + exit_px)
    capital += gross - fee_applied
    trades.append({"gross": gross, "fee": fee_applied, "fee_assumed": fee_assumed, "hold": elapsed})
    state = "IDLE"
    print(f"--> [{reason}] exit {exit_px:,.0f} | gross {gross:+,.1f} | fee {fee_applied:,.1f} | capital {capital:,.1f}")
    with open(CSV_PATH, "a") as f:
        f.write(f"{datetime.now().isoformat()},{reason},{entry},{exit_px},{qty:.4f},"
                f"{gross:.2f},{fee_applied:.2f},{fee_assumed:.2f},{elapsed},{capital:.2f}\n")


def summary():
    n = len(trades)
    wins = [t for t in trades if t["gross"] - t["fee"] > 0]
    losses = [t for t in trades if t["gross"] - t["fee"] <= 0]
    net = sum(t["gross"] - t["fee"] for t in trades)
    gross = sum(t["gross"] for t in trades)
    net_assumed = sum(t["gross"] - t["fee_assumed"] for t in trades)
    gp = sum(t["gross"] - t["fee"] for t in wins)
    gl = abs(sum(t["gross"] - t["fee"] for t in losses))
    pf = gp / gl if gl > 0 else (999.0 if gp > 0 else 0.0)
    hours = max((time.time() - start_t) / 3600.0, 1e-9)
    unreal = qty * (last_bid - entry) if state == "IN_POS" and last_bid else 0.0
    print("\n" + "=" * 75)
    print("                      SESSION PERFORMANCE SUMMARY")
    print("=" * 75)
    print(f"Run time               : {hours * 60:.1f} min")
    print(f"Completed Trades       : {n}  ({n / hours:.1f} per hour)")
    print(f"Unfilled buys cancelled: {cancels}")
    print(f"Win Rate               : {(len(wins) / n * 100 if n else 0):.2f}% ({len(wins)} W / {len(losses)} L)")
    print(f"Gross PnL (no fee)     : {gross:+,.1f} TMN")
    print(f"Net PnL (FEE_RATE={FEE_RATE*100:.3f}%) : {net:+,.1f} TMN")
    print(f"Net PnL if fee={ASSUMED_FEE_RATE*100:.3f}%/side: {net_assumed:+,.1f} TMN")
    if state == "IN_POS":
        print(f"Open position          : {qty:.2f} USDT @ {entry:,.0f} | Unrealized {unreal:+,.1f} TMN")
    print(f"Total Equity (NAV)     : {capital + unreal:,.1f} TMN (Delta {capital + unreal - INITIAL_CAPITAL:+,.1f})")
    print(f"Max Drawdown           : {max_dd:.4f}%")
    print(f"Profit Factor          : {pf:.2f}")
    print(f"Expectancy / trade     : {(net / n if n else 0):+,.2f} TMN")
    print(f"API errors             : {errors}")
    print("=" * 75)


print("=" * 75)
print("[ATRIA-ENGINE-V10] HIGH-FREQUENCY SPREAD SCALPER (PAPER)")
print(f"Capital {INITIAL_CAPITAL:,.0f} | Alloc {TRADE_PCT*100:.0f}% | Poll {POLL}s | FEE_RATE {FEE_RATE*100:.3f}%")
print("Fill model: conservative (buy fills only if ask <= our buy price,")
print("            sell fills only if bid >= our target)")
print("=" * 75)

last_log = 0.0
tick = 0
try:
    while True:
        tick += 1
        book = fetch_book()
        if book == "RATE":
            errors += 1
            print("[RATE-LIMIT] 429 from API, backing off 5s")
            time.sleep(5)
            continue
        if not book:
            errors += 1
            time.sleep(1)
            continue

        bid, bq, ask, aq = book
        last_bid = bid
        spread = ask - bid
        now = time.time()
        stamp = datetime.now().strftime("%H:%M:%S")

        unreal = qty * (bid - entry) if state == "IN_POS" else 0.0
        eq = capital + unreal
        peak = max(peak, eq)
        max_dd = max(max_dd, (peak - eq) / peak * 100.0)

        if state == "IDLE":
            if spread >= MIN_SPREAD:
                buy_px = bid
                qty = capital * TRADE_PCT / buy_px
                order_t = now
                state = "BUY_PENDING"
                print(f"--> [BUY ORDER] limit {buy_px:,.0f} x {qty:.2f} USDT | spread {spread:,.0f}")

        elif state == "BUY_PENDING":
            if ask <= buy_px:                        # market traded down through our price
                entry = buy_px
                entry_t = now
                target = entry + max(MIN_EDGE, spread)
                stop = entry - STOP_LOSS
                state = "IN_POS"
                print(f"--> [BUY FILLED] @ {entry:,.0f} | target {target:,.0f} | stop {stop:,.0f}")
            elif now - order_t > ENTRY_TIMEOUT or bid - buy_px >= REPEG_DIST:
                cancels += 1
                state = "IDLE"
                print(f"--> [BUY CANCELLED] not filled (bid {bid:,.0f})")

        elif state == "IN_POS":
            elapsed = int(now - entry_t)
            if bid >= entry + (target - entry) * LOCK_FRACTION and stop < entry + 1.0:
                stop = entry + 1.0
                print(f"--> [PROFIT-LOCK] stop raised to {stop:,.0f}")
            if bid >= target:
                close_trade("TARGET", target, elapsed)
            elif bid <= stop:
                close_trade("TRAIL_PROFIT" if stop > entry else "STOP", bid, elapsed)
            elif elapsed >= MAX_HOLD:
                close_trade("TIMEOUT", bid, elapsed)

        if now - last_log >= LOG_EVERY:
            last_log = now
            n = len(trades)
            net = sum(t["gross"] - t["fee"] for t in trades)
            extra = f" | tgt {target:,.0f} stp {stop:,.0f} upnl {unreal:+,.1f}" if state == "IN_POS" else ""
            print(f"[{tick:05d}] {stamp} | {state:<11} | bid {bid:,.0f}({bq:,.0f}) ask {ask:,.0f}({aq:,.0f}) "
                  f"spr {spread:,.0f} | trades {n} | net {net:+,.1f}{extra}")

        time.sleep(POLL)

except KeyboardInterrupt:
    summary()

