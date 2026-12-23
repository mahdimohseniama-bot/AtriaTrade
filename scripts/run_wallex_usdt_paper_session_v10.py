import csv
import math
import os
import time
import requests
from collections import deque
from datetime import datetime

# ===========================================================================
# [ATRIA-ENGINE-V10] REALISTIC FEE-AWARE WALLEX PAPER ENGINE
# ===========================================================================
# Important:
# This is a realistic paper simulator.
# It does not guarantee profit and does not use Ask prices as sell fills.
# ===========================================================================

SYMBOL = "USDTTMN"

INITIAL_CAPITAL = 12_000_000.0
TRADE_PCT = 0.20

# Replace this with the exact effective Wallex fee for your account.
FEE_RATE_PER_SIDE = 0.001

# Conservative execution assumptions.
SLIPPAGE_TMN_PER_SIDE = 1.0

# Signal configuration.
MIN_SPREAD_TMN = 1.0
MAX_ENTRY_SPREAD_TMN = 10.0
MIN_IMBALANCE = 1.15
MIN_MOMENTUM_TMN = 1.0
MOMENTUM_LOOKBACK_TICKS = 3

# Risk and trade lifecycle.
MAX_HOLD_SECONDS = 45
COOLDOWN_SECONDS = 2
MAX_DAILY_NET_LOSS = 50_000.0
MAX_TRADES_PER_SESSION = 500

# The requested minimum net profit after all estimated fees.
MIN_TARGET_NET_PROFIT_TMN = 10.0

# Stop distance must be large enough to avoid instant noise exits,
# but it is still strictly limited by the risk guard.
STOP_LOSS_TMN = 25.0

POLL_INTERVAL_SECONDS = 1.0
REQUEST_TIMEOUT_SECONDS = 3.0

CSV_PATH = "logs/paper_trades_v10_realistic.csv"

session = requests.Session()
session.headers.update({
    "User-Agent": "AtriaTrade/10.0 Termux Paper Engine",
    "Accept": "application/json",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
})


def fetch_live_orderbook():
    timestamp = int(time.time() * 1000)
    url = f"https://api.wallex.ir/v1/depth?symbol={SYMBOL}&_={timestamp}"

    try:
        response = session.get(url, timeout=REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()

        payload = response.json()
        result = payload.get("result", {})

        bids = result.get("bid", [])
        asks = result.get("ask", [])

        if not bids or not asks:
            return None

        bid_row = bids[0]
        ask_row = asks[0]

        if isinstance(bid_row, dict):
            bid = float(bid_row["price"])
            bid_qty = float(bid_row["quantity"])
        else:
            bid = float(bid_row[0])
            bid_qty = float(bid_row[1])

        if isinstance(ask_row, dict):
            ask = float(ask_row["price"])
            ask_qty = float(ask_row["quantity"])
        else:
            ask = float(ask_row[0])
            ask_qty = float(ask_row[1])

        if bid <= 0 or ask <= 0 or bid_qty <= 0 or ask_qty <= 0:
            return None

        if ask < bid:
            return None

        return bid, bid_qty, ask, ask_qty

    except Exception as exc:
        return None


def ensure_csv():
    if not os.path.exists(CSV_PATH) or os.path.getsize(CSV_PATH) == 0:
        with open(CSV_PATH, "w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow([
                "timestamp",
                "exit_type",
                "entry_ask",
                "exit_bid",
                "quantity_usdt",
                "gross_pnl_tmn",
                "fees_tmn",
                "net_pnl_tmn",
                "duration_seconds",
                "capital_after_tmn",
                "spread_at_entry_tmn",
                "imbalance_at_entry",
            ])


def calculate_fee(notional):
    return abs(notional) * FEE_RATE_PER_SIDE


def calculate_net_pnl(entry_execution, exit_execution, quantity):
    gross_pnl = quantity * (exit_execution - entry_execution)
    fees = calculate_fee(entry_execution * quantity) + calculate_fee(exit_execution * quantity)
    net_pnl = gross_pnl - fees
    return gross_pnl, fees, net_pnl


