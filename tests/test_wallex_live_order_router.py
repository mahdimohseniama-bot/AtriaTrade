import pytest
from decimal import Decimal
from src.adapters.wallex_live_order_router import WallexLiveOrderRouter


def test_wallex_router_requires_api_key_when_not_mock(monkeypatch):
    monkeypatch.delenv("WALLEX_API_KEY", raising=False)
    with pytest.raises(ValueError, match="(?i)api_key"):
        WallexLiveOrderRouter(api_key="", dry_run_override=False)


def test_wallex_router_microlot_budget_guard():
    router = WallexLiveOrderRouter(
        api_key="mock_key",
        max_order_tmn_budget=Decimal("300000.0"),
        dry_run_override=True,
    )

    # Allowed: 1 USDT * 298,000 = 298,000 TMN <= 300,000
    assert router.validate_microlot_safety(Decimal("298000"), Decimal("1.0")) is True

    # Denied: 1.5 USDT * 298,000 = 447,000 TMN > 300,000
    with pytest.raises(ValueError, match="Safety Violation: Order value"):
        router.validate_microlot_safety(Decimal("298000"), Decimal("1.5"))


def test_wallex_router_dry_run_order_placement():
    router = WallexLiveOrderRouter(
        api_key="mock_key",
        max_order_tmn_budget=Decimal("350000.0"),
        dry_run_override=True,
    )
    res = router.place_limit_order(
        symbol="USDTTMN",
        side="BUY",
        price=Decimal("298800"),
        quantity=Decimal("1.0"),
        client_order_id="test_order_001",
    )
    assert res["success"] is True
    assert res["status"] == "ACCEPTED_MOCK"
    assert res["client_id"] == "test_order_001"


def test_wallex_router_dry_run_open_orders():
    router = WallexLiveOrderRouter(
        api_key="mock_key",
        dry_run_override=True,
    )
    orders = router.get_open_orders(symbol="USDTTMN")
    assert orders == []
