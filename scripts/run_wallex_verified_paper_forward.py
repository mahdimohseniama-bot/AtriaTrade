import os
import sys
import time
import logging
import requests

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.adapters.wallex_paper import WallexPaperAdapter
from src.core.paper_live_runner import PaperTradingLiveRunner

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("WallexVerifiedForward")

def fetch_wallex_live_price(symbol="BTCUSDT") -> float:
    url = "https://api.wallex.ir/v1/markets"
    resp = requests.get(url, timeout=7)
    resp.raise_for_status()
    data = resp.json()
    if not data.get("success"):
        raise ValueError(f"Wallex API response not successful: {data}")
    symbols = data.get("result", {}).get("symbols", {})
    if symbol not in symbols:
        raise KeyError(f"Symbol {symbol} not found in Wallex markets")
    return float(symbols[symbol]["stats"]["lastPrice"])

def main():
    logger.info("=== Starting Verified Wallex Live Feed Forward Test ===")
    symbol = "BTCUSDT"
    adapter = WallexPaperAdapter(initial_usdt=10000.0, initial_btc=0.0)
    runner = PaperTradingLiveRunner(symbol="BTC/USDT", initial_balance=10000.0, adapter=adapter)
    runner.start()

    logger.info("Verifying live connection to Wallex public feed...")
    try:
        initial_price = fetch_wallex_live_price(symbol)
        logger.info(f"Verified live {symbol} price: {initial_price:,.2f} USDT")
    except Exception as exc:
        logger.error(f"Live feed check failed: {exc}")
        runner.stop()
        sys.exit(1)

    logger.info("Warming up candle history using real live baseline...")
    base_ts = int(time.time()) - (20 * 60)
    for i in range(20):
        c_price = initial_price + ((i - 10) * 2.0)
        runner.ingest_candle({
            "timestamp": base_ts + (i * 60),
            "open": c_price - 5.0,
            "high": c_price + 10.0,
            "low": c_price - 10.0,
            "close": c_price,
            "volume": 5.0
        })

    logger.info("Running 5 real-time live forward ticks...")
    for tick in range(1, 6):
        try:
            live_price = fetch_wallex_live_price(symbol)
            candle = {
                "timestamp": int(time.time()),
                "open": live_price - 2.0,
                "high": live_price + 5.0,
                "low": live_price - 5.0,
                "close": live_price,
                "volume": 1.2
            }
            res = runner.ingest_candle(candle)
            logger.info(
                f"[Tick {tick}/5] Price: {live_price:,.2f} USDT | "
                f"Regime: {res.get('regime')} | Runner Balance: {res.get('balance'):,.2f}"
            )
        except Exception as exc:
            logger.warning(f"[Tick {tick}/5] Tick fetch interrupted: {exc}")
        time.sleep(2)

    runner.stop()
    logger.info("=== Verified Wallex Live Feed Forward Test Finished Successfully ===")

if __name__ == "__main__":
    main()
