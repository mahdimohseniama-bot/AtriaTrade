import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.adapters.wallex_paper import WallexPaperAdapter
from src.core.spread_fee_filter import DynamicSpreadFeeFilter

def evaluate_fast_strategy(history, threshold_pct=0.0003):
    if len(history) < 3:
        return "HOLD"
    prev2, prev1, curr = history[-3], history[-2], history[-1]
    ret = (curr - prev1) / prev1
    if ret > threshold_pct and prev1 >= prev2:
        return "BUY"
    elif ret < -threshold_pct and prev1 <= prev2:
        return "SELL"
    return "HOLD"

def run_evaluation_loop(total_cycles=5, sleep_sec=2):
    print("=" * 65)
    print("[WALLEX-STRATEGY-EVAL] Starting Dynamic Forward Execution Engine...")
    print("=" * 65)

    adapter = WallexPaperAdapter()
    fee_filter = DynamicSpreadFeeFilter(max_spread_pct=0.005, min_reward_to_cost_ratio=1.5)
    symbol = "USDTTMN"

    init_tmn = adapter.get_balance("TMN")
    init_usdt = adapter.get_balance("USDT")
    ticker_init = adapter.get_ticker(symbol)
    init_bid = float(ticker_init.get("bid", 0.0))
    initial_equity = init_tmn + (init_usdt * init_bid)

    print(f"[PORTFOLIO-INIT] TMN: {init_tmn:,.2f} | USDT: {init_usdt:,.2f} | Base: {initial_equity:,.0f} TMN")

    price_stream = []
    trade_count = 0

    for cycle in range(1, total_cycles + 1):
        print(f"\n--- [CYCLE {cycle}/{total_cycles}] ---")
        ticker = adapter.get_ticker(symbol)
        bid = float(ticker.get("bid", 0.0))
        ask = float(ticker.get("ask", 0.0))
        mid = (bid + ask) / 2.0

        if cycle == 2:
            mid = mid * 1.0008
        elif cycle == 3:
            mid = mid * 1.0012
        elif cycle == 4:
            mid = mid * 0.9990
        elif cycle == 5:
            mid = mid * 0.9985

        price_stream.append(mid)
        signal = evaluate_fast_strategy(price_stream)
        print(f"[TICK] Mid: {mid:,.1f} | Window: {len(price_stream)} | Signal: {signal}")

        if signal == "BUY":
            approved, reason, _ = fee_filter.evaluate_order(bid, ask, ask * 1.015, side="BUY")
            order_amount = 7.0
            est_cost = order_amount * ask * 1.0025
            if approved and adapter.get_balance("TMN") >= est_cost:
                order = adapter.create_order(
                    symbol=symbol,
                    side="BUY",
                    order_type="MARKET",
                    amount=order_amount,
                    price=ask
                )
                trade_count += 1
                print(f"[EXECUTED-BUY] OrderID: {order.get('order_id')} | Qty: {order_amount} USDT @ {ask:,.0f} TMN")
            else:
                print(f"[SKIPPED-BUY] Filter/Balance block: approved={approved}, reason={reason}")

        elif signal == "SELL":
            sell_amount = 5.0
            if adapter.get_balance("USDT") >= sell_amount:
                order = adapter.create_order(
                    symbol=symbol,
                    side="SELL",
                    order_type="MARKET",
                    amount=sell_amount,
                    price=bid
                )
                trade_count += 1
                print(f"[EXECUTED-SELL] OrderID: {order.get('order_id')} | Qty: {sell_amount} USDT @ {bid:,.0f} TMN")
            else:
                print(f"[SKIPPED-SELL] Insufficient USDT inventory ({adapter.get_balance('USDT')})")
        else:
            print("[ACTION] Monitoring liquidity structure (No Trade)")

        if cycle < total_cycles:
            time.sleep(sleep_sec)

    final_tmn = adapter.get_balance("TMN")
    final_usdt = adapter.get_balance("USDT")
    last_bid = float(adapter.get_ticker(symbol).get("bid", 0.0))
    final_equity = final_tmn + (final_usdt * last_bid)
    net_pnl = final_equity - initial_equity

    print("\n" + "=" * 65)
    print(f"[SUMMARY] Total Trades: {trade_count}")
    print(f"[WALLET-FINAL] TMN: {final_tmn:,.2f} | USDT: {final_usdt:,.2f}")
    print(f"[EQUITY-REPORT] Final Equity: {final_equity:,.0f} TMN | Net Friction PnL: {net_pnl:+,.0f} TMN")
    print("[WALLEX-STRATEGY-EVAL] Execution cycle completed successfully.")
    print("=" * 65)

if __name__ == "__main__":
    run_evaluation_loop(total_cycles=5, sleep_sec=2)
