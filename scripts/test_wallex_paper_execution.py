import sys
from pathlib import Path
from decimal import Decimal

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.adapters.wallex_paper import WallexPaperAdapter

def run_test():
    print("[WALLEX-PAPER-EXEC] Initializing execution pipeline test...")
    symbol = "USDTTMN"
    adapter = WallexPaperAdapter()

    # 1. Fetch live ticker
    ticker = adapter.get_ticker(symbol)
    last_price = Decimal(str(ticker.get("last", ticker.get("last_price", 290250))))
    print(f"[WALLEX-PAPER-EXEC] Live Ticker: {last_price} TMN")

    # 2. Check initial balances
    initial_balances = adapter.get_all_balances()
    print(f"[WALLEX-PAPER-EXEC] Initial Balances: {initial_balances}")

    # 3. Simulate buy order at current best ask using place_order and amount
    ask_price = Decimal(str(ticker.get("ask", ticker.get("askPrice", 290253))))
    qty = 10.0 # 10 USDT
    print(f"[WALLEX-PAPER-EXEC] Placing paper BUY order: {qty} {symbol} @ {ask_price} TMN...")

    order_result = adapter.place_order(
        symbol=symbol,
        side="buy",
        order_type="limit",
        amount=qty,
        price=float(ask_price)
    )
    print(f"[WALLEX-PAPER-EXEC] Order Response: {order_result}")

    # 4. Check balances after execution
    updated_balances = adapter.get_all_balances()
    print(f"[WALLEX-PAPER-EXEC] Updated Balances: {updated_balances}")
    print("[WALLEX-PAPER-EXEC] Order execution pipeline test complete.")

if __name__ == "__main__":
    run_test()
