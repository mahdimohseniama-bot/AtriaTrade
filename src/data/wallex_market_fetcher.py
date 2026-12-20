import urllib.request
import json
from typing import Dict, Any, Optional

class WallexMarketFetcher:
    """
    Direct low-latency market depth and orderbook fetcher for Wallex Exchange.
    """
    def __init__(self, timeout: int = 10):
        self.timeout = timeout
        self.base_url = "https://api.wallex.ir/v1/depth"

    def fetch_orderbook(self, symbol: str = "USDTTMN") -> Optional[Dict[str, Any]]:
        url = f"{self.base_url}?symbol={symbol}"
        headers = {
            "User-Agent": "AtriaTrade-Bot/1.0",
            "Accept": "application/json"
        }
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                if resp.status != 200:
                    return None
                payload = json.loads(resp.read().decode("utf-8"))
        except Exception:
            return None

        # Wallex depth format: payload['result']['bid'] and payload['result']['ask']
        result = payload.get("result", {})
        bids = result.get("bid", [])
        asks = result.get("ask", [])

        if not bids or not asks:
            return None

        def parse_price(entry):
            if isinstance(entry, dict):
                return float(entry.get("price", entry.get("rate", 0.0)))
            elif isinstance(entry, (list, tuple)) and len(entry) >= 1:
                return float(entry[0])
            return 0.0

        best_bid = parse_price(bids[0])
        best_ask = parse_price(asks[0])

        if best_bid <= 0 or best_ask <= 0:
            return None

        mid_price = (best_bid + best_ask) / 2.0
        spread_pct = (best_ask - best_bid) / mid_price

        return {
            "success": True,
            "symbol": symbol,
            "best_bid": best_bid,
            "best_ask": best_ask,
            "mid_price": mid_price,
            "spread_pct": spread_pct,
            "raw_bids": bids,
            "raw_asks": asks
        }
