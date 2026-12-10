import time
import logging
from src.adapters.paper_factory import PaperExchangeFactory
from src.core.paper_live_runner import PaperLiveRunner

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("ForwardTest")

def main():
    logger.info("Initializing Wallex Paper Forward Test Runner...")
    adapter = PaperExchangeFactory.create_adapter("wallex", initial_balances={"tmn": 20_000_000, "usdt": 100})
    
    symbol = "USDTTMN"
    logger.info(f"Target Symbol: {symbol} | Initial Balances: {adapter.get_balances()}")

    # Simulate 3 forward iterations
    for step in range(1, 4):
        ticker = adapter.get_ticker(symbol)
        price = ticker.get("last", 65000.0)
        logger.info(f"Step {step} | Fetched Ticker Price for {symbol}: {price}")

        # Place a test paper market buy
        order = adapter.place_order(symbol=symbol, side="buy", order_type="market", amount=1.0)
        logger.info(f"Order Execution Result: {order}")
        
        time.sleep(1)

    logger.info(f"Final Balances: {adapter.get_balances()}")
    logger.info("Forward test simulation cycle completed successfully.")

if __name__ == "__main__":
    main()
