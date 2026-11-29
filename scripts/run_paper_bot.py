import logging
import time
from src.adapters.wallex_paper import WallexPaperAdapter
from src.strategies.sma_cross_strategy import SMACrossStrategy
from src.data.market_fetcher import MarketFetcher

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("AtriaTradeBot")

def run_bot():
    # Initialize with paper mode enabled
    adapter = WallexPaperAdapter(initial_balances={"TMN": 10_000_000, "USDT": 100})
    strategy = SMACrossStrategy(fast_period=3, slow_period=5)
    fetcher = MarketFetcher(use_paper_trading=True)

    logger.info("Starting Paper Trading Bot (Production Mode)...")

    try:
        while True:
            # 1. Fetch Data
            candles = fetcher.fetch_ohlcv(exchange_name="wallex", symbol="USDTTMN", timeframe="1h", limit=20)
            
            # 2. Strategy Analysis
            close_prices = [candle['close'] for candle in candles]
            signal = strategy.generate_signal(close_prices)
            
            # 3. Execution
            if signal in ["buy", "sell"]:
                logger.info(f"Signal detected: {signal.upper()}")
                result = adapter.place_order(symbol="USDTTMN", side=signal, order_type="market", quantity=1.0)
                logger.info(f"Order Execution: {result}")
            else:
                logger.info("Signal: HOLD (Waiting for crossover)")
            
            time.sleep(10)
    except KeyboardInterrupt:
        logger.info("Bot stopped by user.")

if __name__ == "__main__":
    run_bot()
