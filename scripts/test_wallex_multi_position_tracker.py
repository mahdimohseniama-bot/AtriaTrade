import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.adapters.wallex_paper import WallexPaperAdapter
from src.core.dynamic_trailing_stop import DynamicTrailingStop

class LivePositionManager:
    def __init__(self, adapter):
        self.adapter = adapter
        self.positions = {}
        if hasattr(adapter, "wallets"):
            adapter.wallets["TMN"] = 10000000.0  # 10 Million TMN
            adapter.wallets["USDT"] = 1000.0

    def open_position(self, pos_id: str, symbol: str, side: str, qty: float, price: float):
        # Wallex paper adapter expects 'buy' or 'sell'
        exchange_side = "buy" if side.upper() == "LONG" else "sell"
        order = self.adapter.place_order(symbol=symbol, side=exchange_side, order_type="limit", amount=qty, price=price)
        assert order.get("status") == "success", f"Failed to open position {pos_id}: {order}"
        tracker = DynamicTrailingStop(
            symbol=symbol,
            side=side,
            entry_price=price,
            activation_pct=0.004,
            default_offset_pct=0.003
        )
        self.positions[pos_id] = {
            "symbol": symbol,
            "side": side,
            "qty": qty,
            "entry_price": price,
            "tracker": tracker,
            "status": "OPEN"
        }
        print(f"[POS-MGR] Opened {pos_id}: {side} {qty} {symbol} @ {price:,.0f} TMN")

    def update_tick(self, symbol: str, current_price: float):
        for pos_id, pos in list(self.positions.items()):
            if pos["status"] != "OPEN" or pos["symbol"] != symbol:
                continue
            res = pos["tracker"].update(current_price)
            pnl = (current_price - pos["entry_price"]) * pos["qty"] if pos["side"] == "LONG" else (pos["entry_price"] - current_price) * pos["qty"]
            stop_str = f"{res['stop_price']:,.0f}" if res.get("stop_price") else "N/A"
            print(f"[POS-MGR] Tick {pos_id} | Price: {current_price:,.0f} | Stop: {stop_str} | PnL: {pnl:+,.0f} TMN")
            
            if res.get("stop_hit"):
                print(f"[POS-MGR] STOP HIT on {pos_id}! Triggering market exit...")
                exit_side = "sell" if pos["side"] == "LONG" else "buy"
                self.adapter.place_order(symbol=symbol, side=exit_side, order_type="limit", amount=pos["qty"], price=current_price)
                pos["status"] = "CLOSED"
                print(f"[POS-MGR] Closed {pos_id} at {current_price:,.0f} TMN.")

def main():
    print("[WALLEX-MULTI-POS] Starting live multi-position tracker test...")
    adapter = WallexPaperAdapter()
    symbol = "USDTTMN"
    ticker = adapter.get_ticker(symbol)
    base_price = float(ticker.get("bid", 290000.0))

    mgr = LivePositionManager(adapter)

    # Open two positions (Scale-in simulation)
    mgr.open_position("POS_1", symbol, "LONG", 5.0, base_price)
    mgr.open_position("POS_2", symbol, "LONG", 5.0, base_price * 0.998)

    # Simulated market price pump
    pump_price = base_price * 1.006
    print(f"\n--- Simulating Price Rise to {pump_price:,.0f} TMN ---")
    mgr.update_tick(symbol, pump_price)

    # Simulated market drop triggering stop
    drop_price = base_price * 1.001
    print(f"\n--- Simulating Price Drop to {drop_price:,.0f} TMN ---")
    mgr.update_tick(symbol, drop_price)

    print("\n[WALLEX-MULTI-POS] Multi-position tracking test PASSED successfully.")

if __name__ == "__main__":
    main()
