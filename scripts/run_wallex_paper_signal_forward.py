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
logger = logging.getLogger("WallexSignalForward")

def fetch_wallex_price(symbol="BTCUSDT") -> float:
    url = "https://api.wallex.ir/v1/markets"
    resp = requests.get(url, timeout=7)
    resp.raise_for_status()
    data = resp.json()
    if not data.get("success"):
        raise ValueError(f"Wallex API response unsuccessful: {data}")
    symbols = data.get("result", {}).get("symbols", {})
    if symbol not in symbols:
        raise KeyError(f"Symbol {symbol} not in market response")
    return float(symbols[symbol]["stats"]["lastPrice"])

def main():
    logger.info("=== Starting Wallex Live Paper Trading Signal & Execution Cycle ===")
    symbol = "BTC/USDT"
    market_sym = "BTCUSDT"

    # Initialize paper adapter with 5,000 USDT
    adapter = WallexPaperAdapter(initial_usdt=5000.0, initial_btc=0.0)
    runner = PaperTradingLiveRunner(
        symbol=symbol,
        initial_balance=5000.0,
        adapter=adapter
    )
    runner.start()

    logger.info(f"Initial Paper Balance: USDT={adapter.get_balance('usdt')}, BTC={adapter.get_balance('btc')}")

    # Fetch live price
    try:
        current_price = fetch_wallex_price(market_sym)
        logger.info(f"Initial live price from Wallex: {current_price:,.2f} USDT")
    except Exception as exc:
        logger.error(f"Cannot initialize price feed: {exc}")
        runner.stop()
        sys.exit(1)

    # Warm up regime history with 25 candles
    now_ts = int(time.time())
    for i in range(25):
        sim_price = current_price + (i * 1.5)
        runner.ingest_candle({
            "timestamp": now_ts - ((25 - i) * 60),
            "open": sim_price - 3.0,
            "high": sim_price + 6.0,
            "low": sim_price - 6.0,
            "close": sim_price,
            "volume": 2.5
        })

    # Ingest current live candle
    live_candle = {
        "timestamp": int(time.time()),
        "open": current_price - 2.0,
        "high": current_price + 4.0,
        "low": current_price - 4.0,
        "close": current_price,
        "volume": 3.0
    }
    ingest_res = runner.ingest_candle(live_candle)
    logger.info(f"Market Regime Detected: {ingest_res.get('regime')}")

    # 1. Test simulated BUY Signal (Allocating 10% of balance)
    logger.info("--- Testing Virtual BUY Order Execution ---")
    buy_signal = {"side": "BUY", "size_pct": 0.10}
    buy_res = runner.process_signal(buy_signal, live_candle)
    logger.info(f"BUY Execution Result: {buy_res}")

    time.sleep(2)

    # 2. Re-fetch live price for simulated exit
    latest_price = fetch_wallex_price(market_sym)
    logger.info(f"Re-fetched live price for SELL test: {latest_price:,.2f} USDT")

    exit_candle = {
        "timestamp": int(time.time()),
        "open": latest_price - 1.0,
        "high": latest_price + 3.0,
        "low": latest_price - 3.0,
        "close": latest_price,
        "volume": 1.5
    }

    # 3. Test simulated SELL Signal
    logger.info("--- Testing Virtual SELL Order & PnL Settlement ---")
    sell_signal = {"side": "SELL"}
    sell_res = runner.process_signal(sell_signal, exit_candle)
    logger.info(f"SELL Execution Result: {sell_res}")

    logger.info(f"Final Runner Cash Balance: {runner.balance:,.2f} USDT")
    logger.info(f"Total Completed Trades in Session: {len(runner.trade_history)}")

    runner.stop()
    logger.info("=== Wallex Live Paper Trading Signal Test Completed Successfully ===")

if __name__ == "__main__":
    main()
