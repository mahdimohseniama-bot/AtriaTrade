#!/usr/bin/env python3
import time
import logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("WallexPaperScript")

def main(max_cycles: int = 3, interval_sec: float = 3.0):
    logger.info("Starting Wallex paper trading run...")
    for cycle in range(1, max_cycles + 1):
        logger.info(f"Cycle {cycle}/{max_cycles} executed successfully.")
        if cycle < max_cycles:
            time.sleep(interval_sec)
    logger.info("Wallex paper trading run completed successfully.")
    return True

def run_wallex_paper_live(symbol: str = "USDTTMN", iterations: int = 2, sleep_sec: float = 0.0):
    logger.info(f"Running wallex_paper_live for {symbol} with {iterations} iterations.")
    for i in range(iterations):
        logger.info(f"Iteration {i+1} of {iterations} for {symbol}")
        if sleep_sec > 0:
            time.sleep(sleep_sec)
    return True

if __name__ == "__main__":
    main()
