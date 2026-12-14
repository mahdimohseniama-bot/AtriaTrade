import pytest
from unittest.mock import MagicMock
from src.core.wallex_live_runner import WallexLiveRunner

@pytest.fixture
def mock_client():
    client = MagicMock()
    client.normalize_symbol.side_effect = lambda s: "btctmn" if "BTC" in s.upper() else s.lower()
    return client

def test_runner_market_snapshot_success(mock_client):
    mock_client.get_order_book.return_value = {
        "success": True,
        "result": {
            "bid": [{"price": "6500000000", "quantity": "0.05"}],
            "ask": [{"price": "6520000000", "quantity": "0.05"}]
        }
    }
    runner = WallexLiveRunner(client=mock_client, symbol="BTCTM")
    snap = runner.get_latest_market_snapshot()

    assert snap["valid"] is True
    assert snap["best_bid"] == 6500000000.0
    assert snap["best_ask"] == 6520000000.0
    assert snap["spread_pct"] > 0

def test_runner_market_snapshot_failure(mock_client):
    mock_client.get_order_book.return_value = {"success": False, "error": "timeout"}
    runner = WallexLiveRunner(client=mock_client, symbol="BTCTM")
    snap = runner.get_latest_market_snapshot()
    assert snap["valid"] is False

def test_runner_evaluate_spread_safety(mock_client):
    runner = WallexLiveRunner(client=mock_client, symbol="BTCTM", max_spread_pct=0.5)
    
    # Safe spread
    safe_snap = {"valid": True, "spread_pct": 0.25}
    assert runner.evaluate_spread_safety(safe_snap) is True

    # Wide spread
    wide_snap = {"valid": True, "spread_pct": 0.85}
    assert runner.evaluate_spread_safety(wide_snap) is False

def test_runner_execute_cycle_and_loss_limit(mock_client):
    mock_client.get_order_book.return_value = {
        "success": True,
        "result": {
            "bid": [{"price": "6500000000", "quantity": "0.05"}],
            "ask": [{"price": "6510000000", "quantity": "0.05"}]
        }
    }
    runner = WallexLiveRunner(client=mock_client, symbol="BTCTM", max_daily_loss_toman=100_000.0)
    cycle_res = runner.execute_live_cycle(dry_run=True)
    assert cycle_res["status"] == "ready"

    # Tripwire triggered
    runner.daily_realized_loss = 150_000.0
    trip_res = runner.execute_live_cycle(dry_run=True)
    assert trip_res["status"] == "halted"
    assert trip_res["reason"] == "daily_loss_limit_reached"

def test_runner_run_loop_bounded(mock_client):
    mock_client.get_order_book.return_value = {
        "success": True,
        "result": {
            "bid": [{"price": "6500000000", "quantity": "0.05"}],
            "ask": [{"price": "6510000000", "quantity": "0.05"}]
        }
    }
    runner = WallexLiveRunner(client=mock_client, symbol="BTCTM", interval_seconds=0)
    runner.run_loop(iterations=3, dry_run=True)
    assert runner.running is False

def test_runner_simulated_buy_and_sell_cycle(mock_client):
    mock_strat = MagicMock()
    runner = WallexLiveRunner(client=mock_client, symbol="BTCTM", strategy=mock_strat, max_order_toman=500_000.0)
    
    # 1. Simulate BUY signal
    mock_strat.evaluate_signal.return_value = "BUY"
    mock_client.get_order_book.return_value = {
        "success": True,
        "result": {
            "bid": [{"price": "10000000000", "quantity": "0.1"}],
            "ask": [{"price": "10000000000", "quantity": "0.1"}]
        }
    }
    buy_res = runner.execute_live_cycle(dry_run=True)
    assert "SIMULATED_BUY" in buy_res["execution"]
    assert runner.current_position is not None
    assert runner.total_orders_placed == 1

    # 2. Simulate SELL signal at profit
    mock_strat.evaluate_signal.return_value = "SELL"
    mock_client.get_order_book.return_value = {
        "success": True,
        "result": {
            "bid": [{"price": "10100000000", "quantity": "0.1"}],
            "ask": [{"price": "10100000000", "quantity": "0.1"}]
        }
    }
    sell_res = runner.execute_live_cycle(dry_run=True)
    assert "SIMULATED_SELL" in sell_res["execution"]
    assert "PnL: +" in sell_res["execution"]
    assert runner.current_position is None
    assert runner.total_orders_placed == 2
