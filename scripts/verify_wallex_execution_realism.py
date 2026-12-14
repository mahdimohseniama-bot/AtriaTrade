import sys
from pathlib import Path

# Add project root to sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import logging
from src.core.execution_realism import ExecutionRealismModel
from src.adapters.wallex_paper import WallexPaperAdapter

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("ExecutionVerifier")

def main():
    logger.info("=== Starting Wallex Paper & Execution Realism Verification ===")
    
    # 1. Initialize Wallex paper adapter
    exchange = WallexPaperAdapter()
    
    symbol = "BTCTM"
    depth = exchange.get_order_book(symbol)
    
    if not depth or not depth.get("bids") or not depth.get("asks"):
        logger.error("Failed to fetch order book from Wallex adapter.")
        return
        
    # WallexPaperAdapter returns bids/asks as list of dicts: {'price': float, 'quantity': float}
    best_bid = depth["bids"][0]["price"]
    best_ask = depth["asks"][0]["price"]
    spread = best_ask - best_bid
    spread_pct = (spread / best_ask) * 100
    
    logger.info(f"Order Book Depth - Best Bid: {best_bid:,.2f} | Best Ask: {best_ask:,.2f} | Spread: {spread:,.2f} ({spread_pct:.3f}%)")
    
    logger.info("--- Testing ExecutionRealismModel with apply_realism ---")
    realism = ExecutionRealismModel()
    
    order_qty = 0.001
    
    # Test BUY execution realism
    buy_res = realism.apply_realism(
        price=best_ask,
        quantity=order_qty,
        side="BUY",
        is_maker=False
    )
    
    logger.info(f"BUY Execution -> Requested: {best_ask:,.2f} | Executed: {buy_res.executed_price:,.2f} | Slippage Cost: {buy_res.slippage_cost:,.2f} | Fee: {buy_res.fee_amount:,.4f} | Net Value: {buy_res.net_value:,.2f}")

    # Test SELL execution realism
    sell_res = realism.apply_realism(
        price=best_bid,
        quantity=order_qty,
        side="SELL",
        is_maker=False
    )
    
    logger.info(f"SELL Execution -> Requested: {best_bid:,.2f} | Executed: {sell_res.executed_price:,.2f} | Slippage Cost: {sell_res.slippage_cost:,.2f} | Fee: {sell_res.fee_amount:,.4f} | Net Value: {sell_res.net_value:,.2f}")
    
    logger.info("=== Wallex Execution Realism Verification Completed Successfully ===")

if __name__ == "__main__":
    main()
