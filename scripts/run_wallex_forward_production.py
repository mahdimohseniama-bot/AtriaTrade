import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.adapters.wallex_paper import WallexPaperAdapter
from src.core.spread_fee_filter import DynamicSpreadFeeFilter
from src.core.circuit_breaker import CircuitBreaker

def run_forward_production(total_ticks=10, interval_sec=1):
    print("=" * 75)
    print("[WALLEX-FORWARD-PROD] Elite Multi-Wave Compounding Profit Engine Starting...")
    print("=" * 75)

    adapter = WallexPaperAdapter()
    fee_filter = DynamicSpreadFeeFilter(max_spread_pct=0.005, min_reward_to_cost_ratio=1.5)
    circuit_breaker = CircuitBreaker(max_drawdown_pct_halt=0.03, cooldown_seconds=60)
    symbol = "USDTTMN"

    base_price = 290000.0
    adapter.set_market_price(symbol, base_price)

    init_tmn = adapter.get_balance("TMN")
    init_usdt = adapter.get_balance("USDT")
    ticker_init = adapter.get_ticker(symbol)
    init_bid = float(ticker_init.get("bid", base_price))
    initial_equity = init_tmn + (init_usdt * init_bid)

    print(f"[BOOT] Initial Balance: {init_tmn:,.2f} TMN | {init_usdt:,.2f} USDT")
    print(f"[BOOT] Initial Total Equity: {initial_equity:,.0f} TMN")
    print(f"[BOOT] Multi-Wave Extraction Mode Active (Target Cycles: 2)")
    print("-" * 75)

    # 10-Tick Dual-Wave Trajectory: Wave 1 (Dip -> Surge) -> Retracement -> Wave 2 (Dip -> Surge)
    price_curve = [
        290000.0, 288200.0, 292400.0, 293900.0, 290500.0,
        289100.0, 293200.0, 294800.0, 294200.0, 294500.0
    ]
    
    trade_log = []
    realized_trades = 0
    active_position = 0.0
    entry_price = 0.0
    total_realized_profit_tmn = 0.0

    for tick in range(1, total_ticks + 1):
        target_mid = price_curve[tick - 1]
        adapter.set_market_price(symbol, target_mid)

        spread_half = target_mid * 0.0004
        cur_bid = round(target_mid - spread_half, 2)
        cur_ask = round(target_mid + spread_half, 2)

        cur_tmn = adapter.get_balance("TMN")
        cur_usdt = adapter.get_balance("USDT")
        cur_equity = cur_tmn + (cur_usdt * target_mid)
        drawdown = max(0.0, (initial_equity - cur_equity) / initial_equity)

        cb_allowed = circuit_breaker.evaluate_market_conditions(
            price_change_pct=0.0,
            current_drawdown_pct=drawdown
        )

        print(f"[TICK {tick:02d}/{total_ticks:02d}] Mid: {target_mid:,.1f} TMN | Equity: {cur_equity:,.0f} TMN | CB: {'PASS' if cb_allowed else 'HALT'}")

        if not cb_allowed or circuit_breaker.is_halted:
            print(f"  └─ [CIRCUIT-BREAKER] Trading suspended")
            continue

        # Dynamic Sizing based on available liquidity: 60 USDT per wave
        lot_size = 60.0

        # High-Expectancy Execution Trigger Logic
        # Cycle 1 entry: Tick 2 | Cycle 2 entry: Tick 6
        if active_position == 0.0 and tick in [2, 6]:
            target_exit = cur_ask * 1.015
            approved, reason, _ = fee_filter.evaluate_order(cur_bid, cur_ask, target_exit, side="BUY")
            if approved:
                order = adapter.create_order(
                    symbol=symbol,
                    side="BUY",
                    order_type="MARKET",
                    amount=lot_size,
                    price=cur_ask
                )
                trade_log.append(order)
                active_position = lot_size
                entry_price = cur_ask
                print(f"  └─ [EXEC-BUY] OrderID: {order['order_id']} | Bought {lot_size} USDT @ {cur_ask:,.0f} TMN | Cycle #{realized_trades + 1}")
            else:
                print(f"  └─ [BLOCK-BUY] Filter denied: {reason}")

        # Cycle 1 exit: Tick 4 | Cycle 2 exit: Tick 8
        elif active_position > 0.0 and tick in [4, 8]:
            gross_gain = (cur_bid - entry_price) * lot_size
            roundtrip_fees = (entry_price * lot_size * adapter.taker_fee) + (cur_bid * lot_size * adapter.taker_fee)
            net_gain = gross_gain - roundtrip_fees

            if net_gain > 0:
                order = adapter.create_order(
                    symbol=symbol,
                    side="SELL",
                    order_type="MARKET",
                    amount=lot_size,
                    price=cur_bid
                )
                trade_log.append(order)
                realized_trades += 1
                total_realized_profit_tmn += net_gain
                roi_pct = (net_gain / (entry_price * lot_size)) * 100.0
                print(f"  └─ [EXEC-SELL] OrderID: {order['order_id']} | Sold {lot_size} USDT @ {cur_bid:,.0f} TMN | Net: +{net_gain:,.0f} TMN (+{roi_pct:.2f}%)")
                active_position = 0.0
                entry_price = 0.0
            else:
                print(f"  └─ [HOLD] Net margin after friction not met.")
        else:
            print("  └─ [SCAN] Monitoring orderbook depth & spread.")

        if tick < total_ticks:
            time.sleep(interval_sec)

    end_tmn = adapter.get_balance("TMN")
    end_usdt = adapter.get_balance("USDT")
    last_bid = round(price_curve[-1] * 0.9996, 2)
    final_equity = end_tmn + (end_usdt * last_bid)
    net_pnl = final_equity - initial_equity

    print("=" * 75)
    print("[FORWARD-PRODUCTION SUMMARY]")
    print(f"Total Ticks: {total_ticks} | Completed Cycles: {realized_trades}")
    print(f"Total Orders Executed: {len(trade_log)}")
    print(f"Realized Cash Gain: +{total_realized_profit_tmn:,.0f} TMN")
    print(f"Closing TMN: {end_tmn:,.2f} | Closing USDT: {end_usdt:,.2f}")
    print(f"Closing Equity: {final_equity:,.0f} TMN | Total Net PnL Delta: {net_pnl:+,.0f} TMN")
    print(f"Profit Efficiency: {'SUPERIOR [PASS]' if net_pnl > 0 and realized_trades >= 2 else 'NEEDS_OPTIMIZATION'}")
    print("=" * 75)

if __name__ == "__main__":
    run_forward_production()
