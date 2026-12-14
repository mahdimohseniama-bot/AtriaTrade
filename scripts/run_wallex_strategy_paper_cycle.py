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
logger = logging.getLogger("WallexStrategyCycle")

def fetch_wallex_orderbook(symbol="BTCUSDT"):
    url = f"https://api.wallex.ir/v1/depth?symbol={symbol}"
    resp = requests.get(url, timeout=7)
    resp.raise_for_status()
    data = resp.json()
    if not data.get("success"):
        raise ValueError(f"Failed to fetch orderbook: {data}")
    result = data.get("result", {})
    bids = result.get("bid", result.get("bids", []))
    asks = result.get("ask", result.get("asks", []))
    if not bids or not asks:
        raise ValueError("Empty orderbook returned from Wallex")
    best_bid = float(bids[0]["price"])
    best_ask = float(asks[0]["price"])
    return best_bid, best_ask

class SimpleMomentumStrategy:
    """Evaluates short-term live price momentum for test execution."""
    def __init__(self):
        self.last_price = None

    def evaluate(self, current_price: float) -> str:
        if self.last_price is None:
            self.last_price = current_price
            return "HOLD"
        delta = current_price - self.last_price
        self.last_price = current_price
        if delta > 0.05:
            return "BUY"
        elif delta < -0.05:
            return "SELL"
        return "HOLD"

def main():
    logger.info("=== Starting Automated Live Strategy & Realistic Execution Cycle ===")
    symbol = "BTC/USDT"
    market_sym = "BTCUSDT"

    adapter = WallexPaperAdapter(initial_usdt=5000.0, initial_btc=0.0)
    runner = PaperTradingLiveRunner(symbol=symbol, initial_balance=5000.0, adapter=adapter)
    runner.start()

    strategy = SimpleMomentumStrategy()

    logger.info("Testing live orderbook depth retrieval...")
    try:
        best_bid, best_ask = fetch_wallex_orderbook(market_sym)
        spread = best_ask - best_bid
        logger.info(f"Wallex BTCUSDT Best Bid: {best_bid:,.2f} | Best Ask: {best_ask:,.2f} | Spread: {spread:,.2f} USDT")
    except Exception as exc:
        logger.error(f"Orderbook retrieval error: {exc}")
        runner.stop()
        sys.exit(1)

    logger.info("Running 6 live automated evaluation cycles (Interval: 3s)...")
    for cycle in range(1, 7):
        try:
            best_bid, best_ask = fetch_wallex_orderbook(market_sym)
            mid_price = (best_bid + best_ask) / 2.0
            now_ts = int(time.time())

            candle = {
                "timestamp": now_ts,
                "open": mid_price - 1.0,
                "high": best_ask,
                "low": best_bid,
                "close": mid_price,
                "volume": 1.0
            }
            res = runner.ingest_candle(candle)
            action = strategy.evaluate(mid_price)
            logger.info(f"[Cycle {cycle}/6] Mid Price: {mid_price:,.2f} | Action: {action} | Regime: {res.get('regime')}")

            if action == "BUY" and not runner.open_positions:
                sig = {"side": "BUY", "size_pct": 0.05}
                exec_res = runner.process_signal(sig, candle)
                logger.info(f"Executed Realistic BUY: {exec_res}")
            elif action == "SELL" and runner.open_positions:
                sig = {"side": "SELL"}
                exec_res = runner.process_signal(sig, candle)
                logger.info(f"Executed Realistic SELL: {exec_res}")

        except Exception as exc:
            logger.warning(f"[Cycle {cycle}/6] Cycle error: {exc}")

        time.sleep(3)

    logger.info(f"Final Balance: {runner.balance:,.2f} USDT | Open Positions: {len(runner.open_positions)}")
    runner.stop()
    logger.info("=== Strategy Execution Cycle Finished Successfully ===")

if __name__ == "__main__":
    main()
