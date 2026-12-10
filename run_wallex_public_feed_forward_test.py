import time
import logging
import requests
from src.core.wallex_paper_live_runner import WallexPaperLiveRunner

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("WallexPublicLive")

def get_wallex_public_price(symbol="USDTTMN") -> float:
    url = "https://api.wallex.ir/v1/markets"
    try:
        resp = requests.get(url, timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            symbols_data = data.get("result", {}).get("symbols", {})
            if symbol in symbols_data:
                stats = symbols_data[symbol].get("stats", {})
                last_price = stats.get("lastPrice")
                if last_price:
                    return float(last_price)
    except Exception as e:
        logger.warning(f"Public API fetch error ({e}), falling back to orderbook endpoint.")
    
    # Fallback endpoint if markets summary is delayed
    try:
        ob_url = f"https://api.wallex.ir/v1/depth?symbol={symbol}"
        ob_resp = requests.get(ob_url, timeout=5)
        if ob_resp.status_code == 200:
            ob_data = ob_resp.json()
            ask = float(ob_data.get("result", {}).get("ask", [{}])[0].get("price", 0))
            if ask > 0:
                return ask
    except Exception as e:
        logger.error(f"Fallback fetch failed: {e}")

    return 0.0

def main():
    symbol = "USDTTMN"
    runner = WallexPaperLiveRunner(symbol=symbol, trade_amount=1.0, stop_loss_pct=0.01, take_profit_pct=0.015)

    logger.info("Starting Wallex Public Live Feed Forward Test (5 cycles)...")

    for i in range(1, 6):
        price = get_wallex_public_price(symbol)
        if price <= 0:
            logger.warning(f"Cycle {i}: Could not obtain valid live price, retrying...")
            time.sleep(2)
            continue

        logger.info(f"Cycle {i}: Real-Time Wallex {symbol} Price = {price:,.1f} TMN")
        res = runner.process_tick(price)
        logger.info(f"Cycle {i} Process Result: Action={res.get('action')} | Details={res}")
        time.sleep(2)

    logger.info("Forward test completed successfully.")
    logger.info(f"Final Balances: {runner.adapter.get_all_balances()}")

if __name__ == "__main__":
    main()
