import pytest
from src.strategies.wallex_micro_strategy import WallexMicroStrategy

def test_imbalance_calculation():
    strat = WallexMicroStrategy()
    
    # Buy wall
    bids = [{"price": "100", "quantity": "10.0"}]
    asks = [{"price": "101", "quantity": "2.0"}]
    imb_buy = strat.calculate_imbalance(bids, asks)
    assert round(imb_buy, 2) == 0.67

    # Sell wall
    bids = [{"price": "100", "quantity": "1.0"}]
    asks = [{"price": "101", "quantity": "9.0"}]
    imb_sell = strat.calculate_imbalance(bids, asks)
    assert round(imb_sell, 2) == -0.80

    # Empty
    assert strat.calculate_imbalance([], []) == 0.0

def test_signal_evaluation_hold_initial():
    strat = WallexMicroStrategy()
    snap = {"valid": True, "mid_price": 100.0}
    bids = [{"price": "100", "quantity": "5.0"}]
    asks = [{"price": "101", "quantity": "1.0"}]
    
    # Needs at least 3 mid points to evaluate
    assert strat.evaluate_signal(snap, bids, asks) == "HOLD"
    assert strat.evaluate_signal(snap, bids, asks) == "HOLD"

def test_signal_evaluation_buy():
    strat = WallexMicroStrategy(imbalance_threshold=0.2)
    bids = [{"price": "100", "quantity": "10.0"}]
    asks = [{"price": "101", "quantity": "1.0"}]

    strat.evaluate_signal({"valid": True, "mid_price": 100.0}, bids, asks)
    strat.evaluate_signal({"valid": True, "mid_price": 101.0}, bids, asks)
    signal = strat.evaluate_signal({"valid": True, "mid_price": 102.0}, bids, asks)
    assert signal == "BUY"
