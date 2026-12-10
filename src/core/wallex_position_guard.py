import logging
from dataclasses import dataclass
from typing import Optional, Tuple

logger = logging.getLogger("WallexPositionGuard")

@dataclass
class PositionState:
    symbol: str
    entry_price: float
    amount: float
    is_open: bool = True

class WallexPositionGuard:
    def __init__(self, stop_loss_pct: float = 0.015, take_profit_pct: float = 0.02):
        self.stop_loss_pct = stop_loss_pct
        self.take_profit_pct = take_profit_pct
        self.current_position: Optional[PositionState] = None

    def can_open_position(self) -> bool:
        return self.current_position is None or not self.current_position.is_open

    def register_entry(self, symbol: str, entry_price: float, amount: float) -> None:
        self.current_position = PositionState(symbol=symbol, entry_price=entry_price, amount=amount, is_open=True)
        logger.info(f"Position opened: {symbol} | Qty: {amount} | Price: {entry_price}")

    def evaluate_tick(self, current_price: float) -> Tuple[bool, str, float]:
        """
        Returns: (should_close, reason, pnl_pct)
        """
        if not self.current_position or not self.current_position.is_open:
            return False, "NO_ACTIVE_POSITION", 0.0

        pnl_pct = (current_price - self.current_position.entry_price) / self.current_position.entry_price

        if pnl_pct <= -self.stop_loss_pct:
            return True, "STOP_LOSS", pnl_pct
        elif pnl_pct >= self.take_profit_pct:
            return True, "TAKE_PROFIT", pnl_pct

        return False, "HOLD", pnl_pct

    def register_exit(self) -> None:
        if self.current_position:
            self.current_position.is_open = False
            logger.info(f"Position closed for {self.current_position.symbol}")
