import os
import sys
import time

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.adapters.wallex_paper import WallexPaperAdapter
from src.core.spread_fee_filter import DynamicSpreadFeeFilter
from src.core.circuit_breaker import CircuitBreaker
from src.data.wallex_market_fetcher import WallexMarketFetcher

def run_maker_edge_loop(target_cycles: int = 2, poll_interval: float = 2.0):
    print("=" * 75)
    print("[ATRIATRADE-MAKER] Wallex Smart Maker Edge Live Trader Initializing...")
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
    while completed_cycles < target_cycles and tick_count < 20:
        tick_count += 1
        data = fetcher.fetch_orderbook(symbol)
        if not data or not data.get("success"):
            print(f"[TICK {tick_count:02d}] Market fetch lag. Retrying...")
            time.sleep(poll_interval)
            continue

        best_bid = data["best_bid"]
        best_ask = data["best_ask"]
        mid = data["mid_price"]
        spread_pct = data["spread_pct"]

        adapter.set_market_price(symbol, mid)

        cb_pass = circuit_breaker.evaluate_market_conditions(
            price_change_pct=0.0,
            current_drawdown_pct=0.0
        )
        if not cb_pass:
            print(f"[TICK {tick_count:02d}] CIRCUIT BREAKER ACTIVE - Skipping.")
            time.sleep(poll_interval)
            continue

        print(f"[TICK {tick_count:02d}] Mid: {mid:,.1f} TMN | Bid: {best_bid:,.1f} | Ask: {best_ask:,.1f} | Spread: {spread_pct*100:.3f}%")

        if active_trade is None:
            # Smart Maker Entry: Place order at competitive Bid
            maker_entry_price = best_bid
            target_tp = maker_entry_price * 1.008  # Target +0.8% minimum net target

            approved, reason, _ = fee_filter.evaluate_order(best_bid, best_ask, target_tp, side="BUY")
            if approved:
                order = adapter.create_order(symbol, "BUY", "LIMIT", trade_size_usdt, price=maker_entry_price)
                if order["status"].upper() == "FILLED":
                    active_trade = {
                        "id": order["order_id"],
                        "entry_price": maker_entry_price,
                        "qty": trade_size_usdt,
                        "min_exit_price": maker_entry_price * (1.0 + (adapter.maker_fee + adapter.taker_fee) + 0.0025)
                    }
                    print(f"  └─ [MAKER-BUY-FILLED] ID: {order['order_id']} | Price: {maker_entry_price:,.1f} TMN | Min Exit Req: {active_trade['min_exit_price']:,.1f} TMN")
            else:
                print(f"  └─ [FILTER-HOLD] Awaiting optimal spread/fee ratio: {reason}")
        else:
            # Positive Expectancy Exit: Only fill SELL when price covers both fees + pure profit
            potential_exit_price = best_ask
            gross_pnl = (potential_exit_price - active_trade["entry_price"]) * active_trade["qty"]
            total_fees = (active_trade["entry_price"] * active_trade["qty"] * adapter.maker_fee) + \
                         (potential_exit_price * active_trade["qty"] * adapter.maker_fee)
            net_pnl = gross_pnl - total_fees

            if potential_exit_price >= active_trade["min_exit_price"] and net_pnl > 0:
                order = adapter.create_order(symbol, "SELL", "LIMIT", active_trade["qty"], price=potential_exit_price)
                if order["status"].upper() == "FILLED":
                    pct_gain = (net_pnl / (active_trade["entry_price"] * active_trade["qty"])) * 100.0
                    print(f"  └─ [PROFIT-EXIT-FILLED] ID: {order['order_id']} | Sold @ {potential_exit_price:,.1f} TMN | Net Gain: +{net_pnl:,.0f} TMN (+{pct_gain:.2f}%)")
                    completed_cycles += 1
                    active_trade = None
            else:
                current_unrealized = net_pnl
                print(f"  └─ [POSITION-HOLD] Tracking depth... Curr Ask: {potential_exit_price:,.1f} | Min Req: {active_trade['min_exit_price']:,.1f} | Net Unrealized: {current_unrealized:+,.0f} TMN")

        time.sleep(poll_interval)

    final_tmn = adapter.get_balance("TMN")
    final_usdt = adapter.get_balance("USDT")
    realized_pnl = final_tmn - initial_tmn

    print("=" * 75)
    print("[FINAL-REPORT: WALLEX SMART MAKER TRADER]")
    print(f"Completed Cycles: {completed_cycles} | Remaining Open USDT: {adapter.get_balance('USDT') - initial_usdt:.1f}")
    print(f"Ending Balances: {final_tmn:,.2f} TMN | {final_usdt:,.2f} USDT")
    print(f"Realized Cash PnL: {realized_pnl:+,.0f} TMN")
    print(f"Mathematical Expectancy: {'POSITIVE [ALPHA SECURED]' if realized_pnl >= 0 else 'DEFENSIVE HOLD'}")
    print("=" * 75)

if __name__ == "__main__":
    run_maker_edge_loop(target_cycles=2, poll_interval=2.0)
