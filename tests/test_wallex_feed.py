from unittest.mock import patch, MagicMock
from src.data.wallex_feed import WallexPublicFeed

def test_wallex_feed_success():
    feed = WallexPublicFeed()
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "result": {
            "symbols": {
                "USDTTMN": {
                    "stats": {"lastPrice": "299500.0"}
                }
            }
        }
    }
    with patch("requests.get", return_value=mock_resp):
        price = feed.get_market_price("USDTTMN")
        assert price == 299500.0

def test_wallex_feed_fallback_to_depth():
    feed = WallexPublicFeed()
    bad_resp = MagicMock()
    bad_resp.status_code = 500

    depth_resp = MagicMock()
    depth_resp.status_code = 200
    depth_resp.json.return_value = {
        "result": {
            "ask": [{"price": "299800.0", "quantity": "100"}]
        }
    }

    with patch("requests.get", side_effect=[bad_resp, depth_resp]):
        price = feed.get_market_price("USDTTMN")
        assert price == 299800.0
