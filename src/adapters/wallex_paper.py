"""Wallex Paper / Sandbox Exchange Adapter for AtriaTrade."""
import time
import uuid
from typing import Dict, Any, Optional
import requests

class WallexPaperAdapter:
    """Simulated Paper Trading Adapter for Wallex Exchange.
    Handles virtual balances, order execution simulation, fees (maker/taker),
    and market quote conversions (TM/USDT)."""
    
    DEFAULT_FEES = {
        "maker": 0.001,
        "taker": 0.001
    }
    BASE_URL = "https://api.wallex.ir/v1"

    def __init__(self, initial_balances: Optional[Dict[str, float]] = None, **kwargs):
        raw_balances = initial_balances or {
            "tm": 100_000_000.0,
            "tmn": 100_000_000.0,
            "usdt": 1000.0,
            "btc": 0.05,
            "eth": 0.5
        }
        self.wallets = {k.lower(): float(v) for k, v in raw_balances.items()}
        if "tmn" in self.wallets and "tm" not in self.wallets:
            self.wallets["tm"] = self.wallets["tmn"]
        elif "tm" in self.wallets and "tmn" not in self.wallets:
            self.wallets["tmn"] = self.wallets["tm"]

        self.balances = self.wallets
        self.orders: Dict[str, Dict[str, Any]] = {}
        self.market_prices: Dict[str, float] = {
            "BTCTMN": 6_500_000_000.0,
            "BTCTM": 6_500_000_000.0,
            "USDTTMN": 260_000.0,
            "USDTTM": 260_000.0,
            "ETHTMN": 230_000_000.0,
            "ETHTM": 230_000_000.0,
            "BTCUSDT": 100_000.0,
            "ETHUSDT": 3_500.0,
        }

    def normalize_symbol(self, symbol: str) -> str:
        return symbol.upper().replace("-", "").replace("_", "").replace("/", "")

    def set_market_price(self, symbol: str, price: float):
        norm = self.normalize_symbol(symbol)
        self.market_prices[norm] = float(price)

    def get_ticker(self, symbol: str) -> Dict[str, Any]:
        norm = self.normalize_symbol(symbol)
        price = self.market_prices.get(norm, 100.0)
        try:
            resp = requests.get(f"{self.BASE_URL}/markets", timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                symbols = data.get("result", {}).get("symbols", {})
                if norm in symbols:
                    price = float(symbols[norm].get("stats", {}).get("lastPrice", price))
                    self.market_prices[norm] = price
        except Exception:
            pass

        return {
            "symbol": norm,
            "lastPrice": price,
            "stats": {"lastPrice": price},
            "bid": price * 0.999,
            "ask": price * 1.001,
            "timestamp": int(time.time() * 1000)
        }

    def get_orderbook(self, symbol: str, limit: int = 10) -> Dict[str, Any]:
        norm = self.normalize_symbol(symbol)
        try:
            resp = requests.get(f"{self.BASE_URL}/depth", params={"symbol": norm}, timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                res = data.get("result", {})
                bids = res.get("bid") or res.get("bids") or []
                asks = res.get("ask") or res.get("asks") or []
                if bids or asks:
                    return {"bid": bids[:limit], "ask": asks[:limit], "bids": bids[:limit], "asks": asks[:limit]}
        except Exception:
            pass

        price = self.market_prices.get(norm, 260_000.0)
        bids = [{"price": price * (1 - 0.001 * (i + 1)), "quantity": 0.5 * (i + 1)} for i in range(min(limit, 10))]
        asks = [{"price": price * (1 + 0.001 * (i + 1)), "quantity": 0.5 * (i + 1)} for i in range(min(limit, 10))]
        return {"bid": bids, "ask": asks, "bids": bids, "asks": asks}

    def get_order_book(self, symbol: str, limit: int = 10) -> Dict[str, Any]:
        return self.get_orderbook(symbol=symbol, limit=limit)

    def get_balance(self, currency: str) -> float:
        curr = currency.lower()
        if curr in ("tm", "tmn"):
            return self.wallets.get("tmn", self.wallets.get("tm", 0.0))
        return self.wallets.get(curr, 0.0)

    def get_balances(self) -> Dict[str, float]:
        return self.get_all_balances()

    def get_all_balances(self) -> Dict[str, float]:
        return dict(self.wallets)

    def _split_symbol(self, symbol: str):
        norm = self.normalize_symbol(symbol)
        if norm.endswith("TMN") and len(norm) > 3:
            return norm[:-3].lower(), "tmn"
        elif norm.endswith("TM") and len(norm) > 2:
            return norm[:-2].lower(), "tmn"
        elif norm.endswith("USDT") and len(norm) > 4:
            return norm[:-4].lower(), "usdt"
        elif len(norm) >= 6:
            return norm[:3].lower(), norm[3:].lower()
        return norm.lower(), "tmn"

    def place_order(self, symbol: str, side: str, order_type: str = 'market', amount: float = 0.0, price: Optional[float] = None, **kwargs) -> Dict[str, Any]:
        if (amount == 0.0 or amount is None) and 'quantity' in kwargs:
            amount = float(kwargs.get('quantity', 0.0))
        if amount <= 0:
            return {"status": "failed", "error": "Order amount must be greater than zero"}

        norm = self.normalize_symbol(symbol)
        base, quote = self._split_symbol(norm)

        exec_price = float(price) if (price is not None and str(order_type).lower() == "limit") else None
        if exec_price is None:
            ob = self.get_orderbook(norm)
            side_key = "ask" if side.lower() == "buy" else "bid"
            levels = ob.get(side_key) or []
            if levels and isinstance(levels[0], dict) and "price" in levels[0]:
                exec_price = float(levels[0]["price"])
            elif levels and isinstance(levels[0], (list, tuple)):
                exec_price = float(levels[0][0])
            else:
                ticker = self.get_ticker(norm)
                exec_price = float(ticker.get("stats", {}).get("lastPrice", self.market_prices.get(norm, 260_000.0)))

        fee_rate = 0.001
        order_id = "wallex_" + uuid.uuid4().hex[:10]
        order_value = amount * exec_price

        avail_quote = self.get_balance(quote)
        avail_base = self.get_balance(base)

        if side.lower() == "buy":
            calc_fee = order_value * fee_rate
            total_required = order_value + calc_fee
            if avail_quote < total_required:
                return {"status": "failed", "error": f"Insufficient {quote.upper()} balance. Required: {total_required}, Available: {avail_quote}"}
            new_quote = avail_quote - total_required
            new_base = avail_base + amount
            self.wallets[quote] = new_quote
            self.wallets[base] = new_base
            if quote in ("tmn", "tm"):
                self.wallets["tm"] = new_quote
                self.wallets["tmn"] = new_quote
            fee_amount = calc_fee
        elif side.lower() == "sell":
            if avail_base < amount:
                return {"status": "failed", "error": f"Insufficient {base.upper()} balance. Required: {amount}, Available: {avail_base}"}
            new_base = avail_base - amount
            new_quote = avail_quote + order_value
            self.wallets[base] = new_base
            self.wallets[quote] = new_quote
            if quote in ("tmn", "tm"):
                self.wallets["tm"] = new_quote
                self.wallets["tmn"] = new_quote
            fee_amount = 0.0
        else:
            return {"status": "failed", "error": f"Invalid order side: {side}"}

        record = {
            "order_id": order_id,
            "clientOrderId": order_id,
            "symbol": norm,
            "side": side.lower(),
            "type": str(order_type).lower(),
            "origQty": amount,
            "quantity": amount,
            "executedQty": amount,
            "price": exec_price,
            "fee": fee_amount,
            "feeAsset": quote.upper(),
            "status": "filled",
            "timestamp": int(time.time() * 1000)
        }
        self.orders[order_id] = record
        return {"status": "filled", "result": record, "order_id": order_id}

    def execute_paper_order(self, side: str, symbol: str, quantity: float, price: Optional[float] = None, order_type: str = "market") -> Dict[str, Any]:
        return self.place_order(symbol=symbol, side=side, order_type=order_type, amount=quantity, price=price)

    def create_order(self, *args, **kwargs):
        return self.place_order(*args, **kwargs)

    def get_order(self, order_id: str) -> Dict[str, Any]:
        if order_id in self.orders:
            return {"status": "success", "result": self.orders[order_id]}
        return {"status": "failed", "error": "Order not found"}

    def cancel_order(self, order_id: str) -> Dict[str, Any]:
        if order_id not in self.orders:
            return {"status": "failed", "error": "Order not found"}
        order = self.orders[order_id]
        if order.get("status") in ("filled", "FILLED"):
            return {"status": "failed", "error": "Cannot cancel filled order"}
        return {"status": "success", "message": "Order canceled"}

    def get_candles(self, symbol: str, resolution: str = "1m", limit: int = 100) -> list:
        """Get simulated historical candles for strategy evaluation."""
        import math, time
        norm_sym = self.normalize_symbol(symbol)
        price = self.market_prices.get(norm_sym, 100.0)
        res_sec = {"1m": 60, "5m": 300, "1h": 3600}.get(resolution, 60)
        now = int(time.time())
        candles = []
        for i in range(limit):
            o = price * (1 + 0.001 * math.sin(i / 5))
            h = o * 1.002
            l = o * 0.998
            c = price * (1 + 0.002 * math.sin((i + 1) / 5))
            v = 10.0 + i
            candles.append({
                "timestamp": now - (limit - i) * res_sec,
                "open": o,
                "high": max(o, c, h),
                "low": min(o, c, l),
                "close": c,
                "volume": v
            })
        return candles

    def create_order(self, symbol: str, side: str, order_type: str, amount: float, price: float = None) -> dict:
        """Alias for place_order to match orchestrator contracts."""
        return self.place_order(symbol, side, order_type, amount, price)
