import requests
import time
import sys
import os
import signal
from datetime import datetime

# ==============================================================================
# ATRIA QUANT SCALPER V16.5 - HIGH-PRECISION WALLEX EXECUTION
# ==============================================================================

SYMBOL = "BTCTMN"
INITIAL_CAPITAL = 30_000_000.0
ALLOCATION_PCT = 0.50          # 15 Million TMN per trade

# Fee Structure (Wallex Standard / Maker Advantage)
MAKER_FEE_RATE = 0.0020        # 0.20% Maker Entry
TAKER_FEE_RATE = 0.0025        # 0.25% Safety Taker Exit
ROUNDTRIP_FEE_BPS = 45.0       # 0.45% Total Hurdle Protection

# Quant Targets & Risk Limits
MIN_SPREAD_ENTRY_BPS = 25.0    # Minimum Market Spread required
TARGET_NET_BPS = 30.0          # Net Profit Target (+30 bps above fee hurdle)
TARGET_GROSS_BPS = ROUNDTRIP_FEE_BPS + TARGET_NET_BPS # +75 bps gross
STOP_LOSS_BPS = -35.0          # -35 bps Stop Loss
MAX_HOLD_SECONDS = 240         # 4 minutes structured holding time
COOLDOWN_TICKS_WIN = 3         # Brief cooldown after win
COOLDOWN_TICKS_LOSS = 10       # Protective cooldown after loss

capital = INITIAL_CAPITAL
trades_history = []
active_position = None
orderbook_history = []

def fetch_order_book():
    try:
        url = f"https://api.wallex.ir/v1/depth?symbol={SYMBOL}"
        res = requests.get(url, timeout=4).json()
        result = res.get("result", {})
        bids = result.get("bid", [])
        asks = result.get("ask", [])
        
        if not bids or not asks:
            return None, None, 0.0, 0.0, 0.0
            
        best_bid = float(bids[0]["price"] if isinstance(bids[0], dict) else bids[0][0])
        best_ask = float(asks[0]["price"] if isinstance(asks[0], dict) else asks[0][0])
        
        bid_vol_top5 = sum(float(b["quantity"] if isinstance(b, dict) else b[1]) for b in bids[:5])
        ask_vol_top5 = sum(float(a["quantity"] if isinstance(a, dict) else a[1]) for a in asks[:5])
        
        spread_bps = ((best_ask - best_bid) / best_bid) * 10000.0
        return best_bid, best_ask, bid_vol_top5, ask_vol_top5, spread_bps
    except Exception:
        return None, None, 0.0, 0.0, 0.0

def print_audit_summary():
    print("\n" + "="*80)
    print("               ATRIATRADE V16.5 SESSION AUDIT PERFORMANCE REPORT               ")
    print("="*80)
    total_trades = len(trades_history)
    wins = [t for t in trades_history if t['net_pnl'] > 0]
    losses = [t for t in trades_history if t['net_pnl'] <= 0]
    win_rate = (len(wins) / total_trades * 100) if total_trades > 0 else 0.0
    total_net_pnl = sum(t['net_pnl'] for t in trades_history)
    total_fees = sum(t['total_fee'] for t in trades_history)
    
    print(f"Total Completed Cycles : {total_trades}")
    print(f"Wins / Losses          : {len(wins)} / {len(losses)}")
    print(f"Win Rate               : {win_rate:.2f}%")
    print(f"Total Fees Incurred    : {total_fees:,.2f} TMN")
    print(f"Net Realized PnL       : {total_net_pnl:+,.2f} TMN")
    print(f"Net Balance            : {capital:,.2f} TMN")
    print("-" * 80)
    if trades_history:
        print("EXECUTED TRADES LOG:")
        for idx, t in enumerate(trades_history, 1):
            print(f"#{idx:02d} [{t['exit_reason']:<12}] In: {t['entry_price']:,.0f} | Out: {t['exit_price']:,.0f} | Net: {t['net_pnl']:+,.0f} TMN | Hold: {t['duration']}s")
    print("="*80)

def signal_handler(sig, frame):
    print("\n[!] Graceful stop received. Finalizing audit report...")
    print_audit_summary()
    sys.exit(0)

signal.signal(signal.SIGINT, signal_handler)

