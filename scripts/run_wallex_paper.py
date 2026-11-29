import os
import sys
import time

# Ensure project root is in sys.path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.adapters.paper_factory import PaperExchangeFactory
from src.core.paper_live_runner import PaperTradingLiveRunner
from src.strategies.sma_cross_strategy import SMACrossStrategy


def main(max_cycles: int = 3, interval_sec: float = 3.0):
    print("=" * 60)
    print("Starting Wallex Paper Forward Runner (Live Market Tick Mode)")
    print(f"Max cycles: {max_cycles} | Interval: {interval_sec}s")
    print("=" * 60)

    adapter = PaperExchangeFactory.create_adapter("wallex", initial_balances={"TMN": 10_000_000, "USDT": 100.0})
    strategy = SMACrossStrategy(fast_period=3, slow_period=5)
    runner = PaperTradingLiveRunner(adapter=adapter, strategy=strategy, symbol="USDTTMN")

    cycles = 0
    try:
        while cycles < max_cycles:
            cycles += 1
            print(f"\n--- Cycle {cycles}/{max_cycles} ---")
            
            orderbook = adapter.get_orderbook("USDTTMN")
            tick = None
            
            if isinstance(orderbook, dict):
                bids = orderbook.get('bids', [])
                asks = orderbook.get('asks', [])
                
                # Extracting price using the key 'price' instead of index 0
                if bids and asks:
                    tick = {
                        "bid": float(bids[0]['price']),
                        "ask": float(asks[0]['price']),
                        "last": float(bids[0]['price'])
                    }
            
            if tick:
                print(f"Market Tick: Bid={tick['bid']} | Ask={tick['ask']} | Last={tick['last']}")
                if hasattr(strategy, "on_tick"):
                    signal = strategy.on_tick(tick)
                    print(f"Strategy Signal: {signal}")
            else:
                print("Failed to fetch tick or empty orderbook structure.")
            time.sleep(interval_sec)
    except KeyboardInterrupt:
        print("\nSession interrupted by user.")
    finally:
        print("\n" + "=" * 60)
        print("Wallex Paper Forward Runner cycle finished successfully.")
        print("=" * 60)


if __name__ == "__main__":
    main()
