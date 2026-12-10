import logging
from src.adapters.paper_factory import PaperExchangeFactory

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("LifecycleGuard")

def run_lifecycle():
    adapter = PaperExchangeFactory.create_adapter("wallex", initial_balances={"tmn": 20_000_000, "usdt": 100.0})
    symbol = "USDTTMN"
    
    entry_price = None
    position_qty = 0.0
    stop_loss_pct = 0.01   # 1% SL
    take_profit_pct = 0.02  # 2% TP

    # Simulate price sequence: Entry -> Dip -> Rally
    simulated_prices = [298730.0, 297000.0, 305000.0]

    for step, current_price in enumerate(simulated_prices, start=1):
        logger.info(f"Tick {step}: Market Price = {current_price}")

        # If no position, open one
        if position_qty == 0.0:
            res = adapter.place_order(symbol=symbol, side="BUY", order_type="MARKET", amount=1.0)
            entry_price = current_price
            position_qty = 1.0
            logger.info(f"Entered Position: 1.0 USDT at {entry_price}")
            continue

        # If position is open, evaluate SL / TP
        pnl_pct = (current_price - entry_price) / entry_price
        logger.info(f"Position Active | Current PnL: {pnl_pct * 100:.2f}%")

        if pnl_pct <= -stop_loss_pct:
            logger.warning(f"Stop Loss Triggered at {current_price}! Closing position...")
            adapter.place_order(symbol=symbol, side="SELL", order_type="MARKET", amount=position_qty)
            position_qty = 0.0
            break
        elif pnl_pct >= take_profit_pct:
            logger.info(f"Take Profit Triggered at {current_price}! Closing position...")
            adapter.place_order(symbol=symbol, side="SELL", order_type="MARKET", amount=position_qty)
            position_qty = 0.0
            break

    logger.info(f"Final Balances: {adapter.get_balances()}")

if __name__ == "__main__":
    run_lifecycle()
