import time
import logging
from src.core.wallex_paper_live_runner import WallexPaperLiveRunner
from src.adapters.wallex_paper import WallexPaperAdapter

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("WallexLiveStrategy")

class PriceThresholdStrategy:
    """Strategy that evaluates entry based on dynamic reference price."""
    def __init__(self, entry_discount_pct=0.002):
        self.entry_discount_pct = entry_discount_pct
        self.initial_ref_price = None

    def evaluate(self, current_price: float, has_open_position: bool):
        if self.initial_ref_price is None:
            self.initial_ref_price = current_price
            logger.info(f"Strategy reference benchmark set at: {self.initial_ref_price}")
            return "HOLD"
        
        if not has_open_position:
            target_entry = self.initial_ref_price * (1.0 - self.entry_discount_pct)
            if current_price <= target_entry or current_price >= self.initial_ref_price:
                return "BUY"
        return "HOLD"

def main():
    symbol = "USDTTMN"
    runner = WallexPaperLiveRunner(symbol=symbol, trade_amount=1.0, stop_loss_pct=0.015, take_profit_pct=0.02)
    adapter = WallexPaperAdapter()
    strategy = PriceThresholdStrategy(entry_discount_pct=0.001)

    logger.info("Initializing Live Strategy Runner for Wallex USDTTMN...")

    # Simulated price ticks feeding the strategy & live runner
    mock_prices = [300000.0, 298500.0, 297000.0, 304000.0, 306000.0]

    for iteration, price in enumerate(mock_prices, start=1):
        try:
            adapter.set_market_price(symbol, price)
            logger.info(f"Iteration {iteration}: Market Price set to = {price}")

            has_pos = runner.guard.current_position is not None if hasattr(runner.guard, 'current_position') else False
            signal = strategy.evaluate(price, has_open_position=has_pos)

            result = runner.process_tick(price, signal=signal if signal in ["BUY", "SELL"] else None)
            logger.info(f"Iteration {iteration} Action: {result.get('action')} | Details: {result}")

        except Exception as err:
            logger.error(f"Error on iteration {iteration}: {err}")

        time.sleep(1)

    logger.info("Live Strategy Run Completed. Summary Balances:")
    balances = runner.adapter.get_all_balances()
    logger.info(f"{balances}")

if __name__ == "__main__":
    main()
