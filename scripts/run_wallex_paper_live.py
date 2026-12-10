import sys
import os
import time
import logging

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.core.wallex_paper_live_runner import WallexPaperLiveRunner
from src.strategies.sma_cross_strategy import SMACrossStrategy

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("WallexPaperRunner")

def run_forward_paper_simulation():
    symbol = "USDTTMN"
    runner = WallexPaperLiveRunner(
        symbol=symbol,
        trade_amount=10.0,
        stop_loss_pct=0.015,
        take_profit_pct=0.02,
        initial_balances={"tmn": 25_000_000.0, "usdt": 100.0}
    )
    strategy = SMACrossStrategy(symbol=symbol, fast_period=3, slow_period=5)

    # Simulated realistic tick stream (market warming -> entry trigger -> profit realization)
    simulated_ticks = [
        310000.0, 310500.0, 310200.0, 309800.0, 310000.0,  # Warm up slow SMA
        308500.0, 308000.0,                                  # Dip
        311500.0, 313000.0,                                  # Bullish crossover -> triggers BUY
        315000.0, 317500.0, 321000.0                        # Take profit hit (>2%)
    ]

    print("=== STARTING WALLEX PAPER FORWARD CYCLE ===")
    start_tmn = runner.adapter.get_balance("tmn")
    start_usdt = runner.adapter.get_balance("usdt")
    print(f"Initial Balances | TMN: {start_tmn:,.2f} | USDT: {start_usdt:,.2f}")

    for idx, price in enumerate(simulated_ticks, 1):
        sig = strategy.generate_signal(price)
        res = runner.process_tick(price, signal=sig if sig in ["BUY", "SELL"] else None)
        print(f"Tick {idx:02d} | Price: {price:,.0f} | Signal: {sig or 'NONE'} | Action: {res['action']}")

    end_tmn = runner.adapter.get_balance("tmn")
    end_usdt = runner.adapter.get_balance("usdt")
    net_pnl = end_tmn - start_tmn

    print("\n=== WALLEX FORWARD TEST COMPLETED ===")
    print(f"Final Balances   | TMN: {end_tmn:,.2f} | USDT: {end_usdt:,.2f}")
    print(f"Net TMN PnL      | {net_pnl:+,.2f} TMN")
    assert net_pnl > 0, "Strategy should have closed with net profit"
    print("STATUS: FORWARD_PAPER_SIMULATION_SUCCESS")

if __name__ == "__main__":
    run_forward_paper_simulation()
