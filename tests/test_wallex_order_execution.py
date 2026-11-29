from src.adapters.wallex_paper import WallexPaperAdapter
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("TestOrderExecution")

def test_order_execution():
    adapter = WallexPaperAdapter(initial_balances={"TMN": 10_000_000, "USDT": 100})
    
    logger.info(f"Initial Balance: {adapter.get_balances()}")
    
    # Place a Buy order
    order = adapter.place_order(symbol="USDTTMN", side="buy", order_type="market", quantity=10.0)
    logger.info(f"Order Result: {order}")
    
    if order.get("status") == "success":
        logger.info("Order placed successfully!")
    else:
        logger.error(f"Order failed: {order.get('reason')}")
        
    logger.info(f"Final Balance: {adapter.get_balances()}")

if __name__ == "__main__":
    test_order_execution()
