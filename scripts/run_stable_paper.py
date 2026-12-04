import time
import logging
from src.adapters.wallex_paper import WallexPaperAdapter
from src.strategies.sma_cross_strategy import SMACrossStrategy

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger("AtriaTradeStablePaper")

def main():
    logger.info("Initializing AtriaTrade Stable Paper Runner for Wallex...")
    # Using 'tm' for Wallex Toman pairs (BTCTM)
    adapter = WallexPaperAdapter(initial_balances={"tm": 50000000.0, "btc": 0.0})
    strategy = SMACrossStrategy(symbol="BTCTM", short_window=3, long_window=5)
    
    logger.info("Starting simulation tick loop...")
    mock_prices = [3500000000.0, 3510000000.0, 3490000000.0, 3520000000.0, 3550000000.0, 3530000000.0, 3580000000.0]
    
    for i, price in enumerate(mock_prices):
        tick = {"symbol": "BTCTM", "price": float(price), "timestamp": time.time()}
        logger.info(f"Tick {i+1}: Price = {price:,.0f} TM")
        
        # Keep adapter market price updated
        adapter.set_market_price("BTCTM", float(price))
        
        signal = strategy.on_tick(tick)
        if signal and isinstance(signal, dict) and signal.get("action") in ("BUY", "SELL"):
            logger.info(f"Signal generated: {signal['action']} at price {signal['price']:,.0f}")
            order = adapter.place_order(
                symbol=signal["symbol"],
                side=signal["action"].lower(),
                order_type="market",
                amount=0.005,
                price=signal["price"]
            )
            logger.info(f"Order response: status={order.get('status')}")
            if order.get("status") == "success":
                res = order.get("result", {})
                logger.info(f"Order FILLED: side={res.get('side')} qty={res.get('executedQty')} price={res.get('price')}")
            else:
                logger.warning(f"Order failed: {order.get('error')}")
        
        time.sleep(0.4)
        
    logger.info("Stable paper run completed successfully!")
    logger.info(f"Final Balances: {adapter.get_balances()}")

if __name__ == "__main__":
    main()
