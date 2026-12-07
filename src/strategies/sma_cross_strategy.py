from typing import Union, List, Tuple, Optional

class SMACrossStrategy:
    def __init__(
        self,
        symbol: str = "BTCUSDT",
        fast_period: Optional[int] = None,
        slow_period: Optional[int] = None,
        short_window: int = 5,
        long_window: int = 20,
        engine: Optional[object] = None,
        quantity: float = 1.0,
        take_profit_pct: float = 0.05,
        stop_loss_pct: float = 0.02,
        **kwargs
    ):
        self.symbol = symbol
        self.short_window = fast_period if fast_period is not None else short_window
        self.long_window = slow_period if slow_period is not None else long_window
        
        if self.short_window >= self.long_window:
            raise ValueError("short_window must be less than long_window")
            
        self.engine = engine
        self.quantity = quantity
        self.take_profit_pct = take_profit_pct
        self.stop_loss_pct = stop_loss_pct
        self.prices: List[float] = []

    def get_tp_sl(self, action: str, price: float) -> Tuple[float, float]:
        if action == "BUY":
            tp = price * (1.0 + self.take_profit_pct)
            sl = price * (1.0 - self.stop_loss_pct)
            return round(tp, 4), round(sl, 4)
        elif action == "SELL":
            tp = price * (1.0 - self.take_profit_pct)
            sl = price * (1.0 + self.stop_loss_pct)
            return round(tp, 4), round(sl, 4)
        return 0.0, 0.0

    def _signal_from_series(self, series: List[float]) -> str:
        if len(series) < self.long_window:
            return "HOLD"
        
        fast_prev = sum(series[-(self.short_window + 1):-1]) / self.short_window
        fast_curr = sum(series[-self.short_window:]) / self.short_window
        slow_prev = sum(series[-(self.long_window + 1):-1]) / self.long_window
        slow_curr = sum(series[-self.long_window:]) / self.long_window

        if fast_prev <= slow_prev and fast_curr > slow_curr:
            return "BUY"
        elif fast_prev >= slow_prev and fast_curr < slow_curr:
            return "SELL"
        else:
            if fast_curr > slow_curr:
                return "BUY"
            elif fast_curr < slow_curr:
                return "SELL"
        return "HOLD"

    def generate_signal(self, data: Union[float, List[float]]) -> str:
        if isinstance(data, list):
            self.prices = list(data)
        else:
            self.prices.append(float(data))
        return self._signal_from_series(self.prices)

    def _dispatch_signal(self, signal: str, current_price: float):
        if signal not in ("BUY", "SELL"):
            return None
        tp, sl = self.get_tp_sl(signal, current_price)
        payload = {
            "strategy": "SMACrossStrategy",
            "symbol": self.symbol,
            "action": signal,
            "signal": signal,
            "side": signal,
            "price": current_price,
            "quantity": self.quantity,
            "take_profit": tp,
            "stop_loss": sl
        }
        if self.engine and hasattr(self.engine, "handle_strategy_signal"):
            return self.engine.handle_strategy_signal("SMACrossStrategy", payload)
        elif self.engine and hasattr(self.engine, "on_signal"):
            return self.engine.on_signal(payload)
        return payload

    def evaluate(self, input_data=None, tick=None, **kwargs):
        """Standard evaluation supporting tick dicts, numeric prices, and list of prices."""
        src = input_data if input_data is not None else tick
        if isinstance(src, dict):
            return self.on_tick(src)
        if src is None:
            return "HOLD"
        return self.generate_signal(src)

    def on_tick(self, tick_data: dict):
        if not isinstance(tick_data, dict):
            return None
        price = tick_data.get("price") or tick_data.get("close")
        if price is None:
            return None
        sig = self.generate_signal(float(price))
        return self._dispatch_signal(sig, float(price))
