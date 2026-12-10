import pytest
from src.core.wallex_position_guard import WallexPositionGuard

def test_position_guard_lifecycle():
    guard = WallexPositionGuard(stop_loss_pct=0.01, take_profit_pct=0.02)
    
    assert guard.can_open_position() is True
    guard.register_entry("USDTTMN", 100000.0, 1.0)
    assert guard.can_open_position() is False

    # Check HOLD
    close, reason, pnl = guard.evaluate_tick(100500.0)
    assert close is False
    assert reason == "HOLD"

    # Check TAKE_PROFIT
    close, reason, pnl = guard.evaluate_tick(102500.0)
    assert close is True
    assert reason == "TAKE_PROFIT"
    assert pnl == pytest.approx(0.025)

    guard.register_exit()
    assert guard.can_open_position() is True

def test_position_guard_stop_loss():
    guard = WallexPositionGuard(stop_loss_pct=0.015, take_profit_pct=0.03)
    guard.register_entry("USDTTMN", 100000.0, 1.0)

    close, reason, pnl = guard.evaluate_tick(98000.0)
    assert close is True
    assert reason == "STOP_LOSS"
    assert pnl == pytest.approx(-0.02)
