"""
ATRIA TRADE - WALLEX XAUTTMN TREND-FLOW MICRO-SWING ENGINE
Combines Real-Time Order Flow Imbalance with Tick Trend Momentum.
Targets Net Profit >= +0.15% (Gross >= +0.55%) after deducting 0.40% round-trip maker fees.
All terminal logs strictly 100% English.
"""
import time
import requests

SYMBOL = "XAUTTMN"
CAPITAL = 20_000_000.0
ALLOCATION = 5_000_000.0
MAKER_FEE = 0.0020  # 0.20%

def get_market_state():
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
        print(f"[!] API error: {e}")
    return None, None, None

def run_trend_swing_engine(cycles=15):
    global CAPITAL
    position = None
    gold_qty = 0.0
    entry_price = 0.0
    prev_bid = None
    pending_buy = None
    trades_count = 0
    total_net_profit = 0.0
    
    print("=" * 80)
    print(f"[*] ATRIA TRADE - WALLEX XAUTTMN TREND-FLOW SWING ENGINE")
    print(f"[*] Capital: {CAPITAL:,.0f} TMN | Allocation: {ALLOCATION:,.0f} TMN | Maker Fee: 0.20%")
    print(f"[*] Net Target: +0.15% (Gross: +0.55%) | Stop-Loss: -0.35%")
    print("=" * 80)
    
    for cycle in range(1, cycles + 1):
        bid, ask, ratio = get_market_state()
        if not bid or not ask:
            time.sleep(2.0)
            continue
            
        spread = ask - bid
        spread_pct = (spread / ask) * 100.0
        
        # Detect Bid Momentum (Higher Lows)
        bid_change = (bid - prev_bid) if prev_bid else 0.0
        prev_bid = bid
        
        print(f"[CYCLE {cycle:02d}] Bid: {bid:,.0f} | Ask: {ask:,.0f} | Spread: {spread:,.0f} ({spread_pct:.3f}%) | Ratio: {ratio:.2f}")
        
        # State 1: Scan for Bullish Momentum Entry
        if position is None and pending_buy is None:
            # Entry Signal: Imbalance Ratio >= 1.50 AND Bid did not drop
            if ratio >= 1.50 and bid_change >= 0.0:
                buy_price = bid + 1.0  # Competitive Maker bid
                pending_buy = {
                    "price": buy_price,
                    "qty": (ALLOCATION * (1.0 - MAKER_FEE)) / buy_price,
                    "cycle": cycle
                }
                print(f"          -> [SIGNAL] Bullish Trend Signal! Placing Maker Buy at {buy_price:,.0f} TMN")
                
                # Check instant priority fill against bid level
                if bid >= pending_buy["price"]:
                    position = "LONG"
                    entry_price = pending_buy["price"]
                    gold_qty = pending_buy["qty"]
                    fee = ALLOCATION * MAKER_FEE
                    CAPITAL -= ALLOCATION
                    print(f"          -> [FILLED BUY] Long {gold_qty:.6f} XAUT at {entry_price:,.0f} TMN | Entry Fee: {fee:,.1f} TMN")
                    pending_buy = None
            else:
                print(f"          -> [MONITOR] Waiting for Bullish Order Flow Alignment (Ratio >= 1.50, Bid Momentum >= 0)")
                
        # State 2: Check Pending Limit Fill
        elif position is None and pending_buy is not None:
            if bid >= pending_buy["price"]:
                position = "LONG"
                entry_price = pending_buy["price"]
                gold_qty = pending_buy["qty"]
                fee = ALLOCATION * MAKER_FEE
                CAPITAL -= ALLOCATION
                print(f"          -> [FILLED BUY] Filled at {entry_price:,.0f} TMN | Fee: {fee:,.1f} TMN")
                pending_buy = None
            else:
                # Cancel or adjust if bid moves away
                if bid < (pending_buy["price"] - 50_000):
                    print(f"          -> [CANCEL] Market bid dropped. Canceling order at {pending_buy['price']:,.0f} TMN")
                    pending_buy = None
                else:
                    print(f"          -> [PENDING] Buy Limit at {pending_buy['price']:,.0f} TMN active")
                    
        # State 3: Position Active - Manage Take-Profit and Stop-Loss
        elif position == "LONG":
            gross_pnl_pct = ((ask - entry_price) / entry_price) * 100.0
            bid_pnl_pct = ((bid - entry_price) / entry_price) * 100.0
            
            target_gross_pct = 0.55  # covers 0.40% round-trip fee + 0.15% profit
            sl_pct = -0.35
            
            print(f"          -> [IN POSITION] Entry: {entry_price:,.0f} | Current Bid: {bid:,.0f} | Unrealized: {bid_pnl_pct:+.2f}%")
            
            # Check Take-Profit Trigger
            if gross_pnl_pct >= target_gross_pct:
                exit_price = ask
                revenue = gold_qty * exit_price
                exit_fee = revenue * MAKER_FEE
                net_revenue = revenue - exit_fee
                net_pnl = net_revenue - (ALLOCATION - (ALLOCATION * MAKER_FEE))
                CAPITAL += net_revenue
                total_net_profit += net_pnl
                trades_count += 1
                print(f"          -> [TAKE PROFIT HIT] Closed at {exit_price:,.0f} TMN | Gross: {gross_pnl_pct:+.2f}% | Net PnL: {net_pnl:+,.0f} TMN")
                position = None
            # Check Stop-Loss Trigger
            elif bid_pnl_pct <= sl_pct:
                exit_price = bid
                revenue = gold_qty * exit_price
                exit_fee = revenue * MAKER_FEE
                net_revenue = revenue - exit_fee
                net_pnl = net_revenue - (ALLOCATION - (ALLOCATION * MAKER_FEE))
                CAPITAL += net_revenue
                total_net_profit += net_pnl
                trades_count += 1
                print(f"          -> [STOP LOSS HIT] Closed at {exit_price:,.0f} TMN | Gross: {bid_pnl_pct:+.2f}% | Net PnL: {net_pnl:+,.0f} TMN")
                position = None
                
        time.sleep(2.0)
        
    print("=" * 80)
    print(f"[*] SUMMARY: Trades: {trades_count} | Net PnL: {total_net_profit:+,.0f} TMN | Balance: {CAPITAL:,.0f} TMN")
    print("=" * 80)

if __name__ == "__main__":
    run_trend_swing_engine(15)
