import pytest
from unittest.mock import MagicMock
from src.core.wallex_live_runner import WallexLiveRunner
from src.exchange.adapters.wallex_live import WallexLiveClient
from src.exchange.adapters.wallex_safety_guard import WallexLiveSafetyGuard

@pytest.fixture
def mock_client():
    client = MagicMock(spec=WallexLiveClient)
    client.safety_guard = WallexLiveSafetyGuard(max_order_value_toman=1_000_000.0)
    return client

def test_runner_market_snapshot_success(mock_client):
    mock_client.get_order_book.return_value = {
        "success": True,
        "result": {
            "bid": [{"price": "6000000000", "quantity": "0.1"}],
            "ask": [{"price": "6010000000", "quantity": "0.1"}]
        }
    }
    runner = WallexLiveRunner(client=mock_client)
    snapshot = runner.get_latest_market_snapshot()
    assert snapshot["valid"] is True
    assert snapshot["best_bid"] == 6000000000.0
    assert snapshot["best_ask"] == 6010000000.0
    assert snapshot["spread_pct"] > 0

def test_runner_market_snapshot_failure(mock_client):
    mock_client.get_order_book.return_value = {"success": False, "error": "Network timeout"}
    runner = WallexLiveRunner(client=mock_client)
    snapshot = runner.get_latest_market_snapshot()
    assert snapshot["valid"] is False

def test_runner_buy_execution_success(mock_client):
    mock_client.safe_place_order.return_value = {"success": True, "result": {"id": "ord-001"}}
    runner = WallexLiveRunner(client=mock_client)

    market_data = {"valid": True, "best_ask": 5_000_000_000.0, "best_bid": 4_990_000_000.0}
    # Target capital: 500,000 TM -> quantity = 0.0001
    res = runner.evaluate_and_execute_signal("BUY", market_data, target_capital_toman=500_000.0)

    assert res["executed"] is True
    assert res["side"] == "buy"
    assert runner.active_position is not None
    assert runner.executed_trades_count == 1

def test_runner_sell_execution_and_loss_tracking(mock_client):
    mock_client.safe_place_order.return_value = {"success": True, "result": {"id": "ord-002"}}
    runner = WallexLiveRunner(client=mock_client)
    runner.active_position = {
        "symbol": "BTCTM",
        "entry_price": 5_000_000_000.0,
        "quantity": 0.0001,
        "timestamp": 1000.0
    }

    # Price dropped to 4,000,000,000 TM -> Loss: -100,000 TM
    market_data = {"valid": True, "best_ask": 4_010_000_000.0, "best_bid": 4_000_000_000.0}
    res = runner.evaluate_and_execute_signal("SELL", market_data, target_capital_toman=0)

    assert res["executed"] is True
    assert res["side"] == "sell"
    assert res["pnl_toman"] == -100_000.0
    assert runner.active_position is None
    assert runner.safety_guard.realized_loss_today == 100_000.0
