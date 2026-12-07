import pytest
from src.adapters.wallex_paper import WallexPaperAdapter
from src.core.paper_live_runner import PaperTradingLiveRunner
from src.core.market_regime import MarketRegimeFilter
from src.core.wallex_bridge import WallexPaperBridge

def test_wallex_bridge_full_lifecycle():
    adapter = WallexPaperAdapter(initial_balances={"usdt": 1000.0, "btc": 0.0})
    regime = MarketRegimeFilter(fast_window=2, slow_window=4)
    runner = PaperTradingLiveRunner(initial_balance=1000.0, regime_filter=regime)
    runner.start()

    bridge = WallexPaperBridge(runner=runner, adapter=adapter, default_symbol="BTCUSDT")

    candles = [
        {"open": 50000, "high": 50200, "low": 49800, "close": 50100, "volume": 10},
        {"open": 50100, "high": 50400, "low": 50000, "close": 50300, "volume": 12},
        {"open": 50300, "high": 50700, "low": 50200, "close": 50600, "volume": 15},
        {"open": 50600, "high": 51200, "low": 50500, "close": 51000, "volume": 20},
    ]
    for c in candles:
        bridge.on_candle(c)

    buy_sig = {"side": "BUY", "symbol": "BTCUSDT", "price": 51000.0}
    buy_res = bridge.execute_signal(buy_sig, candles[-1], fixed_qty=0.002)
    assert buy_res["runner_result"]["status"] == "FILLED"
    assert buy_res["adapter_result"]["status"] == "filled"

    exit_candle = {"open": 53500, "high": 54500, "low": 53000, "close": 54000.0, "volume": 30}
    bridge.on_candle(exit_candle)

    sell_sig = {"side": "SELL", "symbol": "BTCUSDT", "price": 54000.0}
    sell_res = bridge.execute_signal(sell_sig, exit_candle, fixed_qty=0.002)
    assert sell_res["runner_result"]["status"] == "CLOSED"
    assert sell_res["adapter_result"]["status"] == "filled"

    summary = bridge.get_summary()
    assert summary["runner_open_positions"] == 0
    assert summary["adapter_btc"] == 0.0
    assert summary["adapter_usdt"] > 1000.0
