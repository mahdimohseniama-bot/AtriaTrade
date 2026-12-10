import logging
from typing import Dict, Any, Optional
from src.adapters.paper_factory import PaperExchangeFactory
from src.core.wallex_position_guard import WallexPositionGuard

logger = logging.getLogger("WallexPaperLiveRunner")

class WallexPaperLiveRunner:
    def __init__(
        self,
        symbol: str = "USDTTMN",
        trade_amount: float = 1.0,
        stop_loss_pct: float = 0.015,
        take_profit_pct: float = 0.02,
        initial_balances: Optional[Dict[str, float]] = None
    ):
        self.symbol = symbol
        self.trade_amount = trade_amount
        if initial_balances is None:
            initial_balances = {"tmn": 20_000_000.0, "usdt": 100.0}
        self.adapter = PaperExchangeFactory.create_adapter("wallex", initial_balances=initial_balances)
        self.guard = WallexPositionGuard(stop_loss_pct=stop_loss_pct, take_profit_pct=take_profit_pct)

    def process_tick(self, current_price: float, signal: Optional[str] = None) -> Dict[str, Any]:
        """
        Process incoming market price tick and manage position lifecycle.
        Syncs current tick price to paper adapter for realistic execution.
        """
        # Synchronize paper market price with the incoming tick
        if hasattr(self.adapter, "market_prices"):
            sym = self.adapter.normalize_symbol(self.symbol)
            self.adapter.market_prices[sym] = float(current_price)

        # 1. Check existing position exit conditions
        should_close, reason, pnl_pct = self.guard.evaluate_tick(current_price)
        if should_close:
            logger.info(f"Triggering {reason} exit at {current_price} | PnL: {pnl_pct * 100:.2f}%")
            order = self.adapter.place_order(
                symbol=self.symbol,
                side="SELL",
                order_type="MARKET",
                amount=self.trade_amount,
                price=current_price
            )
            self.guard.register_exit()
            return {"action": "EXIT", "reason": reason, "pnl_pct": pnl_pct, "order": order}

        # 2. Check position entry conditions
        if signal == "BUY" and self.guard.can_open_position():
            logger.info(f"Signal BUY accepted. Opening position at {current_price}")
            order = self.adapter.place_order(
                symbol=self.symbol,
                side="BUY",
                order_type="MARKET",
                amount=self.trade_amount,
                price=current_price
            )
            self.guard.register_entry(symbol=self.symbol, amount=self.trade_amount, entry_price=current_price)
            return {"action": "ENTRY", "order": order}

        return {"action": "HOLD"}
