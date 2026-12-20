import pytest
from src.core.orderbook_edge_detector import OrderBookEdgeDetector

def test_imbalance_calculation():
    detector = OrderBookEdgeDetector()
    mock_ob = {
        "best_bid": 100.0,
        "best_ask": 100.2,
        "spread_pct": 0.002,
        "raw_bids": [{"quantity": 10}, {"quantity": 15}],
        "raw_asks": [{"quantity": 5}, {"quantity": 5}]
    }
    # Total bids: 25, Total asks: 10 -> (25 - 10) / 35 = 15/35 = +0.428
    imb = detector.compute_imbalance(mock_ob)
    assert imb > 0.4
    approved, reason, _ = detector.evaluate_entry(mock_ob)
    assert approved is True
    assert reason == "EDGE_CONFIRMED"

def test_rejection_on_heavy_sell_pressure():
    detector = OrderBookEdgeDetector()
    mock_ob = {
        "best_bid": 100.0,
        "best_ask": 100.1,
        "spread_pct": 0.001,
        "raw_bids": [{"quantity": 2}],
        "raw_asks": [{"quantity": 20}]
    }
    approved, reason, _ = detector.evaluate_entry(mock_ob)
    assert approved is False
    assert "INSUFFICIENT_BUY_PRESSURE" in reason
