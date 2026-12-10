import pytest
from src.core.wallex_paper_live_runner import WallexPaperLiveRunner

class SimpleMockStrategy:
    """Mock strategy to trigger signals based on price action."""
    def evaluate(self, price: float):
        if price < 300000.0:
            return "BUY"
        elif price > 310000.0:
            return "SELL"
        return "HOLD"

def test_wallex_runner_with_strategy_signals():
    symbol = "USDTTMN"
    runner = WallexPaperLiveRunner(symbol=symbol, trade_amount=1.0, stop_loss_pct=0.03, take_profit_pct=0.05)
    strategy = SimpleMockStrategy()

    # Step 1: Neutral market, no entry
    p1 = 300500.0
    sig1 = strategy.evaluate(p1)
    res1 = runner.process_tick(p1, signal=sig1 if sig1 in ["BUY", "SELL"] else None)
    assert res1["action"] == "HOLD"

    # Step 2: Buy signal triggered by strategy
    p2 = 299000.0
    sig2 = strategy.evaluate(p2)
    assert sig2 == "BUY"
    res2 = runner.process_tick(p2, signal=sig2)
    assert res2["action"] == "ENTRY"

    # Step 3: Holding position through small fluctuation
    p3 = 302000.0
    sig3 = strategy.evaluate(p3)
    res3 = runner.process_tick(p3, signal=sig3 if sig3 in ["BUY", "SELL"] else None)
    assert res3["action"] == "HOLD"

    # Step 4: Price reaches target (+5.35%), trigger TP automatically
    p4 = 315000.0
    res4 = runner.process_tick(p4)
    assert res4["action"] == "EXIT"
    assert res4["reason"] == "TAKE_PROFIT"
