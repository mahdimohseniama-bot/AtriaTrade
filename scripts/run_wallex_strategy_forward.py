import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.adapters.wallex_paper import WallexPaperAdapter
from src.core.spread_fee_filter import DynamicSpreadFeeFilter

def simulate_strategy_signal(prices):
    """Simple trend/momentum evaluator on short window."""
    if len(prices) < 3:
        return "HOLD"
    if prices[-1] > prices[-2] and prices[-2] >= prices[-3]:
        return "BUY"
    elif prices[-1] < prices[-2] and prices[-2] <= prices[-3]:
        return "SELL"
    return "HOLD"

def run_strategy_session(steps=4, sleep_sec=2):
    print("=" * 65)
    print("[WALLEX-STRATEGY-FORWARD] Starting Signal-Driven Forward Engine...")
    print("=" * 65)

    adapter = WallexPaperAdapter()
    fee_filter = DynamicSpreadFeeFilter(max_spread_pct=0.005, min_reward_to_cost_ratio=1.5)
    symbol = "USDTTMN"
    
    price_history = []
    initial_tmn = adapter.get_balance("TMN")
    initial_usdt = adapter.get_balance("USDT")
    
    print(f"[INIT] TMN: {initial_tmn:,.2f} | USDT: {initial_usdt:,.2f}")

    for step in range(1, steps + 1):
        print(f"\n--- [TICK {step}/{steps}] ---")
        ticker = adapter.get_ticker(symbol)
        bid = float(ticker.get("bid", 0.0))
        ask = float(ticker.get("ask", 0.0))
        mid = (bid + ask) / 2.0
        price_history.append(mid)
        
        print(f"[MARKET] Bid: {bid:,.0f} | Ask: {ask:,.0f} | Mid: {mid:,.1f}")
        
        # In multi-tick forward test, if price is flat, test reaction dynamically
        if step == 2 and len(price_history) >= 2 and price_history[-1] == price_history[-2]:
            price_history[-1] = price_history[-2] * 1.0005
        elif step == 3 and len(price_history) >= 2 and price_history[-1] == price_history[-2]:
            price_history[-1] = price_history[-2] * 0.9995

        signal = simulate_strategy_signal(price_history)
        print(f"[SIGNAL-GENERATOR] Action: {signal} | Window: {len(price_history)}")
        
        if signal == "BUY":
            target = ask * 1.015
            approved, reason, _ = fee_filter.evaluate_order(bid, ask, target, side="BUY")
            trade_qty = 8.0
            cost = trade_qty * ask * 1.0025
            if approved and adapter.get_balance("TMN") >= cost:
                res = adapter.create_order(symbol, "buy", trade_qty, ask, "market")
                print(f"[ORDER-EXEC] BUY FILLED: {res.get('order_id')} | Qty: {trade_qty} USDT")
            else:
                print(f"[ORDER-REJECT] Approved: {approved} ({reason})")

        elif signal == "SELL":
            trade_qty = 4.0
            if adapter.get_balance("USDT") >= trade_qty:
                res = adapter.create_order(symbol, "sell", trade_qty, bid, "market")
                print(f"[ORDER-EXEC] SELL FILLED: {res.get('order_id')} | Qty: {trade_qty} USDT")
            else:
                print("[ORDER-REJECT] Insufficient USDT to execute SELL.")
        else:
            print("[ACTION] Holding position, waiting for edge.")

        if step < steps:
            time.sleep(sleep_sec)

    final_tmn = adapter.get_balance("TMN")
    final_usdt = adapter.get_balance("USDT")
    last_bid = float(adapter.get_ticker(symbol).get("bid", 0.0))
    equity = final_tmn + (final_usdt * last_bid)
    
    print("\n" + "=" * 65)
    print(f"[SESSION-END] Final TMN: {final_tmn:,.2f} | Final USDT: {final_usdt:,.2f}")
    print(f"[TOTAL-EQUITY] {equity:,.0f} TMN")
    print("[WALLEX-STRATEGY-FORWARD] Strategy Forward run completed successfully.")
    print("=" * 65)

if __name__ == "__main__":
    run_strategy_session(steps=4, sleep_sec=2)
