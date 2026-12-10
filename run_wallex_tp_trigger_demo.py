import time
import logging
from src.core.wallex_paper_live_runner import WallexPaperLiveRunner

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("TPTriggerDemo")

def main():
    symbol = "USDTTMN"
    runner = WallexPaperLiveRunner(symbol=symbol, trade_amount=1.0, stop_loss_pct=0.015, take_profit_pct=0.02)

    # Simulated tick sequence: Entry -> Slight increase -> Hit TP (+2.5%) -> Post-exit tick
    price_sequence = [
        (300000.0, "BUY"),
        (302000.0, None),
        (307600.0, None),  # +2.53% -> Exceeds 2.0% TP threshold
        (308000.0, None)
    ]

    logger.info("Starting Wallex TP Trigger Verification...")

    for i, (price, signal) in enumerate(price_sequence, 1):
        logger.info(f"Tick {i}: Incoming Price = {price}")
        result = runner.process_tick(current_price=price, signal=signal)
        logger.info(f"Tick {i} Result: {result['action']} | Details: {result}")
        time.sleep(1)

    logger.info("Verification Finished. Final Balances:")
    logger.info(runner.get_balances())

if __name__ == "__main__":
    main()
