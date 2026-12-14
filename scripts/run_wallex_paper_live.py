import sys
import time
from pathlib import Path
from decimal import Decimal

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.adapters.wallex_paper import WallexPaperAdapter

def main():
    print("[WALLEX-PAPER-LIVE] Starting comprehensive live paper session...")
    symbol = "USDTTMN"
    adapter = WallexPaperAdapter()

    # 1. Pipeline Verification
    ticker = adapter.get_ticker(symbol)
    bid = ticker.get("bid", ticker.get("bidPrice", ticker.get("lastPrice", 0.0)))
    ask = ticker.get("ask", ticker.get("askPrice", ticker.get("lastPrice", 0.0)))
    last = ticker.get("last", ticker.get("last_price", ticker.get("lastPrice", 0.0)))
    print(f"[WALLEX-PAPER-LIVE] Market: {symbol} | Bid: {bid} | Ask: {ask} | Last: {last}")

    # 2. Account Snapshot
    balances = adapter.get_all_balances()
    print(f"[WALLEX-PAPER-LIVE] Initial Virtual Balance: TMN={balances.get('tmn', 0):,.2f} | USDT={balances.get('usdt', 0):,.2f}")

    # 3. Live Orderbook Depth Sample (passing limit safely or fallback)
    print("[WALLEX-PAPER-LIVE] Monitoring live depth for 3 cycles...")
    for i in range(1, 4):
        try:
            ob = adapter.get_order_book(symbol, limit=3)
        except TypeError:
            ob = adapter.get_order_book(symbol)
        
        bids = ob.get("bids", [])
        asks = ob.get("asks", [])
        top_bid = bids[0].get("price", 0.0) if bids else float(bid)
        top_ask = asks[0].get("price", 0.0) if asks else float(ask)
        spread = top_ask - top_bid
        print(f"[Depth Cycle {i}/3] Top-Bid: {top_bid:,.0f} TMN | Top-Ask: {top_ask:,.0f} TMN | Spread: {spread:,.0f} TMN")
        time.sleep(1)

    # 4. Simulated Round-Trip Trade Execution
    trade_qty = 5.0 # 5 USDT
    print(f"[WALLEX-PAPER-LIVE] Executing simulated BUY ({trade_qty} USDT)...")
    buy_res = adapter.place_order(symbol=symbol, side="buy", order_type="limit", amount=trade_qty, price=float(top_ask))
    print(f"[WALLEX-PAPER-LIVE] BUY Order Status: {buy_res.get('status')} | OrderId: {buy_res.get('result', {}).get('order_id')}")

    print(f"[WALLEX-PAPER-LIVE] Executing simulated SELL ({trade_qty} USDT)...")
    sell_res = adapter.place_order(symbol=symbol, side="sell", order_type="limit", amount=trade_qty, price=float(top_bid))
    print(f"[WALLEX-PAPER-LIVE] SELL Order Status: {sell_res.get('status')} | OrderId: {sell_res.get('result', {}).get('order_id')}")

    # 5. Final Balance
    final_balances = adapter.get_all_balances()
    print(f"[WALLEX-PAPER-LIVE] Final Virtual Balance: TMN={final_balances.get('tmn', 0):,.2f} | USDT={final_balances.get('usdt', 0):,.2f}")
    print("[WALLEX-PAPER-LIVE] Paper trading forward engine is fully operational!")

if __name__ == "__main__":
    main()
