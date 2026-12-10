from unittest.mock import MagicMock, patch
from src.adapters.wallex_public_feed import WallexPublicFeed


def test_public_feed_get_latest_price_success():
    feed = WallexPublicFeed()
    mock_response = {
        "success": True,
        "result": {
            "symbols": {
                "BTCUSDT": {
                    "symbol": "BTCUSDT",
                    "stats": {"lastPrice": "50000.5"}
                }
            }
        }
    }
    with patch.object(feed, "_get", return_value=mock_response):
        price = feed.get_latest_price("BTCUSDT")
        assert price == 50000.5


def test_public_feed_get_latest_price_missing_symbol():
    feed = WallexPublicFeed()
    mock_response = {"success": True, "result": {"symbols": {}}}
    with patch.object(feed, "_get", return_value=mock_response):
        price = feed.get_latest_price("UNKNOWN")
        assert price is None


def test_public_feed_get_ohlcv_success():
    feed = WallexPublicFeed()
    mock_udf = {
        "s": "ok",
        "t": [1600000000, 1600000060],
        "o": [50000.0, 50100.0],
        "h": [50200.0, 50300.0],
        "l": [49900.0, 50050.0],
        "c": [50100.0, 50250.0],
        "v": [1.5, 2.0],
    }
    with patch.object(feed, "_get", return_value=mock_udf):
        candles = feed.get_ohlcv(symbol="BTCUSDT", resolution="1", limit_candles=2)
        assert len(candles) == 2
        assert candles[0]["open"] == 50000.0
        assert candles[1]["close"] == 50250.0
        assert candles[1]["volume"] == 2.0


def test_public_feed_get_ohlcv_failure():
    feed = WallexPublicFeed()
    with patch.object(feed, "_get", return_value=None):
        candles = feed.get_ohlcv("BTCUSDT")
        assert candles == []
