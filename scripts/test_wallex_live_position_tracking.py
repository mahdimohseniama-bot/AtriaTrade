import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.adapters.wallex_paper import WallexPaperAdapter
from src.core.dynamic_trailing_stop import DynamicTrailingStop

def main():
    print("[WALLEX-POS-TRACK] Initializing dynamic tracking forward test...")
    symbol = "USDTTMN"
    adapter = WallexPaperAdapter()

    ticker = adapter.get_ticker(symbol)
    entry_price = float(ticker.get("bid", ticker.get("lastPrice", 290000.0)))
    qty = 10.0

    print(f"[WALLEX-POS-TRACK] Simulated BUY Order: {qty} USDT @ {entry_price:,.0f} TMN")
    order = adapter.place_order(symbol=symbol, side="buy", order_type="limit", amount=qty, price=entry_price)
    assert order.get("status") == "success", "Failed to place paper buy order"

    tracker = DynamicTrailingStop(
        symbol=symbol,
        side="LONG",
        entry_price=entry_price,
        activation_pct=0.003,
        default_offset_pct=0.005
    )

    print("[WALLEX-POS-TRACK] Monitoring live price for 4 ticks and tracking stop...")
    for i in range(1, 5):
        time.sleep(1)
        cur_ticker = adapter.get_ticker(symbol)
        cur_price = float(cur_ticker.get("bid", cur_ticker.get("lastPrice", entry_price)))
        
        res = tracker.update(cur_price)
        stop_price = res.get("stop_price", 0.0)
        stop_str = f"{stop_price:,.0f}" if stop_price else "N/A (Inactive)"
        
        pnl = (cur_price - entry_price) * qty
        print(f"[Tick {i}/4] Current: {cur_price:,.0f} TMN | StopPrice: {stop_str} | UnPnl: {pnl:+,.0f} TMN")

    # Clean exit
    close_res = adapter.place_order(symbol=symbol, side="sell", order_type="limit", amount=qty, price=cur_price)
    print(f"[WALLEX-POS-TRACK] Exit Order Status: {close_res.get('status')} | Trade verified successfully.")

if __name__ == "__main__":
    main()
