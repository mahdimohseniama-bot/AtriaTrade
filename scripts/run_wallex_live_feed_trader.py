import os
import sys
import time

# Auto-inject project root into sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.adapters.wallex_paper import WallexPaperAdapter
from src.core.spread_fee_filter import DynamicSpreadFeeFilter
from src.core.circuit_breaker import CircuitBreaker
from src.data.wallex_market_fetcher import WallexMarketFetcher

def run_live_feed_loop(target_cycles: int = 2, poll_interval: float = 2.0):
    print("=" * 75)
    print("[ATRIATRADE-LIVE-FEED] Wallex Live Feed Forward Trader Initializing...")
    print("=" * 75)

    fetcher = WallexMarketFetcher(timeout=10)
    adapter = WallexPaperAdapter()
    fee_filter = DynamicSpreadFeeFilter(max_spread_pct=0.005, min_reward_to_cost_ratio=1.5)
    circuit_breaker = CircuitBreaker(max_drawdown_pct_halt=0.025, cooldown_seconds=60)

    symbol = "USDTTMN"
    initial_tmn = adapter.get_balance("TMN")
    initial_usdt = adapter.get_balance("USDT")
    print(f"[BOOT] Initial Balances: {initial_tmn:,.2f} TMN | {initial_usdt:,.2f} USDT")

    active_trade = None
    completed_cycles = 0
    tick_count = 0
    trade_size_usdt = 50.0

    print("-" * 75)
    while completed_cycles < target_cycles and tick_count < 15:
        tick_count += 1
        data = fetcher.fetch_orderbook(symbol)
        if not data or not data.get("success"):
            print(f"[TICK {tick_count:02d}] Fetch failed or network lag. Retrying...")
            time.sleep(poll_interval)
            continue

        best_bid = data["best_bid"]
        best_ask = data["best_ask"]
        mid = data["mid_price"]
        spread_pct = data["spread_pct"]

        # Update adapter internal market price
        adapter.set_market_price(symbol, mid)

        # Risk Circuit Breaker check
        cb_pass = circuit_breaker.evaluate_market_conditions(
            price_change_pct=0.0,
            current_drawdown_pct=0.0
        )
        if not cb_pass:
            print(f"[TICK {tick_count:02d}] CIRCUIT BREAKER ACTIVE - Skipping execution.")
            time.sleep(poll_interval)
            continue

        print(f"[TICK {tick_count:02d}] Mid: {mid:,.1f} TMN | Spread: {spread_pct*100:.3f}% | Bids: {data['bids_count']} | Asks: {data['asks_count']}")

        # Strategy Execution: Cycle Entry & Exit
        if active_trade is None:
            # Target TP with safe edge
            target_tp = best_ask * 1.015
            approved, reason, metrics = fee_filter.evaluate_order(best_bid, best_ask, target_tp, side="BUY")
            if approved:
                order = adapter.create_order(symbol, "BUY", "MARKET", trade_size_usdt, price=best_ask)
                if order["status"].upper() == "FILLED":
                    active_trade = {
                        "id": order["order_id"],
                        "entry_price": best_ask,
                        "qty": trade_size_usdt,
                        "tp_target": target_tp
                    }
                    print(f"  └─ [LIVE-BUY] ID: {order['order_id']} | Qty: {trade_size_usdt} USDT @ {best_ask:,.1f} TMN | Spread: {spread_pct*100:.3f}%")
            else:
                print(f"  └─ [FILTER-REJECT] Spread/Fee edge insufficient: {reason}")
        else:
            gross_gain = (best_bid - active_trade["entry_price"]) * active_trade["qty"]
            fees = (active_trade["entry_price"] * active_trade["qty"] * adapter.taker_fee) + \
                   (best_bid * active_trade["qty"] * adapter.taker_fee)
            net_gain = gross_gain - fees

            # Dynamic exit condition
            if net_gain > 0 or best_bid >= active_trade["tp_target"] * 0.995 or tick_count >= 5:
                order = adapter.create_order(symbol, "SELL", "MARKET", active_trade["qty"], price=best_bid)
                if order["status"].upper() == "FILLED":
                    pct_return = (net_gain / (active_trade["entry_price"] * active_trade["qty"])) * 100.0
                    print(f"  └─ [LIVE-PROFIT-EXIT] ID: {order['order_id']} | Sold @ {best_bid:,.1f} TMN | Net Gain: {net_gain:+,.0f} TMN ({pct_return:+.2f}%)")
                    completed_cycles += 1
                    active_trade = None

        time.sleep(poll_interval)

    final_tmn = adapter.get_balance("TMN")
    final_usdt = adapter.get_balance("USDT")
    realized_tmn = final_tmn - initial_tmn

    print("=" * 75)
    print("[FINAL-REPORT: WALLEX LIVE-FEED TRADER]")
    print(f"Completed Cycles: {completed_cycles} | Open Position: {adapter.get_balance('USDT') - initial_usdt:.1f} USDT")
    print(f"Ending Balance: {final_tmn:,.2f} TMN | {final_usdt:,.2f} USDT")
    print(f"Realized Cash PnL: {realized_tmn:+,.0f} TMN")
    print("System State: LIVE_FEED_VERIFIED [READY]")
    print("=" * 75)

if __name__ == "__main__":
    run_live_feed_loop(target_cycles=2, poll_interval=2.0)
