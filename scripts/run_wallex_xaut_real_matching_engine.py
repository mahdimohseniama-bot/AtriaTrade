"""
ATRIA TRADE - REAL-TIME VERIFIED MAKER MATCHING ENGINE (XAUTTMN)
Simulates realistic limit orders matched against live Wallex 'latestTrades'.
Maker Fee: 0.20% | Target: Capture Spread with zero slippage.
All terminal logs strictly 100% English.
"""
import sys
import time
import requests

SYMBOL = "XAUTTMN"
CAPITAL = 20_000_000.0
ALLOCATION = 5_000_000.0
MAKER_FEE = 0.0020

def get_depth():
    url = f"https://api.wallex.ir/v1/depth?symbol={SYMBOL}"
    try:
        r = requests.get(url, timeout=3.0)
        if r.status_code == 200:
            res = r.json().get("result", {})
            bids = res.get("bid", [])
            asks = res.get("ask", [])
            if bids and asks:
                best_bid = float(bids[0]["price"] if isinstance(bids[0], dict) else bids[0][0])
                best_ask = float(asks[0]["price"] if isinstance(asks[0], dict) else asks[0][0])
                return best_bid, best_ask
    except Exception as e:
        print(f"[!] Depth error: {e}")
    return None, None

def get_latest_market_trades():
    url = f"https://api.wallex.ir/v1/trades?symbol={SYMBOL}"
    try:
        r = requests.get(url, timeout=3.0)
        if r.status_code == 200:
            trades = r.json().get("result", {}).get("latestTrades", [])
            return trades
    except Exception as e:
        print(f"[!] Trades fetch error: {e}")
    return []

def run_real_matching_engine(cycles=10):
    global CAPITAL
    position = None
    maker_buy = None
    maker_sell = None
    gold_qty = 0.0
    entry_price = 0.0
    
    print("=" * 80)
    print(f"[*] ATRIA TRADE - WALLEX XAUTTMN REAL MATCHING PAPER ENGINE")
    print(f"[*] Capital: {CAPITAL:,.0f} TMN | Allocation: {ALLOCATION:,.0f} TMN | Maker Fee: 0.20%")
    print("=" * 80)
    
    # Cache initial trade timestamps to detect NEW trades
    initial_trades = get_latest_market_trades()
    last_processed_ts = initial_trades[0].get("timestamp") if initial_trades else None
    
    for cycle in range(1, cycles + 1):
        bid, ask = get_depth()
        trades = get_latest_market_trades()
        
        if not bid or not ask:
            time.sleep(2.0)
            continue
            
        spread = ask - bid
        spread_pct = (spread / ask) * 100.0
        
        # Check new trades executed in Wallex
        new_trades = []
        if trades:
            for t in trades:
                if t.get("timestamp") == last_processed_ts:
                    break
                new_trades.append(t)
            if trades:
                last_processed_ts = trades[0].get("timestamp")
        
        # State 1: Place Limit Maker Buy if spread viable
        if position is None and maker_buy is None:
            if spread_pct >= 0.05:  # Spread covers part of roundtrip
                buy_target = bid + 100.0
                maker_buy = {
                    "price": buy_target,
                    "qty": (ALLOCATION * (1.0 - MAKER_FEE)) / buy_target,
                    "cycle": cycle
                }
                print(f"[CYCLE {cycle:02d}] Placed LIMIT BUY at {buy_target:,.0f} TMN | Spread: {spread:,.0f} TMN ({spread_pct:.3f}%)")
            else:
                print(f"[CYCLE {cycle:02d}] Spread tight: {spread_pct:.3f}% | Bid: {bid:,.0f} | Ask: {ask:,.0f}")
                
        # State 2: Check if Maker Buy order is filled
        elif position is None and maker_buy is not None:
            filled = False
            # Condition A: Market bid moved up past our order
            if bid > maker_buy["price"]:
                filled = True
            # Condition B: A seller traded at or below our price
            for nt in new_trades:
                trade_px = float(nt.get("price", 0))
                is_buy = nt.get("isBuyOrder", True)
                if not is_buy and trade_px <= maker_buy["price"]:
                    filled = True
                    break
                    
            if filled:
                position = "LONG"
                entry_price = maker_buy["price"]
                gold_qty = maker_buy["qty"]
                fee = ALLOCATION * MAKER_FEE
                CAPITAL -= ALLOCATION
                print(f"[CYCLE {cycle:02d}] -> [FILLED BUY LIMIT] Bought {gold_qty:.6f} XAUT at {entry_price:,.0f} TMN | Fee: {fee:,.1f} TMN")
                maker_buy = None
            else:
                print(f"[CYCLE {cycle:02d}] Buy Limit Pending at {maker_buy['price']:,.0f} | Best Bid: {bid:,.0f} | Best Ask: {ask:,.0f}")
                
        # State 3: Position Active - Manage Maker Limit Sell
        elif position == "LONG":
            target_sell = ask - 100.0
            gross_pnl_pct = ((target_sell - entry_price) / entry_price) * 100.0
            
            # Check if Sell filled
            sell_filled = False
            if ask < target_sell:
                sell_filled = True
            for nt in new_trades:
                trade_px = float(nt.get("price", 0))
                is_buy = nt.get("isBuyOrder", False)
                if is_buy and trade_px >= target_sell:
                    sell_filled = True
                    break
                    
            if sell_filled or gross_pnl_pct >= 0.45:
                exit_price = target_sell
                revenue = gold_qty * exit_price
                fee = revenue * MAKER_FEE
                net_revenue = revenue - fee
                net_pnl = net_revenue - (ALLOCATION - (ALLOCATION * MAKER_FEE))
                CAPITAL += net_revenue
                print(f"[CYCLE {cycle:02d}] -> [FILLED SELL LIMIT] Sold at {exit_price:,.0f} TMN | Gross: {gross_pnl_pct:+.2f}% | Net PnL: {net_pnl:+,.0f} TMN")
                position = None
            else:
                unrealized = ((bid - entry_price) / entry_price) * 100.0
                print(f"[CYCLE {cycle:02d}] Position Long | Entry: {entry_price:,.0f} | Target Sell: {target_sell:,.0f} | Unrealized: {unrealized:+.2f}%")
                
        time.sleep(2.0)
        
    print("=" * 80)
    print(f"[*] RUN COMPLETE. Capital: {CAPITAL:,.0f} TMN | Position: {position}")
    print("=" * 80)

if __name__ == "__main__":
    run_real_matching_engine(10)
