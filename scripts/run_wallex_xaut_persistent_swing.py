"""
ATRIA TRADE - WALLEX XAUTTMN PERSISTENT SWING & TAKE-PROFIT ENGINE
Actively manages open positions, tracks real-time market depth,
and executes maker limit exits targeting net fee-adjusted profit.
All terminal logs strictly 100% English.
"""
import time
import requests

SYMBOL = "XAUTTMN"
TOTAL_CAPITAL = 20_000_000.0
ALLOCATION = 5_000_000.0
MAKER_FEE = 0.0020  # 0.20%

def get_depth():
    url = f"https://api.wallex.ir/v1/depth?symbol={SYMBOL}"
    try:
        r = requests.get(url, timeout=3.5)
        if r.status_code == 200:
            res = r.json().get("result", {})
            bids = res.get("bid", [])[:5]
            asks = res.get("ask", [])[:5]
            if bids and asks:
                top_bid = float(bids[0]["price"] if isinstance(bids[0], dict) else bids[0][0])
                top_ask = float(asks[0]["price"] if isinstance(asks[0], dict) else asks[0][0])
                bid_vol = sum(float(b["price"] if isinstance(b, dict) else b[0]) * float(b["quantity"] if isinstance(b, dict) else b[1]) for b in bids)
                ask_vol = sum(float(a["price"] if isinstance(a, dict) else a[0]) * float(a["quantity"] if isinstance(a, dict) else a[1]) for a in asks)
                ratio = bid_vol / (ask_vol + 1e-9)
                return top_bid, top_ask, ratio
    except Exception as e:
        print(f"[!] Depth API error: {e}")
    return None, None, None

def run_persistent_engine(cycles=30, initial_position="LONG", initial_entry=1_061_131_809.0):
    cash = TOTAL_CAPITAL - ALLOCATION if initial_position == "LONG" else TOTAL_CAPITAL
    position = initial_position
    entry_price = initial_entry
    gold_qty = (ALLOCATION * (1.0 - MAKER_FEE)) / entry_price if initial_position == "LONG" else 0.0
    pending_buy = None
    trades = 0
    total_net_pnl = 0.0
    
    # Target: 0.40% round-trip fee + 0.15% net profit = 0.55% gross move
    min_exit_target = entry_price * 1.0055 if position == "LONG" else 0.0
    
    print("=" * 80)
    print(f"[*] ATRIA TRADE - WALLEX XAUTTMN PERSISTENT SWING ENGINE")
    print(f"[*] Capital: {TOTAL_CAPITAL:,.0f} TMN | Allocation: {ALLOCATION:,.0f} TMN | Fee: 0.20%")
    if position == "LONG":
        print(f"[*] Existing Long: {gold_qty:.6f} XAUT @ {entry_price:,.0f} TMN | Target: {min_exit_target:,.0f} TMN")
    print("=" * 80)
    
    for cycle in range(1, cycles + 1):
        bid, ask, ratio = get_depth()
        if not bid or not ask:
            time.sleep(2.0)
            continue
            
        spread = ask - bid
        spread_pct = (spread / ask) * 100.0
        
        # Scenario A: In Open Long Position
        if position == "LONG":
            cur_gross_pct = ((ask - entry_price) / entry_price) * 100.0
            bid_gross_pct = ((bid - entry_price) / entry_price) * 100.0
            unrealized_tmn = (gold_qty * bid) - (ALLOCATION * (1.0 - MAKER_FEE))
            
            print(f"[CYCLE {cycle:02d}] Bid: {bid:,.0f} | Ask: {ask:,.0f} | Spread: {spread:,.0f} ({spread_pct:.3f}%) | Ratio: {ratio:.2f}")
            print(f"          -> [IN LONG] Entry: {entry_price:,.0f} | Target: {min_exit_target:,.0f} | Unrealized: {bid_gross_pct:+.2f}% ({unrealized_tmn:+,.0f} TMN)")
            
            # Check Take-Profit Trigger (Ask reached our maker exit or Bid pumped past it)
            if ask >= min_exit_target or bid >= min_exit_target:
                exit_price = max(min_exit_target, bid)
                gross_proceeds = gold_qty * exit_price
                exit_fee = gross_proceeds * MAKER_FEE
                net_proceeds = gross_proceeds - exit_fee
                net_pnl = net_proceeds - ALLOCATION
                cash += net_proceeds
                total_net_pnl += net_pnl
                trades += 1
                position = None
                print(f"          -> [TAKE-PROFIT EXECUTED] Sold {gold_qty:.6f} XAUT at {exit_price:,.0f} TMN")
                print(f"          -> Net PnL: {net_pnl:+,.0f} TMN ({net_pnl/ALLOCATION*100:+.2f}%) | Total Net: {total_net_pnl:+,.0f} TMN")
            # Dynamic Stop-Loss Safeguard (-0.40%)
            elif bid_gross_pct <= -0.40:
                exit_price = bid
                gross_proceeds = gold_qty * exit_price
                exit_fee = gross_proceeds * MAKER_FEE
                net_proceeds = gross_proceeds - exit_fee
                net_pnl = net_proceeds - ALLOCATION
                cash += net_proceeds
                total_net_pnl += net_pnl
                trades += 1
                position = None
                print(f"          -> [STOP-LOSS EXECUTED] Sold at {exit_price:,.0f} TMN | Net PnL: {net_pnl:+,.0f} TMN")
                
        # Scenario B: No Position, Hunting Entry
        elif position is None and pending_buy is None:
            print(f"[CYCLE {cycle:02d}] Bid: {bid:,.0f} | Ask: {ask:,.0f} | Spread: {spread:,.0f} | Ratio: {ratio:.2f}")
            if ratio >= 1.50:
                buy_target = bid + 1.0
                pending_buy = {
                    "price": buy_target,
                    "qty": (ALLOCATION * (1.0 - MAKER_FEE)) / buy_target
                }
                print(f"          -> [SIGNAL] Ratio {ratio:.2f} >= 1.50. Maker Buy placed at {buy_target:,.0f} TMN")
            else:
                print(f"          -> [WAIT] Waiting for Imbalance Ratio >= 1.50")
                
        # Scenario C: Pending Buy Order Active
        elif position is None and pending_buy is not None:
            if bid >= pending_buy["price"]:
                position = "LONG"
                entry_price = pending_buy["price"]
                gold_qty = pending_buy["qty"]
                cash -= ALLOCATION
                min_exit_target = entry_price * 1.0055
                print(f"[CYCLE {cycle:02d}] -> [BUY FILLED] Entry: {entry_price:,.0f} TMN | Target: {min_exit_target:,.0f} TMN")
                pending_buy = None
            elif bid < (pending_buy["price"] - 60_000):
                print(f"[CYCLE {cycle:02d}] -> [ORDER CANCELLED] Market bid retreated below {pending_buy['price']:,.0f} TMN")
                pending_buy = None
            else:
                print(f"[CYCLE {cycle:02d}] -> [ORDER PENDING] Waiting for fill at {pending_buy['price']:,.0f} TMN (Current Bid: {bid:,.0f})")
                
        time.sleep(2.0)
        
    final_equity = cash + ((gold_qty * bid) if position == "LONG" else 0.0)
    print("=" * 80)
    print(f"[*] SESSION COMPLETE. Closed Trades: {trades} | Net PnL: {total_net_pnl:+,.0f} TMN")
    print(f"[*] Final Equity: {final_equity:,.0f} TMN | Position Status: {position}")
    print("=" * 80)

if __name__ == "__main__":
    run_persistent_engine(cycles=30, initial_position="LONG", initial_entry=1_061_131_809.0)
