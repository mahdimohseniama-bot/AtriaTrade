from typing import Dict, Any, Tuple

class WallexLiveSafetyGuard:
    """
    Strict safety and risk filter for live trading on Wallex with micro capital.
    Prevents erroneous large orders, validates limits, and manages daily loss constraints.
    """
    MIN_ORDER_VALUE_TOMAN = 100_000.0        # Wallex minimum order is ~100k Toman
    DEFAULT_MAX_ORDER_VALUE_TOMAN = 1_500_000.0  # Conservative cap for micro-capital stage
    DEFAULT_MAX_DAILY_LOSS_TOMAN = 500_000.0     # Max acceptable loss per day

    def __init__(
        self,
        max_order_value_toman: float = DEFAULT_MAX_ORDER_VALUE_TOMAN,
        max_daily_loss_toman: float = DEFAULT_MAX_DAILY_LOSS_TOMAN,
        kill_switch_enabled: bool = False
    ):
        self.max_order_value_toman = max_order_value_toman
        self.max_daily_loss_toman = max_daily_loss_toman
        self.kill_switch_enabled = kill_switch_enabled
        self.realized_loss_today = 0.0

    def trigger_kill_switch(self, reason: str = "Manual emergency halt") -> None:
        self.kill_switch_enabled = True

    def reset_kill_switch(self) -> None:
        self.kill_switch_enabled = False

    def record_loss(self, loss_amount: float) -> None:
        if loss_amount > 0:
            self.realized_loss_today += loss_amount
            if self.realized_loss_today >= self.max_daily_loss_toman:
                self.trigger_kill_switch(reason="Max daily loss limit reached")

    def validate_order(
        self,
        symbol: str,
        side: str,
        price: float,
        quantity: float
    ) -> Tuple[bool, str]:
        """
        Validates whether a live order complies with capital safety rules.
        Returns (is_valid, reason).
        """
        if self.kill_switch_enabled:
            return False, "Order rejected: Safety kill-switch is ACTIVE"

        if price <= 0 or quantity <= 0:
            return False, "Order rejected: Price and quantity must be positive"

        # Calculate estimated order value in Toman
        order_value_toman = price * quantity

        if order_value_toman < self.MIN_ORDER_VALUE_TOMAN:
            return (
                False,
                f"Order rejected: Order value {order_value_toman:,.0f} TM is below minimum {self.MIN_ORDER_VALUE_TOMAN:,.0f} TM"
            )

        if order_value_toman > self.max_order_value_toman:
            return (
                False,
                f"Order rejected: Order value {order_value_toman:,.0f} TM exceeds safe micro-capital cap {self.max_order_value_toman:,.0f} TM"
            )

        return True, "Order approved by Safety Guard"
