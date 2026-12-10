import logging
import requests
from typing import Optional, Dict, Any

logger = logging.getLogger("WallexPublicFeed")

class WallexPublicFeed:
    """Provides public market data feed from Wallex exchange without requiring credentials."""
    
    BASE_URL = "https://api.wallex.ir/v1"

    def __init__(self, timeout: float = 6.0):
        self.timeout = timeout

    def get_market_price(self, symbol: str = "USDTTMN") -> Optional[float]:
        """Fetch real-time last trade price for a given symbol."""
        try:
            url = f"{self.BASE_URL}/markets"
            resp = requests.get(url, timeout=self.timeout)
            if resp.status_code == 200:
                data = resp.json()
                symbols_data = data.get("result", {}).get("symbols", {})
                if symbol in symbols_data:
                    last_price = symbols_data[symbol].get("stats", {}).get("lastPrice")
                    if last_price:
                        return float(last_price)
        except Exception as e:
            logger.warning(f"Markets endpoint failed ({e}), attempting depth fallback...")

        try:
            url = f"{self.BASE_URL}/depth?symbol={symbol}"
            resp = requests.get(url, timeout=self.timeout)
            if resp.status_code == 200:
                data = resp.json()
                asks = data.get("result", {}).get("ask", [])
                if asks and "price" in asks[0]:
                    return float(asks[0]["price"])
        except Exception as e:
            logger.error(f"Depth fallback failed: {e}")

        return None