def solve_required_exit_bid(entry_execution, quantity):
    """
    Calculates the minimum Bid required to achieve the desired net profit
    after both entry and exit fees, including conservative slippage.
    """
    required_net = MIN_TARGET_NET_PROFIT_TMN

    # exit_execution = exit_bid - SLIPPAGE
    # net = q*(exit_execution-entry_execution)
    #       - fee*(q*entry_execution + q*exit_execution)
    #
    # Solved approximately and conservatively for exit_execution.
    fee = FEE_RATE_PER_SIDE
    required_exit_execution = (
        entry_execution * (1.0 + fee)
        + (required_net / quantity)
    ) / (1.0 - fee)

    required_exit_bid = required_exit_execution + SLIPPAGE_TMN_PER_SIDE
    return required_exit_bid


def append_trade(
    exit_type,
    entry_ask,
    exit_bid,
    quantity,
    gross_pnl,
    fees,
    net_pnl,
    duration,
    capital,
    entry_spread,
    entry_imbalance,
):
    with open(CSV_PATH, "a", newline="") as file:
        writer = csv.writer(file)
        writer.writerow([
            datetime.now().isoformat(timespec="seconds"),
            exit_type,
            f"{entry_ask:.4f}",
            f"{exit_bid:.4f}",
            f"{quantity:.8f}",
            f"{gross_pnl:.4f}",
            f"{fees:.4f}",
            f"{net_pnl:.4f}",
            duration,
            f"{capital:.4f}",
            f"{entry_spread:.4f}",
            f"{entry_imbalance:.6f}",
        ])


capital = INITIAL_CAPITAL
peak_capital = INITIAL_CAPITAL
max_drawdown_pct = 0.0
daily_net_pnl = 0.0

trade_history = []
price_history = deque(maxlen=50)

in_position = False
entry_ask = 0.0
entry_execution = 0.0
entry_bid = 0.0
entry_spread = 0.0
entry_imbalance = 0.0
entry_time = 0.0
quantity = 0.0
target_bid = 0.0
stop_bid = 0.0

last_bid = 0.0
last_ask = 0.0
last_feed_time = 0.0
last_exit_time = 0.0
tick = 0


def update_drawdown(unrealized_net=0.0):
    global peak_capital, max_drawdown_pct

    equity = capital + unrealized_net

    if equity > peak_capital:
        peak_capital = equity

    if peak_capital > 0:
        drawdown_pct = ((peak_capital - equity) / peak_capital) * 100.0
        max_drawdown_pct = max(max_drawdown_pct, drawdown_pct)


def close_position(exit_type, bid, now_epoch):
    global capital, daily_net_pnl, in_position
    global entry_ask, entry_execution, quantity
    global entry_time, target_bid, stop_bid

    exit_execution = bid - SLIPPAGE_TMN_PER_SIDE
    gross_pnl, fees, net_pnl = calculate_net_pnl(
        entry_execution,
        exit_execution,
        quantity,
    )

    duration = int(max(0, now_epoch - entry_time))
    capital += net_pnl
    daily_net_pnl += net_pnl

    trade_history.append({
        "type": exit_type,
        "gross_pnl": gross_pnl,
        "fees": fees,
        "net_pnl": net_pnl,
        "duration": duration,
    })

    append_trade(
        exit_type=exit_type,
        entry_ask=entry_ask,
        exit_bid=bid,
        quantity=quantity,
        gross_pnl=gross_pnl,
        fees=fees,
        net_pnl=net_pnl,
        duration=duration,
        capital=capital,
        entry_spread=entry_spread,
        entry_imbalance=entry_imbalance,
    )

    print(
        f"--> [{exit_type}] Sell @ Bid {bid:,.0f} | "
        f"Gross: {gross_pnl:+,.1f} TMN | "
        f"Fees: -{fees:,.1f} TMN | "
        f"Net: {net_pnl:+,.1f} TMN | "
        f"Capital: {capital:,.1f} TMN"
    )

    in_position = False
    entry_ask = 0.0
    entry_execution = 0.0
    quantity = 0.0
    entry_time = 0.0
    target_bid = 0.0
    stop_bid = 0.0


