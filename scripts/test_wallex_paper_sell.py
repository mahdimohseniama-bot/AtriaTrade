import sys
from pathlib import Path
from decimal import Decimal

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.adapters.wallex_paper import WallexPaperAdapter

def run_test():
    print("[WALLEX-PAPER-SELL] Initializing paper SELL test on live market...")
    symbol = "USDTTMN"
    adapter = WallexPaperAdapter()

    ticker = adapter.get_ticker(symbol)
    bid_price = Decimal(str(ticker.get("bid", ticker.get("bidPrice", 290250))))
    print(f"[WALLEX-PAPER-SELL] Best Bid: {bid_price} TMN")

    initial_balances = adapter.get_all_balances()
    print(f"[WALLEX-PAPER-SELL] Balances Before Sell: {initial_balances}")

    qty = 10.0 # Sell 10 USDT
    print(f"[WALLEX-PAPER-SELL] Placing paper SELL order: {qty} {symbol} @ {bid_price} TMN...")

    order_result = adapter.place_order(
        symbol=symbol,
        side="sell",
        order_type="limit",
        amount=qty,
        price=float(bid_price)
    )
    print(f"[WALLEX-PAPER-SELL] Order Response: {order_result}")

    updated_balances = adapter.get_all_balances()
    print(f"[WALLEX-PAPER-SELL] Balances After Sell: {updated_balances}")
    print("[WALLEX-PAPER-SELL] Paper SELL test complete.")

if __name__ == "__main__":
    run_test()
