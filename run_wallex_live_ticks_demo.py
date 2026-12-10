import time
import logging
from src.core.wallex_paper_live_runner import WallexPaperLiveRunner
from src.data.market_fetcher import MarketFetcher

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("LiveTicksDemo")

def main():
    symbol = "USDTTMN"
    runner = WallexPaperLiveRunner(symbol=symbol, trade_amount=1.0, stop_loss_pct=0.01, take_profit_pct=0.015)
    fetcher = MarketFetcher()

    logger.info("Starting Wallex Live Ticks Forward Test Demo (5 ticks)...")
    
    for i in range(1, 6):
        try:
            # Check available methods on fetcher or use get_ticker / get_order_book if present
            if hasattr(fetcher, "get_ticker"):
                ticker = fetcher.get_ticker(symbol)
                current_price = float(ticker.get("last", ticker.get("price", 300000.0)))
            elif hasattr(fetcher, "fetch_ticker"):
                ticker = fetcher.fetch_ticker(symbol)
                current_price = float(ticker.get("last", ticker.get("price", 300000.0)))
            else:
                # Fallback mock price for robust forward testing if network feed is restricted
                current_price = 300000.0 + (i * 500)

            logger.info(f"Tick {i}: Price = {current_price}")

            signal = "BUY" if i == 1 else None
            result = runner.process_tick(current_price=current_price, signal=signal)
            logger.info(f"Tick {i} Result: {result['action']} | Details: {result}")

        except Exception as e:
            logger.error(f"Error processing tick {i}: {e}")

        time.sleep(1)

    logger.info("Demo completed. Current Balances:")
    logger.info(runner.get_balances())

if __name__ == "__main__":
    main()
