import pytest
from src.strategies.sma_cross_strategy import SMACrossStrategy
from src.core.wallex_paper_live_runner import WallexPaperLiveRunner

def test_full_strategy_to_paper_execution_cycle():
    symbol = "USDTTMN"
    runner = WallexPaperLiveRunner(
        symbol=symbol,
        trade_amount=10.0,
        stop_loss_pct=0.01,
        take_profit_pct=0.02
    )
    strategy = SMACrossStrategy(symbol=symbol, fast_period=3, slow_period=5)

    initial_tmn = runner.adapter.get_balance("tmn")
    initial_usdt = runner.adapter.get_balance("usdt")

    # Sequence:
    # 5 base ticks, 2 low ticks, then surge to trigger BUY, then strong TP exit tick
    tick_series = [
        300000.0, 300000.0, 300000.0, 300000.0, 300000.0,
        290000.0, 290000.0,
        305000.0,
        312000.0,  # BUY crossover happens here -> ENTRY at 312000.0
        345000.0   # Strong surge to ensure net profit exceeds trading fee overhead
    ]

    actions = []
    for price in tick_series:
        sig = strategy.generate_signal(price)
        res = runner.process_tick(price, signal=sig if sig in ["BUY", "SELL"] else None)
        actions.append((price, sig, res["action"]))

    # Verify that an ENTRY occurred
    entries = [a for a in actions if a[2] == "ENTRY"]
    assert len(entries) >= 1, f"Expected at least one ENTRY, got: {actions}"

    # Verify that an EXIT occurred on TP
    exits = [a for a in actions if a[2] == "EXIT"]
    assert len(exits) >= 1, f"Expected at least one EXIT, got: {actions}"

    # Verify final position guard state is clean
    assert runner.guard.can_open_position() is True

    # Verify balances reflect executed round-trip trades
    final_tmn = runner.adapter.get_balance("tmn")
    final_usdt = runner.adapter.get_balance("usdt")

    assert final_usdt == initial_usdt
    assert final_tmn > initial_tmn, f"Expected net profit in TMN after fees, initial={initial_tmn}, final={final_tmn}"

if __name__ == "__main__":
    test_full_strategy_to_paper_execution_cycle()
    print("ALL_CHECKS_PASSED: End-to-end strategy to paper execution verified.")
