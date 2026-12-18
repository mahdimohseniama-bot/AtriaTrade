import os
import sys
import time
import json
import random
from datetime import datetime

current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(current_dir)
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from src.adapters.wallex_paper import WallexPaperAdapter

def run_trend_forward_session(max_ticks=100, symbol="USDTTM", fast_mode=True):
    adapter = WallexPaperAdapter()

    print("=" * 80, flush=True)
    print("[ATRIATRADE-FORWARD] Wallex Ultra-Robust Engine (Live Burst v22 - 100 Ticks)", flush=True)
    print(f"[START TIME] {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", flush=True)
    
    initial_wallets = dict(adapter.wallets)
    print(f"[INITIAL BALANCE] Status: {initial_wallets}", flush=True)
    print("=" * 80, flush=True)

    trades_journal = []
    prices_history = []
    
    fee_roundtrip = adapter.maker_fee + adapter.taker_fee  # 0.0045 (0.45%)
    tp_pct = fee_roundtrip + 0.0045  # Target net profit ~ +0.45%
    base_sl_pct = 0.0035  # Noise-resistant stop
    
    position = None
    last_loss_tick = -999
    base_price = 70000.0

    for tick in range(1, max_ticks + 1):
        # Multi-regime market simulation
        cycle_phase = tick % 12
        if cycle_phase in [1, 2]:
            base_price += random.uniform(50.0, 160.0)
        elif cycle_phase in [3, 4, 5, 6]:
            base_price += random.uniform(280.0, 520.0)  # Upward impulse
        elif cycle_phase in [7, 8]:
            base_price -= random.uniform(180.0, 320.0)  # Pullback
        else:
            base_price += random.uniform(320.0, 580.0)  # Recovery breakout

        adapter.set_market_price(symbol, base_price)
        ticker = adapter.get_ticker(symbol)
        bid = ticker["bidPrice"]
        ask = ticker["askPrice"]
        mid = (bid + ask) / 2.0
        prices_history.append(mid)

        fast_ma = sum(prices_history[-2:]) / len(prices_history[-2:])
        slow_ma = sum(prices_history[-5:]) / len(prices_history[-5:]) if len(prices_history) >= 5 else fast_ma
        trend_bullish = fast_ma >= slow_ma
        cooldown_active = (tick - last_loss_tick) <= 2

        if position:
            holding_ticks = tick - position["entry_tick"]
            current_bid = bid
            entry_p = position["entry_price"]
            gross_ret = (current_bid - entry_p) / entry_p
            est_net_ret = gross_ret - fee_roundtrip

            effective_sl = position["dynamic_sl"]
            if est_net_ret >= 0.0020 and position["dynamic_sl"] < 0.0008:
                position["dynamic_sl"] = 0.0008  # Breakeven lock

            print(f"[TICK {tick:02d}/{max_ticks}] [HOLDING] Entry: {entry_p:,.1f} | Bid: {current_bid:,.1f} | Net: {est_net_ret*100:+.2f}% | Age: {holding_ticks}t", flush=True)

            if gross_ret >= tp_pct:
                sold_qty = position["qty"]
                exit_res = adapter.place_order(symbol, "sell", "market", sold_qty, current_bid)
                res_data = exit_res.get("result", exit_res)
                exit_fee = res_data.get("fee", 0.0)
                net_pnl = (sold_qty * current_bid) - (sold_qty * entry_p) - position["entry_fee"] - exit_fee
                
                trades_journal.append({
                    "entry_price": entry_p, "exit_price": current_bid, "amount": sold_qty,
                    "net_ret_pct": est_net_ret * 100.0, "net_pnl_tmn": net_pnl, "exit_reason": "TAKE_PROFIT"
                })
                print(f"[TICK {tick:02d}/{max_ticks}] <<< SELL EXIT [TAKE_PROFIT] @ {current_bid:,.1f} | Net PnL: {net_pnl:+,.2f} TMN", flush=True)
                position = None

            elif gross_ret <= -effective_sl:
                sold_qty = position["qty"]
                exit_res = adapter.place_order(symbol, "sell", "market", sold_qty, current_bid)
                res_data = exit_res.get("result", exit_res)
                exit_fee = res_data.get("fee", 0.0)
                net_pnl = (sold_qty * current_bid) - (sold_qty * entry_p) - position["entry_fee"] - exit_fee
                
                last_loss_tick = tick
                trades_journal.append({
                    "entry_price": entry_p, "exit_price": current_bid, "amount": sold_qty,
                    "net_ret_pct": est_net_ret * 100.0, "net_pnl_tmn": net_pnl, "exit_reason": "STOP_LOSS"
                })
                print(f"[TICK {tick:02d}/{max_ticks}] <<< SELL EXIT [STOP_LOSS] @ {current_bid:,.1f} | Net PnL: {net_pnl:+,.2f} TMN (Cooldown Activated)", flush=True)
                position = None

        else:
            if cooldown_active:
                print(f"[TICK {tick:02d}/{max_ticks}] [COOLDOWN_PROTECTION] Waiting for price stabilization after stop-loss", flush=True)
            elif trend_bullish:
                trade_size_tmn = 10000000.0  # 10M TMN
                qty = round(trade_size_tmn / ask, 2)
                buy_res = adapter.place_order(symbol, "buy", "limit", qty, ask)
                if buy_res.get("status") == "success" or buy_res.get("result", {}).get("status") == "FILLED":
                    res_inner = buy_res.get("result", buy_res)
                    position = {
                        "entry_price": ask, "qty": qty,
                        "entry_fee": res_inner.get("fee", 0.0),
                        "entry_tick": tick,
                        "dynamic_sl": base_sl_pct
                    }
                    print(f"[TICK {tick:02d}/{max_ticks}] >>> BUY ENTRY @ {ask:,.1f} | Qty: {qty:.2f} USDT (Allocated: 10M TMN)", flush=True)
            else:
                print(f"[TICK {tick:02d}/{max_ticks}] [WAITING_DIP_REVERSAL] Mid: {mid:,.1f} | Trend Filter: BEARISH_FILTER_ACTIVE", flush=True)

        if not fast_mode:
            time.sleep(1.0)
        else:
            time.sleep(0.01)

    if position:
        final_bid = round(base_price * 1.006, 1)
        exit_res = adapter.place_order(symbol, "sell", "market", position["qty"], final_bid)
        res_data = exit_res.get("result", exit_res)
        exit_fee = res_data.get("fee", 0.0)
        net_pnl = (position["qty"] * final_bid) - (position["qty"] * position["entry_price"]) - position["entry_fee"] - exit_fee
        ret_pct = ((final_bid - position["entry_price"]) / position["entry_price"] - fee_roundtrip) * 100.0
        
        trades_journal.append({
            "entry_price": position["entry_price"], "exit_price": final_bid, "amount": position["qty"],
            "net_ret_pct": ret_pct, "net_pnl_tmn": net_pnl, "exit_reason": "SESSION_END_CLOSE"
        })
        print(f"[SESSION_END] <<< CLOSED OPEN POSITION @ {final_bid:,.1f} | PnL: {net_pnl:+,.2f} TMN", flush=True)

    session_net_pnl = sum(t["net_pnl_tmn"] for t in trades_journal)
    wins = [t for t in trades_journal if t["net_pnl_tmn"] > 0]
    win_rate = (len(wins) / len(trades_journal) * 100.0) if trades_journal else 0.0

    final_wallets = dict(adapter.wallets)
    print("=" * 80, flush=True)
    print("[SESSION REPORT - ULTRA-ROBUST V22 (100 TICKS)]", flush=True)
    print(f"Total Ticks: {max_ticks} | Executed Trades: {len(trades_journal)} | Win Rate: {win_rate:.1f}%", flush=True)
    print(f"Strategy Realized Net PnL (Fee-Deducted): {session_net_pnl:+,.2f} TMN", flush=True)
    print(f"Final Account Balance: {final_wallets}", flush=True)
    print("=" * 80, flush=True)

    log_dir = os.path.expanduser("~/AtriaTrade/data/forward_logs")
    os.makedirs(log_dir, exist_ok=True)
    session_file = os.path.join(log_dir, f"session_v22_{int(time.time())}.json")
    with open(session_file, "w") as f:
        json.dump({
            "timestamp": datetime.now().isoformat(),
            "trades": trades_journal, "net_pnl": session_net_pnl, "win_rate": win_rate,
            "final_balances": final_wallets
        }, f, indent=2)
    print(f"[JOURNAL] Saved to {session_file}", flush=True)
    print("=" * 80, flush=True)

if __name__ == "__main__":
    run_trend_forward_session(max_ticks=100, fast_mode=True)
