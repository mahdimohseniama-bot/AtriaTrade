from typing import Dict, Any, Optional
import requests

class WallexPaperAdapter:
    def __init__(self, initial_balances: Optional[Dict[str, float]] = None):
        raw_balances = initial_balances or {
            "TMN": 50000000.0,
            "USDT": 1000.0,
            "BTC": 0.05
        }
        self.balances: Dict[str, float] = {k.upper(): float(v) for k, v in raw_balances.items()}
        self.market_prices: Dict[str, float] = {
            "USDTTMN": 300000.0,
            "BTCTMN": 20000000000.0,
            "BTCUSDT": 65000.0
        }
        self.orders: Dict[str, Dict[str, Any]] = {}
        self.order_counter = 1000

    def normalize_symbol(self, symbol: str) -> str:
        s = symbol.upper().replace("/", "").replace("_", "").replace("-", "")
        if s.endswith("TM"):
            s = s + "N"
        return s

    def _split_symbol(self, symbol: str):
        norm = self.normalize_symbol(symbol)
        if norm.endswith("TMN"):
            return norm[:-3], "TMN"
        if norm.endswith("USDT"):
            return norm[:-4], "USDT"
        return norm[:3], norm[3:]

    def get_ticker(self, symbol: str) -> Dict[str, Any]:
        norm = self.normalize_symbol(symbol)
        price = self.market_prices.get(norm, 65000.0 if "USDT" in norm and not norm.endswith("TMN") else 300000.0)
        return {
            "symbol": norm,
            "lastPrice": price,
            "bid": price * 0.999,
            "ask": price * 1.001
        }

    def get_order_book(self, symbol: str, limit: int = 10) -> Dict[str, Any]:
        norm = self.normalize_symbol(symbol)
        try:
            res = requests.get(f"https://api.wallex.ir/v1/depth?symbol={norm}", timeout=5)
            if res.status_code == 200:
                data = res.json().get("result", {})
                raw_asks = data.get("ask", [])
                raw_bids = data.get("bid", [])

                asks = [{"price": float(x["price"]), "quantity": float(x["quantity"])} for x in raw_asks[:limit]]
                bids = [{"price": float(x["price"]), "quantity": float(x["quantity"])} for x in raw_bids[:limit]]

                if asks and bids:
                    self.market_prices[norm] = float(asks[0]["price"])
                    return {
                        "symbol": norm,
                        "asks": asks,
                        "bids": bids,
                        "timestamp": 1700000000
                    }
        except Exception:
            pass

        price = self.market_prices.get(norm, 65000.0 if "USDT" in norm and not norm.endswith("TMN") else 300000.0)
        return {
            "symbol": norm,
            "asks": [{"price": price * (1 + 0.001 * i), "quantity": 1.0} for i in range(1, limit + 1)],
            "bids": [{"price": price * (1 - 0.001 * i), "quantity": 1.0} for i in range(1, limit + 1)],
            "timestamp": 1700000000
        }

    def get_orderbook(self, symbol: str, limit: int = 10) -> Dict[str, Any]:
        return self.get_order_book(symbol, limit)

    def get_balance(self, asset: str) -> float:
        return self.balances.get(asset.upper(), 0.0)

    def get_all_balances(self) -> Dict[str, float]:
        return dict(self.balances)

    def set_market_price(self, symbol: str, price: float):
        norm = self.normalize_symbol(symbol)
        self.market_prices[norm] = float(price)

    def place_order(self, symbol: str, side: str, order_type: str, amount: Optional[float] = None, price: Optional[float] = None, quantity: Optional[float] = None) -> Dict[str, Any]:
        norm = self.normalize_symbol(symbol)
        base, quote = self._split_symbol(norm)
        qty = amount if amount is not None else quantity
        if qty is None or qty <= 0:
            return {"status": "failed", "error": "Invalid order amount"}

        exec_price = price if price is not None else self.market_prices.get(norm, 65000.0 if quote == "USDT" else 300000.0)
        side_lower = side.lower()

        fee = 0.0
        fee_asset = quote
        if side_lower == "buy":
            cost = qty * exec_price
            fee = cost * 0.001
            total_required = cost + fee
            if self.balances.get(quote, 0.0) < total_required:
                return {"status": "failed", "error": f"Insufficient {quote} balance"}
            self.balances[quote] -= total_required
            self.balances[base] = self.balances.get(base, 0.0) + qty
        elif side_lower == "sell":
            if self.balances.get(base, 0.0) < qty:
                return {"status": "failed", "error": f"Insufficient {base} balance"}
            proceeds = qty * exec_price
            fee = proceeds * 0.001
            net_proceeds = proceeds - fee
            self.balances[base] -= qty
            self.balances[quote] = self.balances.get(quote, 0.0) + net_proceeds
            fee_asset = quote
        else:
            return {"status": "failed", "error": f"Invalid side: {side}"}

        self.order_counter += 1
        order_id = f"wallex_order_{self.order_counter}"
        record = {
            "id": order_id,
            "symbol": norm,
            "side": side_lower,
            "type": order_type,
            "amount": qty,
            "price": exec_price,
            "fee": fee,
            "feeAsset": fee_asset,
            "status": "FILLED"
        }
        self.orders[order_id] = record
        return {"status": "success", "result": record}

    def execute_paper_order(self, side: str, symbol: str, quantity: Optional[float] = None, amount: Optional[float] = None, price: Optional[float] = None) -> Dict[str, Any]:
        norm = self.normalize_symbol(symbol)
        qty = quantity if quantity is not None else amount
        if qty is None or qty <= 0:
            return {"status": "failed", "error": "Invalid order amount"}

        side_lower = side.lower()
        exec_price = price
        if exec_price is None:
            ob = self.get_orderbook(norm, limit=5)
            if side_lower == "buy" and ob.get("asks"):
                exec_price = ob["asks"][0]["price"]
            elif side_lower == "sell" and ob.get("bids"):
                exec_price = ob["bids"][0]["price"]
            else:
                exec_price = self.market_prices.get(norm, 300000.0)

        res = self.place_order(symbol=norm, side=side_lower, order_type="market", amount=qty, price=exec_price)
        if res.get("status") == "success":
            return {
                "status": "filled",
                "symbol": norm,
                "side": side_lower,
                "amount": qty,
                "price": exec_price,
                "fee": res["result"]["fee"],
                "feeAsset": res["result"]["feeAsset"],
                "order_id": res["result"]["id"],
                "result": res["result"]
            }
        return res

    def create_order(self, symbol: str, side: str, order_type: str, amount: Optional[float] = None, price: Optional[float] = None, quantity: Optional[float] = None) -> Dict[str, Any]:
        return self.place_order(symbol=symbol, side=side, order_type=order_type, amount=amount, price=price, quantity=quantity)

    def get_order(self, order_id: str) -> Optional[Dict[str, Any]]:
        return self.orders.get(order_id)

    def cancel_order(self, order_id: str) -> Dict[str, Any]:
        if order_id in self.orders:
            self.orders[order_id]["status"] = "CANCELED"
            return {"status": "success", "result": self.orders[order_id]}
        return {"status": "failed", "error": "Order not found"}
