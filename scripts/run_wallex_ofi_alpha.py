import os
import sys
import time

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.adapters.wallex_paper import WallexPaperAdapter
from src.core.circuit_breaker import CircuitBreaker
from src.core.orderbook_edge_detector import OrderBookEdgeDetector
from src.data.wallex_market_fetcher import WallexMarketFetcher

def run_ofi_alpha_trader(max_ticks: int = 30, poll_interval: float = 2.0):
    print("=" * 80)
    print("[ATRIATRADE-ALPHA] Wallex High-Probability Order Flow Imbalance Trader")
    print("=" * 80)

    fetcher = WallexMarketFetcher(timeout=10)
    adapter = WallexPaperAdapter()
    edge_detector = OrderBookEdgeDetector(min_imbalance_ratio=1.2, min_spread_guard_pct=0.0005)
    circuit_breaker = CircuitBreaker(max_drawdown_pct_halt=0.02, cooldown_seconds=60)

    symbol = "USDTTMN"
    initial_tmn = adapter.get_balance("TMN")
    initial_usdt = adapter.get_balance("USDT")
    print(f"[ACCOUNT] Initial Balances: {initial_tmn:,.2f} TMN | {initial_usdt:,.2f} USDT")

    active_trade = None
    completed_trades = 0
    trade_size_usdt = 50.0

    print("-" * 80)
    for tick in range(1, max_ticks + 1):
        data = fetcher.fetch_orderbook(symbol)
        if not data or not data.get("success"):
            print(f"[TICK {tick:02d}] Fetch timeout/lag. Reconnecting...")
            time.sleep(poll_interval)
            continue

        best_bid = data["best_bid"]
        best_ask = data["best_ask"]
        mid = data["mid_price"]
        spread_pct = data["spread_pct"]

        adapter.set_market_price(symbol, mid)

        cb_ok = circuit_breaker.evaluate_market_conditions(0.0, 0.0)
        if not cb_ok:
            print(f"[TICK {tick:02d}] CIRCUIT BREAKER TRIP - HALTING.")
            break

        approved, reason, metrics = edge_detector.evaluate_entry(data)
        imbalance = metrics.get("imbalance", 0.0)

        log_prefix = f"[TICK {tick:02d}] Mid: {mid:,.1f} | Spread: {spread_pct*100:.3f}% | OFI: {imbalance:+.2f}"

        if active_trade is None:
            if approved:
                maker_entry_price = best_bid
                min_exit_price = maker_entry_price * (1.0 + (adapter.maker_fee * 2) + 0.001)
                order = adapter.create_order(symbol, "BUY", "LIMIT", trade_size_usdt, price=maker_entry_price)
                if order["status"].upper() == "FILLED":
                    active_trade = {
                        "id": order["order_id"],
                        "entry_price": maker_entry_price,
                        "qty": trade_size_usdt,
                        "min_exit_price": min_exit_price,
                        "highest_seen": best_ask
                    }
                    print(f"{log_prefix} -> [BUY-FILLED] Price: {maker_entry_price:,.1f} | Min Exit Req: {min_exit_price:,.1f}")
            else:
                print(f"{log_prefix} -> [RADAR SCAN] {reason}")
        else:
            current_ask = best_ask
            if current_ask > active_trade["highest_seen"]:
                active_trade["highest_seen"] = current_ask

            gross_pnl = (current_ask - active_trade["entry_price"]) * active_trade["qty"]
            total_fees = (active_trade["entry_price"] + current_ask) * active_trade["qty"] * adapter.maker_fee
            net_pnl = gross_pnl - total_fees

            if current_ask >= active_trade["min_exit_price"] and net_pnl > 0:
                order = adapter.create_order(symbol, "SELL", "LIMIT", active_trade["qty"], price=current_ask)
                if order["status"].upper() == "FILLED":
                    pct_profit = (net_pnl / (active_trade["entry_price"] * active_trade["qty"])) * 100.0
                    print(f"{log_prefix} -> [PROFIT-HARVEST] Sold @ {current_ask:,.1f} | Net: +{net_pnl:,.0f} TMN (+{pct_profit:.2f}%)")
                    completed_trades += 1
                    active_trade = None
            else:
                print(f"{log_prefix} -> [PROTECTION-HOLD] Net Unrealized: {net_pnl:+,.0f} TMN | Target: {active_trade['min_exit_price']:,.1f}")

        time.sleep(poll_interval)

    final_tmn = adapter.get_balance("TMN")
    final_usdt = adapter.get_balance("USDT")
    realized_pnl = final_tmn - initial_tmn

    print("=" * 80)
    print(f"[SUMMARY REPORT] Trades: {completed_trades} | Net PnL: {realized_pnl:+,.0f} TMN")
    print(f"Final Balances: {final_tmn:,.2f} TMN | {final_usdt:,.2f} USDT")
    print("=" * 80)

if __name__ == "__main__":
    run_ofi_alpha_trader(max_ticks=25, poll_interval=2.0)
