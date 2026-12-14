import time
import logging
from typing import Dict, Any, Optional
from src.exchange.adapters.wallex_live import WallexLiveClient
from src.exchange.adapters.wallex_safety_guard import WallexLiveSafetyGuard

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger("WallexLiveRunner")

class WallexLiveRunner:
    """
    Orchestrates live micro-capital trading execution on Wallex.
    Features state synchronization, tick loop, strict safety guardrails, and graceful halts.
    """
    def __init__(
        self,
        client: Optional[WallexLiveClient] = None,
        symbol: str = "BTCTM",
        interval_seconds: int = 5,
        max_order_toman: float = 1_000_000.0,
        max_daily_loss_toman: float = 300_000.0
    ):
        self.symbol = symbol
        self.interval_seconds = interval_seconds
        self.safety_guard = WallexLiveSafetyGuard(
            max_order_value_toman=max_order_toman,
            max_daily_loss_toman=max_daily_loss_toman
        )
        self.client = client or WallexLiveClient(safety_guard=self.safety_guard)
        self.is_running = False
        self.active_position: Optional[Dict[str, Any]] = None
        self.executed_trades_count = 0

    def get_latest_market_snapshot(self) -> Dict[str, Any]:
        """Fetch current best bid/ask and spread from live orderbook."""
        ob = self.client.get_order_book(self.symbol)
        if not ob.get("success"):
            logger.warning(f"Failed to fetch orderbook: {ob.get('error')}")
            return {"valid": False}

        result = ob.get("result", {})
        bids = result.get("bid", [])
        asks = result.get("ask", [])

        if not bids or not asks:
            return {"valid": False}

        best_bid = float(bids[0]["price"])
        best_ask = float(asks[0]["price"])
        spread_pct = ((best_ask - best_bid) / best_bid) * 100.0

        return {
            "valid": True,
            "best_bid": best_bid,
            "best_ask": best_ask,
            "mid_price": (best_bid + best_ask) / 2.0,
            "spread_pct": spread_pct
        }

    def evaluate_and_execute_signal(self, signal: str, market_data: Dict[str, Any], target_capital_toman: float) -> Dict[str, Any]:
        """
        Evaluate signal against current portfolio state and execute safely.
        """
        if not market_data.get("valid"):
            return {"executed": False, "reason": "Invalid market snapshot"}

        if signal == "BUY" and self.active_position is None:
            price = market_data["best_ask"]
            quantity = target_capital_toman / price
            
            # Round quantity to safe precision (e.g. 6 decimals for crypto)
            quantity = round(quantity, 6)

            order_res = self.client.safe_place_order(
                symbol=self.symbol,
                side="buy",
                order_type="limit",
                price=price,
                quantity=quantity
            )

            if order_res.get("success"):
                self.active_position = {
                    "symbol": self.symbol,
                    "entry_price": price,
                    "quantity": quantity,
                    "timestamp": time.time()
                }
                self.executed_trades_count += 1
                logger.info(f"BUY order executed successfully: {quantity} {self.symbol} @ {price:,.0f} TM")
                return {"executed": True, "side": "buy", "price": price, "quantity": quantity}
            else:
                logger.warning(f"BUY order failed: {order_res.get('error')}")
                return {"executed": False, "reason": order_res.get("error")}

        elif signal == "SELL" and self.active_position is not None:
            price = market_data["best_bid"]
            quantity = self.active_position["quantity"]

            order_res = self.client.safe_place_order(
                symbol=self.symbol,
                side="sell",
                order_type="limit",
                price=price,
                quantity=quantity
            )

            if order_res.get("success"):
                entry_price = self.active_position["entry_price"]
                pnl_toman = (price - entry_price) * quantity
                if pnl_toman < 0:
                    self.safety_guard.record_loss(abs(pnl_toman))

                logger.info(f"SELL order executed successfully: PnL = {pnl_toman:+,.0f} TM")
                self.active_position = None
                self.executed_trades_count += 1
                return {"executed": True, "side": "sell", "price": price, "pnl_toman": pnl_toman}
            else:
                logger.warning(f"SELL order failed: {order_res.get('error')}")
                return {"executed": False, "reason": order_res.get("error")}

        return {"executed": False, "reason": "No actionable trigger"}

    def stop(self) -> None:
        self.is_running = False
        logger.info("WallexLiveRunner stopped gracefully.")