def print_summary():
    total = len(trade_history)
    wins = [trade for trade in trade_history if trade["net_pnl"] > 0]
    losses = [trade for trade in trade_history if trade["net_pnl"] < 0]
    breakeven = [
        trade for trade in trade_history
        if trade["net_pnl"] == 0
    ]

    gross = sum(trade["gross_pnl"] for trade in trade_history)
    fees = sum(trade["fees"] for trade in trade_history)
    net = sum(trade["net_pnl"] for trade in trade_history)

    gross_profit = sum(
        trade["gross_pnl"]
        for trade in trade_history
        if trade["gross_pnl"] > 0
    )
    gross_loss = abs(sum(
        trade["gross_pnl"]
        for trade in trade_history
        if trade["gross_pnl"] < 0
    ))

    profit_factor = (
        gross_profit / gross_loss
        if gross_loss > 0
        else (999.0 if gross_profit > 0 else 0.0)
    )

    win_rate = (len(wins) / total * 100.0) if total else 0.0
    expectancy = (net / total) if total else 0.0

    print("\n" + "=" * 79)
    print("                         SESSION PERFORMANCE SUMMARY")
    print("=" * 79)
    print(f"Completed Trades       : {total}")
    print(
        f"Net Wins / Losses      : "
        f"{len(wins)} W / {len(losses)} L / {len(breakeven)} BE"
    )
    print(f"Net Win Rate           : {win_rate:.2f}%")
    print(f"Gross Realized PnL     : {gross:+,.1f} TMN")
    print(f"Realized Fees         : -{fees:,.1f} TMN")
    print(f"Net Realized PnL       : {net:+,.1f} TMN")
    print(f"Current Capital        : {capital:,.1f} TMN")
    print(f"Capital Delta          : {capital - INITIAL_CAPITAL:+,.1f} TMN")
    print(f"Max Peak-to-Valley DD  : {max_drawdown_pct:.4f}%")
    print(f"Profit Factor Gross    : {profit_factor:.3f}")
    print(f"Net Expectancy / Trade : {expectancy:+,.2f} TMN")
    print(f"Daily Net PnL          : {daily_net_pnl:+,.1f} TMN")
    print(f"CSV Log                : {CSV_PATH}")
    print("=" * 79)


ensure_csv()

print("=" * 79)
print("[ATRIA-ENGINE-V10] REALISTIC FEE-AWARE WALLEX PAPER ENGINE")
print(
    f"Capital: {INITIAL_CAPITAL:,.0f} TMN | "
    f"Allocation: {TRADE_PCT * 100:.0f}% | "
    f"Fee/Side: {FEE_RATE_PER_SIDE * 100:.3f}%"
)
print(
    f"Execution: BUY ASK / SELL BID | "
    f"Slippage: {SLIPPAGE_TMN_PER_SIDE:.1f} TMN per side"
)
print(
    f"Entry Spread: {MIN_SPREAD_TMN:.1f}-{MAX_ENTRY_SPREAD_TMN:.1f} TMN | "
    f"Min Net Target: {MIN_TARGET_NET_PROFIT_TMN:.1f} TMN"
)
print("Paper mode only. No real orders are sent.")
print("=" * 79)

