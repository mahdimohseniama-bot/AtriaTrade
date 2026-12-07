from typing import Dict, Any, Optional
from src.adapters.wallex_paper import WallexPaperAdapter
from src.core.paper_live_runner import PaperTradingLiveRunner

class WallexPaperBridge:
    def __init__(self, runner: PaperTradingLiveRunner, adapter: WallexPaperAdapter, default_symbol: str = "BTCUSDT"):
        self.runner = runner
        self.adapter = adapter
        self.default_symbol = default_symbol
        self.last_order_amount: float = 0.0

    def sync_market_price(self, symbol: str, price: float) -> None:
        self.adapter.set_market_price(symbol, price)

    def on_candle(self, candle: Dict[str, Any]) -> None:
        self.runner.ingest_candle(candle)
        close_price = float(candle["close"])
        self.sync_market_price(self.default_symbol, close_price)

    def execute_signal(self, signal: Dict[str, Any], candle: Dict[str, Any], fixed_qty: Optional[float] = None) -> Dict[str, Any]:
        side = signal.get("side", "").upper()
        symbol = signal.get("symbol", self.default_symbol)
        price = float(signal.get("price", candle.get("close", 0.0)))
        
        self.sync_market_price(symbol, price)
        runner_res = self.runner.process_signal(signal, candle)
        adapter_res = None

        if runner_res.get("status") == "FILLED" and side == "BUY":
            qty = fixed_qty if fixed_qty is not None else round((self.runner.balance * 0.1) / price, 6)
            self.last_order_amount = qty
            adapter_res = self.adapter.place_order(
                symbol=symbol,
                side="buy",
                order_type="limit",
                amount=qty,
                price=price
            )
        elif runner_res.get("status") == "CLOSED" and side == "SELL":
            qty = fixed_qty if fixed_qty is not None else self.last_order_amount
            adapter_res = self.adapter.place_order(
                symbol=symbol,
                side="sell",
                order_type="limit",
                amount=qty,
                price=price
            )
            self.last_order_amount = 0.0

        return {
            "runner_result": runner_res,
            "adapter_result": adapter_res
        }

    def get_summary(self) -> Dict[str, Any]:
        return {
            "runner_balance": self.runner.balance,
            "runner_open_positions": len(self.runner.open_positions),
            "adapter_usdt": self.adapter.get_balance("usdt"),
            "adapter_btc": self.adapter.get_balance("btc")
        }
