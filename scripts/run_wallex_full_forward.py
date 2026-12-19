import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.adapters.wallex_paper import WallexPaperAdapter
from src.core.spread_fee_filter import DynamicSpreadFeeFilter

def run_forward():
    print("=" * 65)
    print("[WALLEX-FORWARD] Launching Live Two-Way Paper Forward Loop...")
    print("=" * 65)
    
    adapter = WallexPaperAdapter()
    fee_filter = DynamicSpreadFeeFilter(max_spread_pct=0.005, min_reward_to_cost_ratio=1.5)
    symbol = "USDTTMN"
    
    initial_tmn = adapter.get_balance("TMN")
    initial_usdt = adapter.get_balance("USDT")
    ticker_init = adapter.get_ticker(symbol)
    init_bid = float(ticker_init.get("bid", 0.0))
    initial_equity = initial_tmn + (initial_usdt * init_bid)
    
    print(f"[INITIAL-STATE] TMN: {initial_tmn:,.2f} | USDT: {initial_usdt:,.2f} | Base Equity: {initial_equity:,.0f} TMN")
    
    # Cycle 1: Buy USDT with TMN
    print("\n--- [STEP 1: BUY EXECUTION] ---")
    ticker = adapter.get_ticker(symbol)
    bid, ask = float(ticker.get("bid", 0.0)), float(ticker.get("ask", 0.0))
    print(f"[MARKET] Bid: {bid:,.0f} | Ask: {ask:,.0f} | Spread: {((ask-bid)/ask)*100:.3f}%")
    
    approved, reason, _ = fee_filter.evaluate_order(best_bid=bid, best_ask=ask, target_exit_price=ask*1.01, side="BUY")
    print(f"[FILTER-BUY] Approved: {approved} ({reason})")
    
    buy_amount = 10.0
    fee_rate = 0.0025  # Wallex fee approx 0.25%
    total_cost = (buy_amount * ask) * (1.0 + fee_rate)
    
    if approved and adapter.get_balance("TMN") >= total_cost:
        order_buy = adapter.create_order(symbol=symbol, side="buy", amount=buy_amount, price=ask, order_type="market")
        print(f"[BUY-ORDER] ID: {order_buy.get('order_id')} | Qty: {buy_amount} USDT | Price: {ask:,.0f}")
    else:
        print("[BUY-SKIPPED] Insufficient balance or filter rejected.")
        
    time.sleep(2)
    
    # Cycle 2: Sell USDT back to TMN
    print("\n--- [STEP 2: SELL EXECUTION] ---")
    ticker = adapter.get_ticker(symbol)
    bid, ask = float(ticker.get("bid", 0.0)), float(ticker.get("ask", 0.0))
    print(f"[MARKET] Bid: {bid:,.0f} | Ask: {ask:,.0f}")
    
    current_usdt = adapter.get_balance("USDT")
    sell_amount = 5.0
    
    if current_usdt >= sell_amount:
        order_sell = adapter.create_order(symbol=symbol, side="sell", amount=sell_amount, price=bid, order_type="market")
        print(f"[SELL-ORDER] ID: {order_sell.get('order_id')} | Qty: {sell_amount} USDT | Price: {bid:,.0f}")
    else:
        print("[SELL-SKIPPED] Insufficient USDT to sell.")
        
    # Cycle 3: Mark-to-Market Portfolio Valuation
    final_tmn = adapter.get_balance("TMN")
    final_usdt = adapter.get_balance("USDT")
    final_equity = final_tmn + (final_usdt * bid)
    pnl = final_equity - initial_equity
    pnl_pct = (pnl / initial_equity) * 100
    
    print("\n" + "=" * 65)
    print(f"[FINAL-WALLET] TMN: {final_tmn:,.2f} | USDT: {final_usdt:,.2f}")
    print(f"[PORTFOLIO-MTM] Current Equity: {final_equity:,.0f} TMN | Friction PnL: {pnl:+,.0f} TMN ({pnl_pct:+.4f}%)")
    print("[WALLEX-FORWARD] Two-Way Forward cycle completed successfully.")
    print("=" * 65)

if __name__ == "__main__":
    run_forward()
