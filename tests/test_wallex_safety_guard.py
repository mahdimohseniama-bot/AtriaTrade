import pytest
from src.exchange.adapters.wallex_safety_guard import WallexLiveSafetyGuard

def test_safety_guard_approved_order():
    guard = WallexLiveSafetyGuard(max_order_value_toman=1_000_000.0)
    # Order value: 500,000 TM (within 100k - 1M)
    is_valid, msg = guard.validate_order(symbol="BTCTM", side="buy", price=5_000_000_000.0, quantity=0.0001)
    assert is_valid is True
    assert "approved" in msg.lower()

def test_safety_guard_rejects_below_minimum():
    guard = WallexLiveSafetyGuard()
    # Order value: 50,000 TM (below 100,000 TM limit)
    is_valid, msg = guard.validate_order(symbol="BTCTM", side="buy", price=500_000_000.0, quantity=0.0001)
    assert is_valid is False
    assert "below minimum" in msg

def test_safety_guard_rejects_above_maximum():
    guard = WallexLiveSafetyGuard(max_order_value_toman=1_000_000.0)
    # Order value: 2,000,000 TM (exceeds 1M limit)
    is_valid, msg = guard.validate_order(symbol="BTCTM", side="buy", price=2_000_000_000.0, quantity=0.001)
    assert is_valid is False
    assert "exceeds safe micro-capital" in msg

def test_safety_guard_kill_switch_trigger_and_reset():
    guard = WallexLiveSafetyGuard()
    guard.trigger_kill_switch("Test Halt")
    assert guard.kill_switch_enabled is True

    is_valid, msg = guard.validate_order(symbol="BTCTM", side="buy", price=5_000_000_000.0, quantity=0.0001)
    assert is_valid is False
    assert "kill-switch is active" in msg.lower()

    guard.reset_kill_switch()
    assert guard.kill_switch_enabled is False

def test_safety_guard_daily_loss_tripwire():
    guard = WallexLiveSafetyGuard(max_daily_loss_toman=300_000.0)
    guard.record_loss(100_000.0)
    assert guard.kill_switch_enabled is False

    guard.record_loss(250_000.0)  # Total 350k > 300k
    assert guard.kill_switch_enabled is True

    is_valid, msg = guard.validate_order(symbol="BTCTM", side="buy", price=5_000_000_000.0, quantity=0.0001)
    assert is_valid is False
    assert "kill-switch is active" in msg.lower()
