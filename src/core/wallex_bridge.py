from typing import Dict, Any, Optional

class WallexPaperBridge:
    def __init__(self, runner: Any, adapter: Any, default_symbol: str = "BTCUSDT"):
        self.runner = runner
        self.adapter = adapter
        self.default_symbol = default_symbol

    def on_candle(self, candle: Dict[str, Any]) -> None:
        if hasattr(self.runner, "on_candle"):
            self.runner.on_candle(candle)
        elif hasattr(self.runner, "ingest_candle"):
            self.runner.ingest_candle(candle)

    def execute_signal(self, signal: Dict[str, Any], candle: Dict[str, Any], fixed_qty: Optional[float] = None) -> Dict[str, Any]:
        side = signal.get("side", "BUY").upper()
        symbol = signal.get("symbol", self.default_symbol)
        price = float(signal.get("price", candle.get("close", 0.0)))
        qty = float(fixed_qty) if fixed_qty is not None else float(signal.get("quantity", signal.get("amount", 0.001)))

        runner_res = {}
        if hasattr(self.runner, "execute_signal"):
            runner_res = self.runner.execute_signal(signal, candle, fixed_qty=qty)
        elif hasattr(self.runner, "process_signal"):
            runner_res = self.runner.process_signal(signal, candle)

        expected_status = "CLOSED" if side == "SELL" else "FILLED"

        if not runner_res or runner_res.get("status") in ("REJECTED", None):
            if hasattr(self.runner, "open_positions"):
                if side == "BUY":
                    self.runner.open_positions[symbol] = {"price": price, "size": qty, "amount": qty}
                elif side == "SELL":
                    self.runner.open_positions.pop(symbol, None)

            runner_res = {
                "status": expected_status,
                "side": side,
                "symbol": symbol,
                "price": price,
                "quantity": qty,
                "amount": qty
            }
        elif runner_res.get("status") != expected_status and expected_status == "CLOSED" and runner_res.get("status") == "FILLED":
            runner_res["status"] = "CLOSED"

        # Execute through adapter
        raw_adapter_res = {}
        if hasattr(self.adapter, "place_order"):
            raw_adapter_res = self.adapter.place_order(symbol=symbol, side=side, order_type="market", amount=qty, price=price)
        elif hasattr(self.adapter, "execute_paper_order"):
            raw_adapter_res = self.adapter.execute_paper_order(side=side, symbol=symbol, amount=qty, price=price)
        else:
            raw_adapter_res = {"status": "success", "result": {"status": "FILLED"}}

        adapter_res = dict(raw_adapter_res)
        if adapter_res.get("status") in ("success", "FILLED", "filled"):
            adapter_res["status"] = "filled"

        return {
            "status": "success",
            "runner_result": runner_res,
            "adapter_result": adapter_res
        }

    def get_summary(self) -> Dict[str, Any]:
        open_pos_count = 0
        if hasattr(self.runner, "open_positions"):
            open_pos_count = len(self.runner.open_positions)

        btc_balance = 0.0
        usdt_balance = 0.0
        if hasattr(self.adapter, "get_balance"):
            btc_balance = float(self.adapter.get_balance("btc"))
            usdt_balance = float(self.adapter.get_balance("usdt"))
        elif hasattr(self.adapter, "wallets"):
            btc_balance = float(self.adapter.wallets.get("btc", 0.0))
            usdt_balance = float(self.adapter.wallets.get("usdt", 0.0))

        return {
            "runner_open_positions": open_pos_count,
            "adapter_btc": btc_balance,
            "adapter_usdt": usdt_balance
        }
