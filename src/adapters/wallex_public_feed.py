import json
import logging
import time
import urllib.request
from typing import Dict, List, Optional

logger = logging.getLogger("AtriaTrade.WallexPublicFeed")


class WallexPublicFeed:
    """Read-only public market data feed for Wallex.

    Fetches live tickers and historical UDF candles without API keys.
    """

    BASE_URL = "https://api.wallex.ir"
    USER_AGENT = "AtriaTrade/1.0"

    def __init__(self, timeout: int = 10):
        self.timeout = timeout

    def _get(self, path: str, params: Optional[Dict[str, str]] = None) -> Optional[dict]:
        url = f"{self.BASE_URL}{path}"
        if params:
            query = "&".join(f"{k}={v}" for k, v in params.items())
            url = f"{url}?{query}"

        req = urllib.request.Request(url, headers={"User-Agent": self.USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                if resp.status == 200:
                    return json.loads(resp.read().decode())
        except Exception as exc:
            logger.warning("Wallex public feed request failed for %s: %s", url, exc)
            return None
        return None

    def get_latest_price(self, symbol: str = "BTCUSDT") -> Optional[float]:
        """Fetch current market price for a given pair from /v1/markets."""
        norm_symbol = symbol.replace("-", "").replace("_", "").upper()
        res = self._get("/v1/markets")
        if not res or not res.get("success", False):
            return None

        symbols_data = res.get("result", {}).get("symbols", {})
        target = symbols_data.get(norm_symbol)
        if not target:
            return None

        price_str = target.get("stats", {}).get("lastPrice")
        try:
            return float(price_str) if price_str is not None else None
        except (ValueError, TypeError):
            return None

    def get_ohlcv(
        self,
        symbol: str = "BTCUSDT",
        resolution: str = "1",
        limit_candles: int = 60,
    ) -> List[Dict[str, float]]:
        """Fetch historical candles via UDF endpoint.

        Returns list of candles in chronological order.
        Each candle: {timestamp, open, high, low, close, volume}
        """
        norm_symbol = symbol.replace("-", "").replace("_", "").upper()
        now = int(time.time())
        # resolution "1" -> 60s per candle
        res_seconds = 60
        if resolution.isdigit():
            res_seconds = int(resolution) * 60
        elif resolution == "1D" or resolution == "D":
            res_seconds = 86400

        from_time = now - (res_seconds * limit_candles)
        params = {
            "symbol": norm_symbol,
            "resolution": resolution,
            "from": str(from_time),
            "to": str(now),
        }

        res = self._get("/v1/udf/history", params=params)
        if not res or res.get("s") != "ok":
            return []

        t_list = res.get("t", [])
        o_list = res.get("o", [])
        h_list = res.get("h", [])
        l_list = res.get("l", [])
        c_list = res.get("c", [])
        v_list = res.get("v", [])

        candles: List[Dict[str, float]] = []
        for i in range(len(t_list)):
            try:
                candles.append(
                    {
                        "timestamp": float(t_list[i]),
                        "open": float(o_list[i]),
                        "high": float(h_list[i]),
                        "low": float(l_list[i]),
                        "close": float(c_list[i]),
                        "volume": float(v_list[i]),
                    }
                )
            except (ValueError, TypeError, IndexError):
                continue
        return candles
