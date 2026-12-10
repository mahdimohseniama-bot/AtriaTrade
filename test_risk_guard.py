import logging
from src.adapters.paper_factory import PaperExchangeFactory

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("RiskGuardTest")

def run_test():
    adapter = PaperExchangeFactory.create_adapter("wallex", initial_balances={"tmn": 20_000_000, "usdt": 100.0})
    symbol = "USDTTMN"
    
    logger.info("Checking position status before trading...")
    active_position = False

    for step in range(1, 4):
        if active_position:
            logger.warning(f"Step {step}: Position already active! Skipping new BUY order.")
            continue
            
        logger.info(f"Step {step}: No active position. Executing BUY order...")
        res = adapter.place_order(symbol=symbol, side="BUY", order_type="MARKET", amount=1.0)
        logger.info(f"Order Result: {res.get('status')}")
        active_position = True

if __name__ == "__main__":
    run_test()
