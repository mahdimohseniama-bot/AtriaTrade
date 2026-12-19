import sys
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import time
import json
from datetime import datetime
from src.adapters.wallex_paper import WallexPaperAdapter

def parse_order_book(ob):
    bid, ask = 0.0, 0.0
    bid_qty, ask_qty = 0.0, 0.0
    if not isinstance(ob, dict):
        return bid, ask, bid_qty, ask_qty
    bids = ob.get("bids", [])
    if bids and isinstance(bids, list):
        first_bid = bids[0]
        if isinstance(first_bid, dict):
            bid = float(first_bid.get("price", 0.0))
            bid_qty = float(first_bid.get("quantity", 0.0))
    asks = ob.get("asks", [])
    if asks and isinstance(asks, list):
        first_ask = asks[0]
        if isinstance(first_ask, dict):
            ask = float(first_ask.get("price", 0.0))
            ask_qty = float(first_ask.get("quantity", 0.0))
    return bid, ask, bid_qty, ask_qty

def is_order_ok(res):
    if not isinstance(res, dict):
        return False
    if res.get("status") in ["success", "FILLED", "OPEN"]:
        return True
    return False

def run_session(total_ticks=40, interval_sec=1):
    adapter = WallexPaperAdapter(initial_balances={"tm": 50000000.0, "usdt": 1000.0})
    symbol = "USDTTMN"

    start_tm = adapter.get_balance("tm")
    start_usdt = adapter.get_balance("usdt")

    print("=" * 80)
    print("[ATRIATRADE-FORWARD] Wallex Real-Time Forward Alpha Engine (Alpha v10 - Spread/Fee Filtered)")
    print(f"[START TIME] {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"[INITIAL BALANCE] TMN: {start_tm:,.2f} | USDT: {start_usdt:,.2f}")
    print("=" * 80)

    position = None
    trades = []
    realized_pnl_tmn = 0.0
    price_history = []

    # Fee assumptions: Maker 0.1% / 0.2%, roundtrip buffer ~0.25%
    FEE_THRESHOLD_PCT = 0.0025
    TP_PCT = 0.0035  # Target net gain after fees
    SL_PCT = 0.0020  # Max loss cut

    for tick in range(1, total_ticks + 1):
        ob = adapter.get_order_book(symbol)
        bid, ask, bid_qty, ask_qty = parse_order_book(ob)

        if bid <= 0 or ask <= 0:
            print(f"[TICK {tick:02d}] [EMPTY DATA] Invalid bid/ask extracted.")
            time.sleep(interval_sec)
            continue

        mid_price = (bid + ask) / 2.0
        price_history.append(mid_price)
        if len(price_history) > 10:
            price_history.pop(0)

        spread_pct = (ask - bid) / ask
        imbalance = (bid_qty - ask_qty) / (bid_qty + ask_qty) if (bid_qty + ask_qty) > 0 else 0.0

        # Momentum check
        momentum_up = len(price_history) >= 3 and price_history[-1] >= price_history[-2] >= price_history[-3]

        if not position:
            # Entry condition: Tight spread + Orderbook bid pressure + positive momentum
            if spread_pct <= FEE_THRESHOLD_PCT and (imbalance > 0.1 or momentum_up):
                trade_size_tmn = 10000000.0
                qty_usdt = round(trade_size_tmn / ask, 4)
                order = adapter.place_order(symbol=symbol, side="BUY", order_type="LIMIT", amount=qty_usdt, price=ask)
                if is_order_ok(order):
                    order_details = order.get("result", {})
                    exec_price = float(order_details.get("price", ask))
                    fee_paid = float(order_details.get("fee", 0.0))
                    position = {
                        "entry_price": exec_price,
                        "amount": qty_usdt,
                        "cost_tmn": (qty_usdt * exec_price) + fee_paid,
                        "entry_tick": tick
                    }
                    print(f"[TICK {tick:02d}] >>> BUY ENTRY @ {exec_price:,.1f} | Qty: {qty_usdt} USDT | Fee: {fee_paid:,.1f} TMN | Imbal: {imbalance:+.2f}")
            else:
                print(f"[TICK {tick:02d}] [SCAN] Bid: {bid:,.1f} | Ask: {ask:,.1f} | Spread: {spread_pct*100:.4f}% | Imbal: {imbalance:+.2f}")
        else:
            entry_p = position["entry_price"]
            ticks_in_pos = tick - position["entry_tick"]
            current_ret = (bid - entry_p) / entry_p

            exit_signal = False
            exit_reason = ""

            if current_ret >= TP_PCT:
                exit_signal = True
                exit_reason = "TAKE_PROFIT"
            elif current_ret <= -SL_PCT:
                exit_signal = True
                exit_reason = "STOP_LOSS"
            elif ticks_in_pos >= 8 or tick == total_ticks:
                exit_signal = True
                exit_reason = "TIMEOUT_EXPIRY"

            if exit_signal:
                sell_order = adapter.place_order(symbol=symbol, side="SELL", order_type="LIMIT", amount=position["amount"], price=bid)
                if is_order_ok(sell_order):
                    order_details = sell_order.get("result", {})
                    sell_fee = float(order_details.get("fee", 0.0))
                    revenue_tmn = (position["amount"] * bid) - sell_fee
                    trade_pnl = revenue_tmn - position["cost_tmn"]
                    realized_pnl_tmn += trade_pnl
                    ret_pct = trade_pnl / position["cost_tmn"]
                    trades.append({
                        "entry_price": entry_p,
                        "exit_price": bid,
                        "amount": position["amount"],
                        "return_pct": ret_pct * 100.0,
                        "pnl_tmn": trade_pnl,
                        "net_pnl_tmn": trade_pnl,
                        "exit_reason": exit_reason
                    })
                    print(f"[TICK {tick:02d}] <<< SELL EXIT ({exit_reason}) @ {bid:,.1f} | Fee: {sell_fee:,.1f} TMN | PnL: {trade_pnl:+,.1f} TMN ({ret_pct*100:+.2f}%)")
                    position = None
            else:
                floating_pnl = (position["amount"] * bid) - position["cost_tmn"]
                print(f"[TICK {tick:02d}] [HOLDING] Entry: {entry_p:,.1f} | Bid: {bid:,.1f} | PnL: {floating_pnl:+,.1f} TMN | Age: {ticks_in_pos}t")

        time.sleep(interval_sec)

    win_count = len([t for t in trades if t["net_pnl_tmn"] > 0])
    win_rate = (win_count / len(trades) * 100.0) if trades else 0.0

    print("=" * 80)
    print(f"[SESSION REPORT]")
    print(f"Total Ticks: {total_ticks} | Executed Trades: {len(trades)} | Win Rate: {win_rate:.1f}%")
    print(f"Strategy Realized Net PnL (Fee-Deducted): {realized_pnl_tmn:+,.2f} TMN")
    print(f"Final Balances -> TMN: {adapter.get_balance('tm'):,.2f} | USDT: {adapter.get_balance('usdt'):,.2f}")
    print("=" * 80)

    log_dir = os.path.expanduser("~/AtriaTrade/data/forward_logs")
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, f"session_{int(time.time())}.json")
    with open(log_file, "w") as f:
        json.dump({
            "timestamp": datetime.now().isoformat(),
            "trades": trades,
            "net_pnl": realized_pnl_tmn,
            "win_rate": win_rate
        }, f, indent=2)
    print(f"[JOURNAL] Saved to {log_file}")
    print("=" * 80)

if __name__ == "__main__":
    run_session()
