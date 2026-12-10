"""
Wallex Live Order Router with Correct Official Endpoints (/v1/account/orders).
Enforces micro-lot limits and strict idempotency handling.
"""
from __future__ import annotations

import json
import logging
import os
import time
import urllib.request
import urllib.error
from decimal import Decimal
from typing import Dict, Any, Optional, List

logger = logging.getLogger("AtriaTrade.WallexLiveOrderRouter")


class WallexLiveOrderRouter:
    WALLEX_BASE_URL = "https://api.wallex.ir"

    def __init__(
        self,
        api_key: Optional[str] = None,
        max_order_tmn_budget: Decimal = Decimal("350000.0"),
        dry_run_override: bool = False,
    ):
        self.api_key = api_key or os.getenv("WALLEX_API_KEY", "")
        self.max_order_tmn_budget = max_order_tmn_budget
        self.dry_run_override = dry_run_override

        if not self.api_key and not self.dry_run_override:
            raise ValueError("WALLEX_API_KEY is required for live order routing.")

    def _build_headers(self) -> Dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "x-api-key": self.api_key,
            "User-Agent": "AtriaTrade-Engine/2.0-Core",
        }

    def validate_microlot_safety(self, price: Decimal, quantity: Decimal) -> bool:
        notional_tmn = price * quantity
        if notional_tmn > self.max_order_tmn_budget:
            raise ValueError(
                f"Safety Violation: Order value {notional_tmn:.2f} TMN exceeds max microlot limit of {self.max_order_tmn_budget:.2f} TMN"
            )
        if quantity <= Decimal("0"):
            raise ValueError("Quantity must be greater than zero.")
        return True

    def get_open_orders(self, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        if self.dry_run_override:
            return []

        url = f"{self.WALLEX_BASE_URL}/v1/account/openOrders"
        if symbol:
            url += f"?symbol={symbol.upper()}"

        req = urllib.request.Request(url, headers=self._build_headers(), method="GET")
        try:
            with urllib.request.urlopen(req, timeout=5) as response:
                if response.getcode() == 200:
                    payload = json.loads(response.read().decode("utf-8"))
                    result = payload.get("result", {})
                    return result.get("orders", []) if isinstance(result, dict) else []
        except Exception as exc:
            logger.warning("Could not fetch open orders: %s", exc)
        return []

    def place_limit_order(
        self,
        symbol: str,
        side: str,
        price: Decimal,
        quantity: Decimal,
        client_order_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        side_norm = side.upper()
        if side_norm not in ("BUY", "SELL"):
            raise ValueError(f"Invalid side: {side}")

        self.validate_microlot_safety(price, quantity)
        cid = client_order_id or f"atria_{int(time.time() * 1000)}"

        payload = {
            "symbol": symbol.upper(),
            "type": "LIMIT",
            "side": side_norm,
            "price": str(price),
            "quantity": str(quantity),
            "client_id": cid,
        }

        if self.dry_run_override:
            logger.info("DRY-RUN Order Intercepted: %s", payload)
            return {
                "success": True,
                "order_id": f"sim_{cid}",
                "client_id": cid,
                "status": "ACCEPTED_MOCK",
                "symbol": symbol.upper(),
                "side": side_norm,
                "price": str(price),
                "quantity": str(quantity),
            }

        endpoint = f"{self.WALLEX_BASE_URL}/v1/account/orders"
        req = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers=self._build_headers(),
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=5) as response:
                status_code = response.getcode()
                raw_body = response.read().decode("utf-8")
                data = json.loads(raw_body)
                return {
                    "success": status_code in (200, 201),
                    "raw_response": data,
                    "client_id": cid,
                }
        except urllib.error.HTTPError as e:
            err_msg = e.read().decode("utf-8") if e.fp else str(e)
            logger.error("Wallex HTTP Error %d: %s", e.code, err_msg)
            return {
                "success": False,
                "error_code": e.code,
                "error_details": err_msg,
                "client_id": cid,
            }
        except urllib.error.URLError as uerr:
            logger.error("Network timeout/drop during order submit: %s", uerr)
            open_orders = self.get_open_orders(symbol)
            for order in open_orders:
                if order.get("clientOrderId") == cid or order.get("client_id") == cid:
                    return {
                        "success": True,
                        "recovered_via_open_orders": True,
                        "order_id": order.get("id"),
                        "client_id": cid,
                        "status": "RECOVERED_PLACED",
                    }
            return {
                "success": False,
                "error_code": -1,
                "error_details": f"Network dropped: {uerr}",
                "client_id": cid,
            }
