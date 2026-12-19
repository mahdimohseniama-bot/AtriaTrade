import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.adapters.wallex_paper import WallexPaperAdapter
from src.core.spread_fee_filter import DynamicSpreadFeeFilter

def main():
    print("[WALLEX-FORWARD] Initializing Wallex Paper Forward Runner...")
    adapter = WallexPaperAdapter()
    symbol = "USDTTMN"
    
    # 1. Check Initial Balances
    tmn_bal = adapter.get_balance("TMN")
    usdt_bal = adapter.get_balance("USDT")
    print(f"[WALLET-BEFORE] TMN: {tmn_bal} | USDT: {usdt_bal}")
    
    # 2. Fetch Live Ticker & Spread
    ticker = adapter.get_ticker(symbol)
    bid = float(ticker.get("bid", 290000.0))
    ask = float(ticker.get("ask", 290500.0))
    print(f"[MARKET] Symbol: {symbol} | Bid: {bid:,.0f} | Ask: {ask:,.0f}")
    
    # 3. Evaluate via SpreadFeeFilter
    fee_filter = DynamicSpreadFeeFilter(max_spread_pct=0.005, min_reward_to_cost_ratio=2.0)
    target_exit = ask * 1.015  # 1.5% target profit move
    approved, reason, metrics = fee_filter.evaluate_order(
        best_bid=bid, best_ask=ask, target_exit_price=target_exit, side="BUY"
    )
    print(f"[FILTER] Order Approved: {approved} | Reason: {reason}")
    
    if approved:
        print("[EXECUTION] Placing paper order on Wallex...")
        order_res = adapter.create_order(
            symbol=symbol,
            side="buy",
            amount=5.0,
            price=ask,
            order_type="market"
        )
        print(f"[ORDER-RESULT] {order_res}")
        assert order_res is not None, "Order execution returned None"
        
        # 4. Check Updated Balances
        tmn_after = adapter.get_balance("TMN")
        usdt_after = adapter.get_balance("USDT")
        print(f"[WALLET-AFTER] TMN: {tmn_after} | USDT: {usdt_after}")
    else:
        print("[EXECUTION] Order skipped due to market friction filter.")

    print("\n[WALLEX-FORWARD] Forward testing step completed successfully.")

if __name__ == "__main__":
    main()
