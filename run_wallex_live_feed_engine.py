import time
import logging
from src.data.wallex_feed import WallexPublicFeed
from src.core.wallex_paper_live_runner import WallexPaperLiveRunner

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("WallexLiveIntegratedEngine")

def main():
    symbol = "USDTTMN"
    feed = WallexPublicFeed(timeout=5.0)
    runner = WallexPaperLiveRunner(
        symbol=symbol,
        trade_amount=1.0,
        stop_loss_pct=0.01,
        take_profit_pct=0.015
    )

    logger.info(f"Starting Integrated Live Engine for {symbol} using WallexPublicFeed...")

    for cycle in range(1, 6):
        price = feed.get_market_price(symbol)
        if not price or price <= 0:
            logger.warning(f"Cycle {cycle}: Price unavailable, waiting...")
            time.sleep(2)
            continue

        result = runner.process_tick(price)
        pos_list = list(runner.open_positions.values()) if hasattr(runner, 'open_positions') else []
        pos_status = f"IN_POSITION (entry={pos_list[0].get('entry_price')})" if pos_list else "FLAT"

        logger.info(
            f"Cycle {cycle} | Live Price: {price:,.1f} TMN | Action: {result.get('action')} | Position: {pos_status}"
        )
        time.sleep(2)

    logger.info("Integrated Live Engine 5-cycle run completed successfully.")
    logger.info(f"Final Balances: {runner.adapter.get_all_balances()}")

if __name__ == "__main__":
    main()
