import pytest
from src.core.wallex_paper_live_runner import WallexPaperLiveRunner

def test_wallex_paper_live_runner_tp():
    runner = WallexPaperLiveRunner(symbol="USDTTMN", trade_amount=1.0, stop_loss_pct=0.01, take_profit_pct=0.02)
    
    # Tick 1: BUY signal
    res1 = runner.process_tick(current_price=100000.0, signal="BUY")
    assert res1["action"] == "ENTRY"
    assert runner.guard.can_open_position() is False

    # Tick 2: Ignore repeated buy signal while position is open
    res2 = runner.process_tick(current_price=101000.0, signal="BUY")
    assert res2["action"] == "HOLD"

    # Tick 3: Take Profit trigger
    res3 = runner.process_tick(current_price=102500.0)
    assert res3["action"] == "EXIT"
    assert res3["reason"] == "TAKE_PROFIT"
    assert runner.guard.can_open_position() is True

def test_wallex_paper_live_runner_sl():
    runner = WallexPaperLiveRunner(symbol="USDTTMN", trade_amount=1.0, stop_loss_pct=0.015, take_profit_pct=0.03)
    runner.process_tick(current_price=100000.0, signal="BUY")
    
    # Drop below SL
    res = runner.process_tick(current_price=98000.0)
    assert res["action"] == "EXIT"
    assert res["reason"] == "STOP_LOSS"
    assert runner.guard.can_open_position() is True
