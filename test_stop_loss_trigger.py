import logging
from src.adapters.paper_factory import PaperExchangeFactory

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("StopLossGuard")

def run_sl_test():
    adapter = PaperExchangeFactory.create_adapter("wallex", initial_balances={"tmn": 20_000_000, "usdt": 100.0})
    symbol = "USDTTMN"
    
    entry_price = None
    position_qty = 0.0
    stop_loss_pct = 0.015   # 1.5% SL

    # Simulate price drop to trigger Stop Loss
    simulated_prices = [300000.0, 298000.0, 294000.0]

    for step, current_price in enumerate(simulated_prices, start=1):
        logger.info(f"Tick {step}: Market Price = {current_price}")

        if position_qty == 0.0:
            adapter.place_order(symbol=symbol, side="BUY", order_type="MARKET", amount=1.0)
            entry_price = current_price
            position_qty = 1.0
            logger.info(f"Position Entered: 1.0 USDT at {entry_price}")
            continue

        pnl_pct = (current_price - entry_price) / entry_price
        logger.info(f"Position Active | Current PnL: {pnl_pct * 100:.2f}%")

        if pnl_pct <= -stop_loss_pct:
            logger.warning(f"Stop Loss Breached ({pnl_pct * 100:.2f}%) at {current_price}! Liquidating position...")
            adapter.place_order(symbol=symbol, side="SELL", order_type="MARKET", amount=position_qty)
            position_qty = 0.0
            break

    logger.info(f"Final Balances: {adapter.get_balances()}")

if __name__ == "__main__":
    run_sl_test()