def run_v16_5_engine():
    global capital, active_position
    print("="*80)
    print(f"[ATRIA-V16.5] QUANT ORDERFLOW SCALPER DEPLOYED | PAIR: {SYMBOL}")
    print(f"Base Capital: {capital:,.0f} TMN | Allocation per Trade: {capital*ALLOCATION_PCT:,.0f} TMN")
    print(f"Fee Hurdle: {ROUNDTRIP_FEE_BPS:.1f} bps | Target Gross: +{TARGET_GROSS_BPS:.1f} bps | Target Net: +{TARGET_NET_BPS:.1f} bps")
    print(f"Risk Envelope: SL {STOP_LOSS_BPS:.1f} bps | Max Hold: {MAX_HOLD_SECONDS}s")
    print("="*80)
    
    tick = 0
    cooldown = 0
    
    while True:
        tick += 1
        bid, ask, b_vol, a_vol, spread_bps = fetch_order_book()
        
        if not bid or not ask:
            time.sleep(3)
            continue
            
        orderbook_history.append({"bid": bid, "ask": ask, "spread_bps": spread_bps})
        if len(orderbook_history) > 20:
            orderbook_history.pop(0)
            
        if active_position is None:
            if cooldown > 0:
                cooldown -= 1
                if tick % 4 == 0:
                    print(f"[{tick:04d}] COOLDOWN ACTIVE ({cooldown} ticks left) | Bid: {bid:,.0f} | Spread: {spread_bps:.1f} bps")
                time.sleep(3)
                continue
                
            # QUANT SCANNER GATING:
            # 1. Minimum 10 snapshots available
            # 2. Spread must be wide enough to support profit target and maker fee
            # 3. Orderbook pressure ratio: Bid volume vs Ask volume > 1.4
            # 4. Momentum sanity: Current Bid is stable or recovering
            
            can_analyze = len(orderbook_history) >= 10
            book_imbalance = (b_vol / a_vol) if a_vol > 0 else 0.0
            recent_bids = [x['bid'] for x in orderbook_history[-10:]]
            bid_momentum = bid >= (sum(recent_bids) / len(recent_bids))
            
            entry_condition = (
                can_analyze and
                spread_bps >= MIN_SPREAD_ENTRY_BPS and
                book_imbalance >= 1.40 and
                bid_momentum
            )
            
            if entry_condition:
                trade_budget = capital * ALLOCATION_PCT
                pos_qty = trade_budget / bid
                buy_fee = trade_budget * MAKER_FEE_RATE
                
                target_p = bid * (1.0 + (TARGET_GROSS_BPS / 10000.0))
                stop_p = bid * (1.0 + (STOP_LOSS_BPS / 10000.0))
                
                active_position = {
                    "entry_price": bid,
                    "qty": pos_qty,
                    "buy_fee": buy_fee,
                    "target_price": target_p,
                    "stop_price": stop_p,
                    "entry_time": time.time(),
                    "breakeven_active": False
                }
                
                print(f"[{tick:04d}] [SIGNAL CONFIRMED] Limit Buy Filled @ {bid:,.0f} | Target: {target_p:,.0f} (+{TARGET_GROSS_BPS:.1f} bps) | Book Ratio: {book_imbalance:.2f}x")
            else:
                if tick % 5 == 0:
                    print(f"[{tick:04d}] SCANNING... Bid: {bid:,.0f} | Spread: {spread_bps:.1f} bps | Imbalance: {book_imbalance:.2f}x (Req: >=1.40)")
                    
        else:
            elapsed = time.time() - active_position["entry_time"]
            ep = active_position["entry_price"]
            qty = active_position["qty"]
            
            # Dynamic Breakeven Floor Logic:
            # If price advances more than 50% towards target, raise stop to Entry Price + Breakeven Fee Coverage
            current_profit_bps = ((bid - ep) / ep) * 10000.0
            if not active_position["breakeven_active"] and current_profit_bps >= (TARGET_GROSS_BPS * 0.50):
                active_position["breakeven_active"] = True
                active_position["stop_price"] = ep * (1.0 + (ROUNDTRIP_FEE_BPS / 10000.0))
                print(f"[{tick:04d}] [TRAIL GUARD] Breakeven Floor Activated at {active_position['stop_price']:,.0f}")
                
            exit_reason = None
            exit_price = 0.0
            applied_exit_fee_rate = MAKER_FEE_RATE
            
            if ask >= active_position["target_price"]:
                exit_reason = "TARGET_HIT"
                exit_price = active_position["target_price"]
                applied_exit_fee_rate = MAKER_FEE_RATE
            elif bid <= active_position["stop_price"]:
                exit_reason = "STOP_LOSS" if not active_position["breakeven_active"] else "BREAKEVEN_EXIT"
                exit_price = active_position["stop_price"]
                applied_exit_fee_rate = TAKER_FEE_RATE
            elif elapsed >= MAX_HOLD_SECONDS:
                exit_reason = "TIMEOUT_DEFENSE"
                exit_price = bid
                applied_exit_fee_rate = TAKER_FEE_RATE
                
            if exit_reason:
                gross_proceeds = exit_price * qty
                sell_fee = gross_proceeds * applied_exit_fee_rate
                total_fee = active_position["buy_fee"] + sell_fee
                net_pnl = (gross_proceeds - (ep * qty)) - total_fee
                
                capital += net_pnl
                trades_history.append({
                    "entry_price": ep,
                    "exit_price": exit_price,
                    "net_pnl": net_pnl,
                    "total_fee": total_fee,
                    "duration": int(elapsed),
                    "exit_reason": exit_reason
                })
                
                tag = "PROFIT" if net_pnl > 0 else "LOSS"
                print(f"[{tick:04d}] [{exit_reason} - {tag}] Sold @ {exit_price:,.0f} | Net: {net_pnl:+,.0f} TMN | Fee: {total_fee:,.0f} TMN | Time: {int(elapsed)}s")
                active_position = None
                cooldown = COOLDOWN_TICKS_WIN if net_pnl > 0 else COOLDOWN_TICKS_LOSS
            else:
                if tick % 3 == 0:
                    print(f"[{tick:04d}] POSITION ACTIVE | Bid: {bid:,.0f} | PnL: {current_profit_bps:+.1f} bps | Target: {active_position['target_price']:,.0f} | Elapsed: {int(elapsed)}s/{MAX_HOLD_SECONDS}s")
                    
        time.sleep(3)

if __name__ == "__main__":
    run_v16_5_engine()
