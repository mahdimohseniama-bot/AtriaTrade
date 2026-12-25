"""
ATRIA TRADE - WALLEX XAUTTMN DEPTH BREAKOUT HUNTER
Detects high bid-side pressure (Ratio >= 1.30) combined with ask-side gap exhaustion.
Enters at best maker bid, places limit profit-take inside the ask vacuum.
All terminal logs strictly 100% English.
"""
import time
import requests

SYMBOL = "XAUTTMN"
CAPITAL = 20_000_000.0
ALLOCATION = 5_000_000.0
MAKER_FEE = 0.0020  # 0.20%

def get_depth_snapshot():
    url = f"https://api.wallex.ir/v1/depth?symbol={SYMBOL}"
    try:
        r = requests.get(url, timeout=3.5)
        if r.status_code == 200:
            res = r.json().get("result", {})
            bids = res.get("bid", [])[:5]
            asks = res.get("ask", [])[:5]
            
            p_bids = [{"price": float(b["price"] if isinstance(b, dict) else b[0]),
                       "qty": float(b["quantity"] if isinstance(b, dict) else b[1])} for b in bids]
            p_asks = [{"price": float(a["price"] if isinstance(a, dict) else a[0]),
                       "qty": float(a["quantity"] if isinstance(a, dict) else a[1])} for a in asks]
            return p_bids, p_asks
    except Exception as e:
        print(f"[!] Depth API error: {e}")
    return None, None

def run_breakout_hunter(cycles=12):
    global CAPITAL
    position = None
    gold_qty = 0.0
    entry_price = 0.0
    target_exit = 0.0
    maker_order = None
    
    print("=" * 80)
    print(f"[*] ATRIA TRADE - WALLEX XAUTTMN DEPTH BREAKOUT HUNTER")
    print(f"[*] Capital: {CAPITAL:,.0f} TMN | Allocation: {ALLOCATION:,.0f} TMN | Maker Fee: 0.20%")
    print("=" * 80)
    
    for cycle in range(1, cycles + 1):
        bids, asks = get_depth_snapshot()
        if not bids or not asks:
            time.sleep(2.0)
            continue
            
        top_bid = bids[0]["price"]
        top_ask = asks[0]["price"]
        
        bid_sum_val = sum(b["price"] * b["qty"] for b in bids)
        ask_sum_val = sum(a["price"] * a["qty"] for a in asks)
        ratio = bid_sum_val / (ask_sum_val + 1e-9)
        
        # Gap between Ask 1 and Ask 2
        ask_l1_val = asks[0]["price"] * asks[0]["qty"]
        ask_gap = (asks[1]["price"] - top_ask) if len(asks) > 1 else 0.0
        ask_gap_pct = (ask_gap / top_ask) * 100.0
        
        # State 1: Hunting Entry Signal
        if position is None and maker_order is None:
            # Condition: Bid pressure is strong (Ratio >= 1.30) and Ask L1 has thin resistance
            print(f"[CYCLE {cycle:02d}] Bid: {top_bid:,.0f} | Ask: {top_ask:,.0f} | Pressure Ratio: {ratio:.2f}")
            print(f"          Ask L1 Val: {ask_l1_val:,.0f} TMN | Gap to Ask L2: {ask_gap:,.0f} TMN ({ask_gap_pct:.2f}%)")
            
            if ratio >= 1.30 and ask_gap >= 1_500_000:
                # Place Maker Buy at Top Bid + 1 TMN to get priority fill
                bid_target = top_bid + 1.0
                maker_order = {
                    "price": bid_target,
                    "qty": (ALLOCATION * (1.0 - MAKER_FEE)) / bid_target,
                    "time": time.time()
                }
                print(f"          -> [TRIGGER] Bullish Imbalance + Ask Vacuum Detected!")
                print(f"          -> [MAKER ORDER] Placed LIMIT BUY at {bid_target:,.0f} TMN")
            else:
                print(f"          -> [WAIT] Conditions not met (Requires Ratio >= 1.30 and Gap >= 1.5M TMN)")
                
        # State 2: Waiting for Maker Buy Fill
        elif position is None and maker_order is not None:
            # Fill condition: Market Bid caught up or passed our price
            if top_bid >= maker_order["price"]:
                position = "LONG"
                entry_price = maker_order["price"]
                gold_qty = maker_order["qty"]
                entry_fee = ALLOCATION * MAKER_FEE
                CAPITAL -= ALLOCATION
                
                # Target is placed right into the Ask Vacuum (e.g. 50% into the gap between Ask 1 and Ask 2)
                target_exit = top_ask + (ask_gap * 0.50)
                # Ensure it covers round-trip fees (+0.40%) + min profit
                min_viable_exit = entry_price * 1.0045
                if target_exit < min_viable_exit:
                    target_exit = min_viable_exit
                    
                print(f"[CYCLE {cycle:02d}] -> [FILLED BUY LIMIT] Bought {gold_qty:.6f} XAUT at {entry_price:,.0f} TMN | Fee: {entry_fee:,.0f} TMN")
                print(f"          -> Target Exit set at: {target_exit:,.0f} TMN (Spread margin: {((target_exit-entry_price)/entry_price)*100:+.3f}%)")
                maker_order = None
            else:
                print(f"[CYCLE {cycle:02d}] Pending Limit Buy at {maker_order['price']:,.0f} TMN | Current Top Bid: {top_bid:,.0f}")
                
        # State 3: Managing Position & Target Exit
        elif position == "LONG":
            cur_pnl_pct = ((top_bid - entry_price) / entry_price) * 100.0
            
            # Check if Ask reached our limit target
            if top_ask >= target_exit or top_bid >= target_exit:
                exit_price = max(target_exit, top_bid)
                revenue = gold_qty * exit_price
                exit_fee = revenue * MAKER_FEE
                net_revenue = revenue - exit_fee
                net_pnl = net_revenue - (ALLOCATION - (ALLOCATION * MAKER_FEE))
                CAPITAL += net_revenue
                print(f"[CYCLE {cycle:02d}] -> [FILLED SELL TARGET] Sold at {exit_price:,.0f} TMN | Net PnL: {net_pnl:+,.0f} TMN ({net_pnl/ALLOCATION*100:+.2f}%)")
                position = None
            else:
                print(f"[CYCLE {cycle:02d}] IN LONG: Entry: {entry_price:,.0f} | Target: {target_exit:,.0f} | Top Ask: {top_ask:,.0f} | Unrealized: {cur_pnl_pct:+.2f}%")
                
        time.sleep(2.0)
        
    print("=" * 80)
    print(f"[*] HUNTER SESSION FINISHED. Capital: {CAPITAL:,.0f} TMN | Position: {position}")
    print("=" * 80)

if __name__ == "__main__":
    run_breakout_hunter(12)
