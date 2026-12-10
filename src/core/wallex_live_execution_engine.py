"""
Wallex Live Execution Engine (Micro-capital guard + Safe execution harness).
Connects strategy signals to the WallexLiveOrderRouter.
"""
from __future__ import annotations

import logging
from decimal import Decimal
from typing import Dict, Any, Optional
from src.adapters.wallex_live_order_router import WallexLiveOrderRouter

logger = logging.getLogger("AtriaTrade.WallexLiveEngine")


class WallexLiveExecutionEngine:
    def __init__(
        self,
        router: WallexLiveOrderRouter,
        symbol: str = "USDTTMN",
        max_position_size: Decimal = Decimal("1.0"),
    ):
        self.router = router
        self.symbol = symbol.upper()
        self.max_position_size = max_position_size
        self.active_orders_history = []

    def execute_signal(
        self,
        signal_type: str,
        current_price: Decimal,
        quantity: Optional[Decimal] = None,
    ) -> Dict[str, Any]:
        """
        Executes an incoming trading signal with strict safety guards.
        signal_type: 'BUY', 'SELL', or 'HOLD'
        """
        signal_norm = signal_type.upper()
        if signal_norm == "HOLD":
            return {"status": "SKIPPED", "reason": "Signal is HOLD"}

        if signal_norm not in ("BUY", "SELL"):
            raise ValueError(f"Unknown signal: {signal_type}")

        qty = quantity if quantity is not None else self.max_position_size
        if qty > self.max_position_size:
            logger.warning("Requested qty %s exceeds cap %s. Capping.", qty, self.max_position_size)
            qty = self.max_position_size

        # Place the order via router
        order_res = self.router.place_limit_order(
            symbol=self.symbol,
            side=signal_norm,
            price=current_price,
            quantity=qty,
        )

        record = {
            "symbol": self.symbol,
            "side": signal_norm,
            "price": float(current_price),
            "quantity": float(qty),
            "result": order_res,
        }
        self.active_orders_history.append(record)
        return order_res
