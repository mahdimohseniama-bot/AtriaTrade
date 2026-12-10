import time
import logging
from src.core.wallex_paper_live_runner import WallexPaperLiveRunner

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("SLTriggerDemo")

def main():
    symbol = "USDTTMN"
    runner = WallexPaperLiveRunner(symbol=symbol, trade_amount=1.0, stop_loss_pct=0.015, take_profit_pct=0.02)

    # Simulated tick sequence: Entry -> Minor drop -> Breaches SL (-1.8%) -> Flat post-exit
    price_sequence = [
        (300000.0, "BUY"),
        (298000.0, None),  # -0.66% -> Hold
        (294500.0, None),  # -1.83% -> Drops past 1.5% SL threshold
        (294000.0, None)   # Post exit tick
    ]

    logger.info("Starting Wallex Stop Loss Trigger Verification...")

    for i, (price, signal) in enumerate(price_sequence, 1):
        logger.info(f"Tick {i}: Incoming Price = {price}")
        result = runner.process_tick(current_price=price, signal=signal)
        logger.info(f"Tick {i} Result: {result['action']} | Details: {result}")
        time.sleep(1)

    logger.info("SL Verification Finished. Final Balances:")
    logger.info(runner.get_balances())

if __name__ == "__main__":
    main()
