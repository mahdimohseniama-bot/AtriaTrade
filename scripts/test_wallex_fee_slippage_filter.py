import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.adapters.wallex_paper import WallexPaperAdapter
from src.core.spread_fee_filter import DynamicSpreadFeeFilter

def main():
    print("[WALLEX-FEE-FILTER] Testing Spread & Fee filter on live Wallex prices...")
    adapter = WallexPaperAdapter()
    symbol = "USDTTMN"
    ticker = adapter.get_ticker(symbol)
    
    bid = float(ticker.get("bid", 290000.0))
    ask = float(ticker.get("ask", 290500.0))
    spread_pct = ((ask - bid) / bid) * 100.0
    
    print(f"[MARKET] Bid: {bid:,.0f} | Ask: {ask:,.0f} | Spread: {spread_pct:.4f}%")

    # Initialize filter: max allowed spread 0.5%, min reward-to-cost ratio 2.0
    fee_filter = DynamicSpreadFeeFilter(max_spread_pct=0.005, min_reward_to_cost_ratio=2.0)

    # Case A: Strong target exit price (1.2% above ask) -> Should APPROVE
    target_exit_high = ask * 1.012
    approved_a, reason_a, metrics_a = fee_filter.evaluate_order(
        best_bid=bid, best_ask=ask, target_exit_price=target_exit_high, side="BUY"
    )
    print(f"[EVAL-A] High Target Exit -> Approved: {approved_a} | Reason: {reason_a} | Metrics: {metrics_a}")
    assert approved_a is True, "Case A should be approved"

    # Case B: Tiny target exit price (0.1% above ask) failing reward-to-cost ratio -> Should REJECT
    target_exit_low = ask * 1.001
    approved_b, reason_b, metrics_b = fee_filter.evaluate_order(
        best_bid=bid, best_ask=ask, target_exit_price=target_exit_low, side="BUY"
    )
    print(f"[EVAL-B] Low Target Exit -> Approved: {approved_b} | Reason: {reason_b} | Metrics: {metrics_b}")
    assert approved_b is False, "Case B should be rejected due to friction/cost ratio"

    print("\n[WALLEX-FEE-FILTER] Slippage & Fee Gate test PASSED successfully.")

if __name__ == "__main__":
    main()
