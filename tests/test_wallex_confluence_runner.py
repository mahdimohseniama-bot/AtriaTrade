import pytest
from src.adapters.wallex_paper import WallexPaperAdapter
from src.core.spread_fee_filter import DynamicSpreadFeeFilter
from src.core.circuit_breaker import CircuitBreaker
from src.core.liquidity_sweep_detector import LiquiditySweepDetector

def test_wallex_confluence_execution_cycle():
    adapter = WallexPaperAdapter()
    fee_filter = DynamicSpreadFeeFilter(max_spread_pct=0.005, min_reward_to_cost_ratio=1.6)
    circuit_breaker = CircuitBreaker(max_drawdown_pct_halt=0.03, cooldown_seconds=60)
    sweep_detector = LiquiditySweepDetector(min_wick_ratio=0.35, min_sweep_pct=0.0015)

    symbol = "USDTTMN"
    entry_mid = 288400.0
    exit_mid = 294200.0
    lot = 50.0

    # 1. Entry Phase
    adapter.set_market_price(symbol, entry_mid)
    bid = entry_mid * 0.9997
    ask = entry_mid * 1.0003
    approved, _, _ = fee_filter.evaluate_order(bid, ask, ask * 1.018, side="BUY")
    assert approved is True

    buy_order = adapter.create_order(symbol, "BUY", "MARKET", lot, price=ask)
    assert buy_order["status"].upper() == "FILLED"
    assert adapter.get_balance("USDT") == 1000.0 + lot

    # 2. Exit Phase
    adapter.set_market_price(symbol, exit_mid)
    exit_bid = exit_mid * 0.9997
    gross_pnl = (exit_bid - ask) * lot
    fees = (ask * lot * adapter.taker_fee) + (exit_bid * lot * adapter.taker_fee)
    net_pnl = gross_pnl - fees
    assert net_pnl > 0

    sell_order = adapter.create_order(symbol, "SELL", "MARKET", lot, price=exit_bid)
    assert sell_order["status"].upper() == "FILLED"
    assert adapter.get_balance("USDT") == 1000.0
    assert adapter.get_balance("TMN") > 50000000.0

def test_wallex_circuit_breaker_blocks_execution():
    circuit_breaker = CircuitBreaker(max_drawdown_pct_halt=0.02, cooldown_seconds=60)
    cb_ok = circuit_breaker.evaluate_market_conditions(
        price_change_pct=0.0,
        current_drawdown_pct=0.05
    )
    assert cb_ok is False
    assert circuit_breaker.is_halted is True
