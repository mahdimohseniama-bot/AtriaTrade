import pytest
from decimal import Decimal
from src.adapters.wallex_live_order_router import WallexLiveOrderRouter
from src.core.wallex_live_execution_engine import WallexLiveExecutionEngine


def test_wallex_live_engine_hold_signal():
    router = WallexLiveOrderRouter(api_key="mock_key", dry_run_override=True)
    engine = WallexLiveExecutionEngine(router=router, symbol="USDTTMN")

    result = engine.execute_signal("HOLD", Decimal("298500"))
    assert result["status"] == "SKIPPED"
    assert len(engine.active_orders_history) == 0


def test_wallex_live_engine_buy_execution_dry_run():
    router = WallexLiveOrderRouter(
        api_key="mock_key",
        max_order_tmn_budget=Decimal("350000.0"),
        dry_run_override=True,
    )
    engine = WallexLiveExecutionEngine(
        router=router,
        symbol="USDTTMN",
        max_position_size=Decimal("1.0"),
    )

    res = engine.execute_signal(
        signal_type="BUY",
        current_price=Decimal("298800"),
        quantity=Decimal("1.0"),
    )

    assert res["success"] is True
    assert res["status"] == "ACCEPTED_MOCK"
    assert len(engine.active_orders_history) == 1
    assert engine.active_orders_history[0]["side"] == "BUY"


def test_wallex_live_engine_caps_excessive_quantity():
    router = WallexLiveOrderRouter(
        api_key="mock_key",
        max_order_tmn_budget=Decimal("500000.0"),
        dry_run_override=True,
    )
    engine = WallexLiveExecutionEngine(
        router=router,
        symbol="USDTTMN",
        max_position_size=Decimal("1.0"),
    )

    # Requesting 2.5 USDT should be automatically capped at 1.0 USDT
    res = engine.execute_signal(
        signal_type="SELL",
        current_price=Decimal("298900"),
        quantity=Decimal("2.5"),
    )

    assert res["success"] is True
    assert Decimal(res["quantity"]) == Decimal("1.0")
    assert engine.active_orders_history[0]["quantity"] == 1.0
