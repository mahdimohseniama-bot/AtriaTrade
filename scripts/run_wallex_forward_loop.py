import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.adapters.wallex_paper import WallexPaperAdapter
from src.core.spread_fee_filter import DynamicSpreadFeeFilter

def run_forward_session(iterations=3, interval_sec=2):
    print("=" * 60)
    print("[WALLEX-FORWARD-SESSION] Starting Multi-Cycle Paper Loop...")
    print("=" * 60)
    
    adapter = WallexPaperAdapter()
    fee_filter = DynamicSpreadFeeFilter(max_spread_pct=0.005, min_reward_to_cost_ratio=2.0)
    symbol = "USDTTMN"
    
    for cycle in range(1, iterations + 1):
        print(f"\n--- [CYCLE {cycle}/{iterations}] ---")
        
        # 1. Fetch current status
        tmn = adapter.get_balance("TMN")
        usdt = adapter.get_balance("USDT")
        print(f"[WALLET] TMN: {tmn:,.2f} | USDT: {usdt:,.2f}")
        
        # 2. Get Live Ticker
        ticker = adapter.get_ticker(symbol)
        bid = float(ticker.get("bid", 0.0))
        ask = float(ticker.get("ask", 0.0))
        spread_pct = ((ask - bid) / ask) * 100 if ask > 0 else 0
        print(f"[TICKER] {symbol} -> Bid: {bid:,.0f} | Ask: {ask:,.0f} | Spread: {spread_pct:.3f}%")
        
        # 3. Decision & Friction Evaluation
        target_exit = ask * 1.012  # 1.2% target
        approved, reason, _ = fee_filter.evaluate_order(
            best_bid=bid, best_ask=ask, target_exit_price=target_exit, side="BUY"
        )
        print(f"[EVALUATION] Approved: {approved} ({reason})")
        
        # 4. Execute Simulation Trade if approved
        if approved:
            trade_amount = 5.0
            est_cost = trade_amount * ask
            if tmn >= est_cost:
                order = adapter.create_order(
                    symbol=symbol,
                    side="buy",
                    amount=trade_amount,
                    price=ask,
                    order_type="market"
                )
                print(f"[ORDER-FILLED] ID: {order.get('order_id')} | Price: {order.get('price'):,.0f} | Fee: {order.get('fee'):,.2f} TMN")
            else:
                print("[WARNING] Insufficient TMN balance for execution.")
        
        if cycle < iterations:
            time.sleep(interval_sec)

    # Final Summary
    final_tmn = adapter.get_balance("TMN")
    final_usdt = adapter.get_balance("USDT")
    print("\n" + "=" * 60)
    print(f"[SESSION-SUMMARY] Final TMN: {final_tmn:,.2f} | Final USDT: {final_usdt:,.2f}")
    print("[WALLEX-FORWARD-SESSION] Multi-Cycle Paper Loop completed successfully.")
    print("=" * 60)

if __name__ == "__main__":
    run_forward_session(iterations=3, interval_sec=2)
