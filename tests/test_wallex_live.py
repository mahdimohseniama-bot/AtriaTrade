import pytest
from unittest.mock import MagicMock, patch
from src.exchange.adapters.wallex_live import WallexLiveClient
from src.exchange.adapters.wallex_safety_guard import WallexLiveSafetyGuard

def test_wallex_live_auth_status(monkeypatch):
    monkeypatch.delenv("WALLEX_API_KEY", raising=False)
    client_default = WallexLiveClient()
    assert not client_default.is_authenticated()

    client_empty = WallexLiveClient(api_key="")
    assert not client_empty.is_authenticated()

    client_short = WallexLiveClient(api_key="12345")
    assert not client_short.is_authenticated()

    client_with_key = WallexLiveClient(api_key="my-real-secret-key-12345")
    assert client_with_key.is_authenticated()

def test_wallex_symbol_normalization():
    assert WallexLiveClient.normalize_symbol("BTCTM") == "btctmn"
    assert WallexLiveClient.normalize_symbol("BTC/TMN") == "btctmn"
    assert WallexLiveClient.normalize_symbol("btc-tmn") == "btctmn"
    assert WallexLiveClient.normalize_symbol("USDTTM") == "usdttmn"
    assert WallexLiveClient.normalize_symbol("btcusdt") == "btcusdt"

def test_wallex_live_unauthenticated_calls():
    client = WallexLiveClient(api_key="")
    res_balance = client.get_account_balances()
    assert res_balance["success"] is False
    assert "WALLEX_API_KEY" in res_balance["error"]

    res_order = client.place_order(symbol="BTCTM", side="buy", order_type="limit", price=6500000000, quantity=0.0001)
    assert res_order["success"] is False
    assert "WALLEX_API_KEY" in res_order["error"]

    res_cancel = client.cancel_order("order-123")
    assert res_cancel["success"] is False
    assert "WALLEX_API_KEY" in res_cancel["error"]

def test_wallex_live_order_input_validation():
    client = WallexLiveClient(api_key="my-real-secret-key-12345")
    res_invalid_side = client.place_order(symbol="BTCTM", side="HOLD", order_type="limit", price=100, quantity=1)
    assert res_invalid_side["success"] is False
    assert "Invalid side" in res_invalid_side["error"]

    res_invalid_qty = client.place_order(symbol="BTCTM", side="buy", order_type="limit", price=100, quantity=0)
    assert res_invalid_qty["success"] is False
    assert "Quantity must be greater" in res_invalid_qty["error"]

def test_wallex_live_safe_place_order_blocks_unsafe():
    guard = WallexLiveSafetyGuard(max_order_value_toman=500_000.0)
    client = WallexLiveClient(api_key="my-real-secret-key-12345", safety_guard=guard)

    # Below 100k limit -> rejected
    res_low = client.safe_place_order(symbol="BTCTM", side="buy", order_type="limit", price=500_000_000.0, quantity=0.0001)
    assert res_low["success"] is False
    assert res_low.get("blocked_by_safety") is True

    # Above 500k limit -> rejected
    res_high = client.safe_place_order(symbol="BTCTM", side="buy", order_type="limit", price=5_000_000_000.0, quantity=0.0002)
    assert res_high["success"] is False
    assert res_high.get("blocked_by_safety") is True

@patch("requests.Session.get")
def test_wallex_live_get_orderbook_mock(mock_get):
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "result": {
            "bid": [{"price": "6490000000", "quantity": "0.1"}],
            "ask": [{"price": "6510000000", "quantity": "0.1"}]
        }
    }
    mock_get.return_value = mock_response

    client = WallexLiveClient(api_key="my-real-secret-key-12345")
    depth = client.get_order_book("BTCTM")
    assert depth["success"] is True
    assert "bid" in depth["result"]
