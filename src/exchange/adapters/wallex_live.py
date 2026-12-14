import os
import requests
from typing import Dict, Any, Optional
from src.exchange.adapters.wallex_safety_guard import WallexLiveSafetyGuard

class WallexLiveClient:
    """
    Live trading adapter for Wallex API.
    Handles balances, ticker, order placement, and cancellation with strict validations.
    Integrates directly with WallexLiveSafetyGuard for micro-capital risk control.
    """
    BASE_URL = "https://api.wallex.ir"

    def __init__(
        self,
        api_key: Optional[str] = None,
        timeout: int = 10,
        safety_guard: Optional[WallexLiveSafetyGuard] = None
    ):
        if api_key is not None:
            self.api_key = api_key
        else:
            self.api_key = os.getenv("WALLEX_API_KEY", "")
        
        self.timeout = timeout
        self.safety_guard = safety_guard or WallexLiveSafetyGuard()
        self.session = requests.Session()
        self._setup_headers()

    def _setup_headers(self) -> None:
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "AtriaTrade-Live/1.0"
        }
        if self.is_authenticated():
            headers["X-API-Key"] = self.api_key
        self.session.headers.update(headers)

    def is_authenticated(self) -> bool:
        return bool(self.api_key and len(self.api_key.strip()) > 10)

    @staticmethod
    def normalize_symbol(symbol: str) -> str:
        """
        Normalize standard symbols to Wallex API depth/order standard:
        e.g., 'BTCTM', 'BTC/TMN', 'btc-tmn' -> 'btctmn'
              'USDTTM', 'USDT/TMN' -> 'usdttmn'
        """
        clean = symbol.upper().replace("/", "").replace("-", "").replace("_", "")
        if clean.endswith("TMN"):
            return clean.lower()
        if clean.endswith("TM"):
            return f"{clean[:-2]}TMN".lower()
        return clean.lower()

    def get_account_balances(self) -> Dict[str, Any]:
        """Fetch real account balances from Wallex."""
        if not self.is_authenticated():
            return {"success": False, "error": "WALLEX_API_KEY is not set or invalid"}
        
        endpoint = f"{self.BASE_URL}/v1/account/balances"
        try:
            response = self.session.get(endpoint, timeout=self.timeout)
            if response.status_code == 200:
                data = response.json()
                return {"success": True, "result": data.get("result", {})}
            return {"success": False, "status_code": response.status_code, "error": response.text}
        except requests.exceptions.RequestException as e:
            return {"success": False, "error": str(e)}

    def get_order_book(self, symbol: str = "btctmn") -> Dict[str, Any]:
        """Fetch live depth/orderbook for symbol."""
        norm_symbol = self.normalize_symbol(symbol)
        endpoint = f"{self.BASE_URL}/v1/depth"
        try:
            response = self.session.get(endpoint, params={"symbol": norm_symbol}, timeout=self.timeout)
            if response.status_code == 200:
                data = response.json()
                return {"success": True, "result": data.get("result", {})}
            return {"success": False, "status_code": response.status_code, "error": response.text}
        except requests.exceptions.RequestException as e:
            return {"success": False, "error": str(e)}

    def place_order(self, symbol: str, side: str, order_type: str, price: float, quantity: float) -> Dict[str, Any]:
        """
        Place real order on Wallex.
        Enforces low-capital safety and strict input validations.
        """
        if not self.is_authenticated():
            return {"success": False, "error": "WALLEX_API_KEY is not set or invalid"}

        normalized_side = side.lower()
        normalized_type = order_type.lower()
        if normalized_side not in ["buy", "sell"]:
            return {"success": False, "error": f"Invalid side: {side}"}
        if normalized_type not in ["limit", "market"]:
            return {"success": False, "error": f"Invalid type: {order_type}"}
        if quantity <= 0:
            return {"success": False, "error": "Quantity must be greater than zero"}

        endpoint = f"{self.BASE_URL}/v1/account/orders"
        payload = {
            "symbol": self.normalize_symbol(symbol),
            "type": normalized_side,
            "order_type": normalized_type,
            "price": str(price) if normalized_type == "limit" else None,
            "quantity": str(quantity)
        }
        payload = {k: v for k, v in payload.items() if v is not None}

        try:
            response = self.session.post(endpoint, json=payload, timeout=self.timeout)
            if response.status_code in [200, 201]:
                return {"success": True, "result": response.json().get("result", {})}
            return {"success": False, "status_code": response.status_code, "error": response.text}
        except requests.exceptions.RequestException as e:
            return {"success": False, "error": str(e)}

    def safe_place_order(self, symbol: str, side: str, order_type: str, price: float, quantity: float) -> Dict[str, Any]:
        """
        Guarded order placement: Validates through WallexLiveSafetyGuard before hitting the API.
        """
        is_safe, reason = self.safety_guard.validate_order(
            symbol=symbol,
            side=side,
            price=price,
            quantity=quantity
        )
        if not is_safe:
            return {"success": False, "error": reason, "blocked_by_safety": True}

        return self.place_order(
            symbol=symbol,
            side=side,
            order_type=order_type,
            price=price,
            quantity=quantity
        )

    def cancel_order(self, order_id: str) -> Dict[str, Any]:
        """Cancel an open order by ID."""
        if not self.is_authenticated():
            return {"success": False, "error": "WALLEX_API_KEY is not set or invalid"}

        endpoint = f"{self.BASE_URL}/v1/account/orders/{order_id}"
        try:
            response = self.session.delete(endpoint, timeout=self.timeout)
            if response.status_code in [200, 204]:
                return {"success": True, "result": response.json() if response.text else {}}
            return {"success": False, "status_code": response.status_code, "error": response.text}
        except requests.exceptions.RequestException as e:
            return {"success": False, "error": str(e)}
