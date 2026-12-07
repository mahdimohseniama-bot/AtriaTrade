from unittest.mock import MagicMock, patch
from src.adapters.wallex_paper import WallexPaperAdapter

def test_symbol_normalization():
    adapter = WallexPaperAdapter()
    assert adapter.normalize_symbol("USDT_TMN") == "USDTTMN"
    # Testing case-insensitivity and standard Wallex market format
    res = adapter.normalize_symbol("btc_tmn")
    assert res == "BTCTMN"
    assert adapter.normalize_symbol("USDTTMN") == "USDTTMN"

@patch("src.adapters.wallex_paper.requests.get")
def test_get_orderbook_success(mock_get):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "success": True,
        "result": {
            "bid": [{"price": 260000, "quantity": 10}],
            "ask": [{"price": 261000, "quantity": 15}]
        }
    }
    mock_get.return_value = mock_resp

    adapter = WallexPaperAdapter()
    orderbook = adapter.get_orderbook("USDTTMN")
    assert orderbook is not None
    assert "bids" in orderbook
    assert "asks" in orderbook
    assert orderbook["bids"][0]["price"] == 260000.0

@patch("src.adapters.wallex_paper.requests.get")
def test_paper_execution_buy_and_sell(mock_get):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "success": True,
        "result": {
            "bid": [{"price": 260000, "quantity": 100}],
            "ask": [{"price": 260000, "quantity": 100}]
        }
    }
    mock_get.return_value = mock_resp

    adapter = WallexPaperAdapter()
    initial_tmn = adapter.get_balance("TMN")
    initial_usdt = adapter.get_balance("USDT")

    # Buy 10 USDT at 260,000 TMN
    buy_res = adapter.execute_paper_order(side="buy", symbol="USDTTMN", quantity=10.0)
    assert buy_res["status"] == "filled"
    assert adapter.get_balance("USDT") == initial_usdt + 10.0
    assert adapter.get_balance("TMN") == initial_tmn - (10.0 * 260000 * 1.001)

    # Sell 10 USDT at 260,000 TMN
    sell_res = adapter.execute_paper_order(side="sell", symbol="USDTTMN", quantity=10.0)
    assert sell_res["status"] == "filled"
    assert adapter.get_balance("USDT") == initial_usdt
    assert adapter.get_balance("TMN") == 49994800.0


def test_wallex_fee_exact_accounting():
    """Verify exact dynamic fee accounting for market and limit orders."""
    import pytest
    from src.adapters.wallex_paper import WallexPaperAdapter

    adapter = WallexPaperAdapter(initial_balances={"usdt": 2000.0, "btc": 1.0})
    initial_usdt = adapter.get_balance("usdt")
    initial_btc = adapter.get_balance("btc")

    # 1. Market BUY order
    amount_buy = 0.01
    res_buy = adapter.place_order(symbol="BTCUSDT", side="buy", order_type="market", amount=amount_buy)
    rec_buy = res_buy.get("result", res_buy)
    
    assert str(res_buy.get("status", "")).lower() in ("success", "filled")
    buy_price = float(rec_buy["price"])
    buy_fee = float(rec_buy["fee"])
    expected_buy_val = amount_buy * buy_price
    
    # Fee asset and balance assertions
    assert rec_buy.get("feeAsset") == "USDT"
    assert buy_fee > 0.0
    assert adapter.get_balance("usdt") == pytest.approx(initial_usdt - (expected_buy_val + buy_fee), rel=1e-4)
    assert adapter.get_balance("btc") == pytest.approx(initial_btc + amount_buy, rel=1e-4)

    # 2. Limit SELL order with fixed price
    limit_price = 50000.0
    amount_sell = 0.01
    mid_usdt = adapter.get_balance("usdt")
    mid_btc = adapter.get_balance("btc")
    
    res_sell = adapter.place_order(symbol="BTCUSDT", side="sell", order_type="limit", amount=amount_sell, price=limit_price)
    rec_sell = res_sell.get("result", res_sell)
    
    assert str(res_sell.get("status", "")).lower() in ("success", "filled")
    sell_price = float(rec_sell["price"])
    sell_fee = float(rec_sell["fee"])
    expected_sell_val = amount_sell * sell_price
    
    assert rec_sell.get("feeAsset") == "USDT"
    assert sell_price == pytest.approx(limit_price)
    assert adapter.get_balance("btc") == pytest.approx(mid_btc - amount_sell, rel=1e-4)
    assert adapter.get_balance("usdt") == pytest.approx(mid_usdt + (expected_sell_val - sell_fee), rel=1e-4)
