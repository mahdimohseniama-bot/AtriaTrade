import time
import logging
from src.adapters.paper_factory import PaperExchangeFactory

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("StrategyForward")

def evaluate_and_trade():
    adapter = PaperExchangeFactory.create_adapter("wallex", initial_balances={"tmn": 25_000_000, "usdt": 150.0})
    symbol = "USDTTMN"
    
    logger.info("Starting Strategy-Driven Forward Test Loop...")
    logger.info(f"Initial Balances: {adapter.get_balances()}")

    for iteration in range(1, 6):
        ob = adapter.get_orderbook(symbol)
        bids = ob.get("bids", [])
        asks = ob.get("asks", [])
        
        if not bids or not asks:
            logger.warning("Empty orderbook received, skipping iteration.")
            time.sleep(1)
            continue
            
        best_bid = float(bids[0]["price"])
        best_ask = float(asks[0]["price"])
        spread_bps = ((best_ask - best_bid) / best_bid) * 10000.0
        
        logger.info(f"Iter {iteration} | Best Bid: {best_bid} | Best Ask: {best_ask} | Spread (bps): {spread_bps:.2f}")

        # Basic signal logic: If spread is tight and liquidity is healthy, execute micro paper trade
        if spread_bps < 15.0:
            logger.info("Market condition favorable: Spread tight. Executing 2.0 USDT BUY...")
            res = adapter.place_order(symbol=symbol, side="BUY", order_type="MARKET", amount=2.0)
            logger.info(f"Filled Order: ID={res.get('order_id')} Price={res.get('price')} Fee={res.get('fee')}")
        else:
            logger.info("Spread too wide. Standing by without trade.")

        time.sleep(1)

    logger.info(f"Loop Completed. Final Portfolio: {adapter.get_balances()}")

if __name__ == "__main__":
    evaluate_and_trade()
