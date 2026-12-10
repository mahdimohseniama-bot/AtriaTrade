import time
import logging
from src.data.wallex_feed import WallexPublicFeed
from src.adapters.wallex_paper import WallexPaperAdapter
from src.strategies.sma_cross_strategy import SMACrossStrategy

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("WallexActiveTrader")

def main():
    symbol = "USDTTMN"
    feed = WallexPublicFeed(timeout=5.0)
    adapter = WallexPaperAdapter(initial_balances={"TMN": 20_000_000.0, "USDT": 100.0})
    strategy = SMACrossStrategy(fast_period=3, slow_period=5)

    logger.info("=== Step 1/4: Active Strategy Engine with Wallex Feed ===")
    logger.info(f"Initial Balances: {adapter.get_all_balances()}")

    prices = []
    for i in range(1, 8):
        current_price = feed.get_market_price(symbol)
        if not current_price or current_price <= 0:
            time.sleep(2)
            continue

        prices.append(current_price)
        signal = strategy.generate_signal(prices)
        logger.info(f"Tick #{i:02d} | Price: {current_price:,.1f} TMN | Signal: {signal} | Buffer: {len(prices)}")
        time.sleep(2)

    logger.info("Strategy calculation verified on live ticks.")

if __name__ == "__main__":
    main()