try:
    while True:
        tick += 1
        now_epoch = time.time()
        now_str = datetime.now().strftime("%H:%M:%S")

        if len(trade_history) >= MAX_TRADES_PER_SESSION:
            print("[RISK-GUARD] Maximum session trade count reached.")
            break

        if daily_net_pnl <= -MAX_DAILY_NET_LOSS and not in_position:
            print(
                f"[RISK-GUARD] Daily net loss limit reached: "
                f"{daily_net_pnl:+,.1f} TMN"
            )
            break

        book = fetch_live_orderbook()

        if book is None:
            print(
                f"[{tick:05d}] {now_str} | "
                "[FEED-SYNC] Awaiting valid orderbook snapshot..."
            )
            time.sleep(POLL_INTERVAL_SECONDS)
            continue

        bid, bid_qty, ask, ask_qty = book
        last_bid = bid
        last_ask = ask
        last_feed_time = now_epoch

        spread = ask - bid
        mid = (bid + ask) / 2.0
        price_history.append(mid)

        imbalance = bid_qty / ask_qty if ask_qty > 0 else 0.0

        if len(price_history) >= MOMENTUM_LOOKBACK_TICKS:
            momentum = mid - price_history[-MOMENTUM_LOOKBACK_TICKS]
        else:
            momentum = 0.0

        if in_position:
            elapsed = int(now_epoch - entry_time)
            exit_execution = bid - SLIPPAGE_TMN_PER_SIDE
            unrealized_gross = quantity * (exit_execution - entry_execution)
            estimated_fees = (
                calculate_fee(entry_execution * quantity)
                + calculate_fee(exit_execution * quantity)
            )
            unrealized_net = unrealized_gross - estimated_fees

            update_drawdown(unrealized_net)

            print(
                f"[{tick:05d}] {now_str} | IN_POS | "
                f"Bid: {bid:,.0f} | Ask: {ask:,.0f} | "
                f"TargetBid: {target_bid:,.0f} | "
                f"StopBid: {stop_bid:,.0f} | "
                f"NetUPnl: {unrealized_net:+,.1f}T | "
                f"Age: {elapsed}s"
            )

            if bid >= target_bid:
                close_position("NET_TARGET_HIT", bid, now_epoch)
                last_exit_time = now_epoch

            elif bid <= stop_bid:
                close_position("RISK_STOP", bid, now_epoch)
                last_exit_time = now_epoch

            elif elapsed >= MAX_HOLD_SECONDS:
                close_position("TIMEOUT", bid, now_epoch)
                last_exit_time = now_epoch

        else:
            update_drawdown(0.0)

            print(
                f"[{tick:05d}] {now_str} | SCANNING | "
                f"Bid: {bid:,.0f} ({bid_qty:,.0f}U) | "
                f"Ask: {ask:,.0f} ({ask_qty:,.0f}U) | "
                f"Spread: {spread:,.0f}T | "
                f"Imbalance: {imbalance:.2f} | "
                f"Momentum: {momentum:+.1f}T | "
                f"Capital: {capital:,.1f}"
            )

            cooldown_ok = (
                last_exit_time == 0.0
                or now_epoch - last_exit_time >= COOLDOWN_SECONDS
            )

            signal_ok = (
                cooldown_ok
                and spread >= MIN_SPREAD_TMN
                and spread <= MAX_ENTRY_SPREAD_TMN
                and imbalance >= MIN_IMBALANCE
                and momentum >= MIN_MOMENTUM_TMN
                and daily_net_pnl > -MAX_DAILY_NET_LOSS
            )

            if signal_ok:
                candidate_entry_execution = (
                    ask + SLIPPAGE_TMN_PER_SIDE
                )

                trade_budget = capital * TRADE_PCT
                candidate_quantity = (
                    trade_budget / candidate_entry_execution
                )

                candidate_target_bid = solve_required_exit_bid(
                    candidate_entry_execution,
                    candidate_quantity,
                )

                candidate_stop_bid = (
                    candidate_entry_execution
                    - STOP_LOSS_TMN
                    - SLIPPAGE_TMN_PER_SIDE
                )

                # Reject impossible or dangerous entries.
                target_distance = candidate_target_bid - bid
                risk_distance = bid - candidate_stop_bid

                if (
                    candidate_quantity > 0
                    and target_distance <= 2_000.0
                    and risk_distance > 0
                    and target_distance > spread
                ):
                    in_position = True
                    entry_bid = bid
                    entry_ask = ask
                    entry_spread = spread
                    entry_imbalance = imbalance
                    entry_execution = candidate_entry_execution
                    quantity = candidate_quantity
                    entry_time = now_epoch
                    target_bid = candidate_target_bid
                    stop_bid = candidate_stop_bid

                    print(
                        f"--> [REALISTIC-ENTRY] "
                        f"Buy @ Ask {ask:,.0f} | "
                        f"Exec: {entry_execution:,.1f} | "
                        f"Target Bid: {target_bid:,.0f} | "
                        f"Stop Bid: {stop_bid:,.0f} | "
                        f"Qty: {quantity:.6f}U | "
                        f"Required Move: {target_distance:,.1f}T"
                    )
                else:
                    print(
                        "--> [ENTRY-REJECTED] "
                        "Trade does not satisfy realistic risk/reward."
                    )

        time.sleep(POLL_INTERVAL_SECONDS)

except KeyboardInterrupt:
    print("\n[SHUTDOWN] Ctrl+C received. Stopping paper engine safely.")
    print_summary()

except Exception as exc:
    print(f"[FATAL] Unexpected engine error: {type(exc).__name__}: {exc}")
    print_summary()
