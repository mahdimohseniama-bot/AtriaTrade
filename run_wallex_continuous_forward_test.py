import time
import signal
import sys
import logging
from src.data.wallex_feed import WallexPublicFeed
from src.core.wallex_paper_live_runner import WallexPaperLiveRunner

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("logs/wallex_forward_telemetry.log", mode="a")
    ]
)
logger = logging.getLogger("ContinuousForwardTest")

keep_running = True

def handle_interrupt(sig, frame):
    global keep_running
    logger.info("Termination signal received. Gracefully shutting down...")
    keep_running = False

signal.signal(signal.SIGINT, handle_interrupt)
signal.signal(signal.SIGTERM, handle_interrupt)

def main():
    symbol = "USDTTMN"
    feed = WallexPublicFeed(timeout=5.0)
    runner = WallexPaperLiveRunner(
        symbol=symbol,
        trade_amount=2.0,
        stop_loss_pct=0.01,
        take_profit_pct=0.015
    )

    logger.info(f"=== Starting Continuous Forward-Test on Wallex Paper [{symbol}] ===")
    logger.info("Press Ctrl+C to terminate test at any time.")

    cycle_count = 0
    max_cycles = 10

    while keep_running and cycle_count < max_cycles:
        cycle_count += 1
        price = feed.get_market_price(symbol)
        
        if not price or price <= 0:
            logger.warning(f"Cycle #{cycle_count}: Live feed unavailable, skipping cycle.")
            time.sleep(3)
            continue

        action_result = runner.process_tick(price)
        action = action_result.get("action", "HOLD")

        positions = list(runner.open_positions.values()) if hasattr(runner, "open_positions") else []
        if positions:
            pos = positions[0]
            entry = pos.get("entry_price", price)
            units = pos.get("units", 0.0)
            unrealized_pnl = (price - entry) * units
            unrealized_pct = ((price - entry) / entry) * 100.0
            pos_info = f"ACTIVE | Entry: {entry:,.1f} | Size: {units:.4f} | uPnL: {unrealized_pnl:+,.1f} TMN ({unrealized_pct:+.2f}%)"
        else:
            pos_info = "FLAT (No Open Positions)"

        balances = runner.adapter.get_all_balances()
        usdt_bal = balances.get("usdt", 0.0)
        tmn_bal = balances.get("tmn", balances.get("tm", 0.0))

        logger.info(
            f"[Cycle #{cycle_count:02d}] Ticker: {price:,.1f} TMN | Action: {action:<4} | Position: {pos_info} | Wallet: {usdt_bal:.2f} USDT, {tmn_bal:,.0f} TMN"
        )

        time.sleep(3)

    logger.info("=== Forward-Test Session Finished ===")
    logger.info(f"Total Cycles: {cycle_count}")
    logger.info(f"Ending Balances: {runner.adapter.get_all_balances()}")

if __name__ == "__main__":
    main()
