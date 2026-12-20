#!/usr/bin/env python3
"""
[ATRIA-V16.2] ACTIVE WAVE SCALPER + DETAILED SESSION AUDIT
Unshackled execution logic: actively buys local market dips.
Full live order tracking and complete Ctrl+C analytics report.
"""

import sys
import time
import requests
from datetime import datetime

SYMBOL = "BTCTMN"
API_URL = f"https://api.wallex.ir/v1/depth?symbol={SYMBOL}"

CAPITAL = 30_000_000.0
ALLOC_PCT = 0.50
MAKER_FEE = 0.0020
TAKER_FEE = 0.0035
POLL_SEC = 1.5

# Flexible Active Parameters
TARGET_NET_BPS = 15.0        # Net target profit (+0.15% net)
STOP_LOSS_BPS = 25.0         # Stop loss (-0.25%)
MAX_HOLD_SEC = 300           # 5 minutes max position hold
PENDING_EXPIRY_SEC = 20.0    # 20s maker order cancellation timeout

class ActiveWaveEngine:
    def __init__(self):
        self.initial_capital = CAPITAL
        self.capital = CAPITAL
        self.position = None
        self.pending_order = None
        self.trade_history = []
        self.start_time = datetime.now()

    def get_market_data(self):
        try:
            r = requests.get(API_URL, timeout=3)
            if r.status_code == 200:
                data = r.json().get("result", {})
                bids = data.get("bid", [])
                asks = data.get("ask", [])
                if bids and asks:
                    b_p = float(bids[0]["price"])
                    a_p = float(asks[0]["price"])
                    mid = (b_p + a_p) / 2.0
                    return {"bid": b_p, "ask": a_p, "mid": mid}
        except Exception:
            pass
        return None

    def print_final_summary(self):
        duration = datetime.now() - self.start_time
        print("\n" + "=" * 92)
        print(f" [ATRIA-V16.2] ACTIVE SESSION AUDIT & PERFORMANCE SUMMARY")
        print(f" Duration: {str(duration).split('.')[0]} | Pair: {SYMBOL} | Starting Cap: {self.initial_capital:,.0f} TMN")
        print("=" * 92)

        if not self.trade_history:
            print(" No completed trades during this active session.")
            print(f" Ending Capital: {self.capital:,.0f} TMN | Pending Position: {'YES' if self.position else 'NONE'}")
            print("=" * 92)
            return

        print(f"{'#':<3} | {'EXIT TYPE':<14} | {'ENTRY PRICE':<14} | {'EXIT PRICE':<14} | {'HOLD':<6} | {'GROSS PNL':<11} | {'FEES':<9} | {'NET PNL':<12} | {'NET %'}")
        print("-" * 92)

        total_net = 0.0
        total_fees = 0.0
        wins = 0
        losses = 0

        for idx, t in enumerate(self.trade_history, 1):
            net = t["net_pnl"]
            fees = t["fees"]
            total_net += net
            total_fees += fees
            if net > 0:
                wins += 1
                flag = "[WIN]"
            else:
                losses += 1
                flag = "[LOSS]"

            pct = (net / t["cost"]) * 100.0
            print(f"{idx:<3} | {t['exit_type']:<14} | {t['entry_price']:<14,.0f} | {t['exit_price']:<14,.0f} | {int(t['hold_sec']):<4}s | {t['gross_pnl']:<+11,.0f} | {fees:<9,.0f} | {net:<+12,.0f} | {pct:+.2f}% {flag}")

        total_trades = len(self.trade_history)
        win_rate = (wins / total_trades) * 100.0 if total_trades > 0 else 0.0
        cap_change = ((self.capital - self.initial_capital) / self.initial_capital) * 100.0

        print("-" * 92)
        print(f" Total Trades: {total_trades} | Wins: {wins} | Losses: {losses} | Win Rate: {win_rate:.1f}%")
        print(f" Total Fees: {total_fees:,.1f} TMN | Net Realized PnL: {total_net:+,.1f} TMN")
        print(f" Final Balance: {self.capital:,.1f} TMN ({cap_change:+.2f}%)")
        print("=" * 92 + "\n")

    def run(self):
        print("=" * 82)
        print(f"[ATRIA-V16.2] ACTIVE WAVE ENGINE STARTED | PAIR: {SYMBOL}")
        print(f"Capital: {self.capital:,.0f} TMN | Allocation: {ALLOC_PCT*100:.0f}%")
        print(f"Target Net: +{TARGET_NET_BPS/100:.2f}% | Stop Loss: -{STOP_LOSS_BPS/100:.2f}% | Poll: {POLL_SEC}s")
        print("=" * 82)

        prices = []
        tick = 0

        while True:
            tick += 1
            now_str = datetime.now().strftime("%H:%M:%S")
            data = self.get_market_data()
            if not data:
                time.sleep(POLL_SEC)
                continue

            mid = data["mid"]
            prices.append(mid)
            if len(prices) > 30:
                prices.pop(0)

            # 1. Manage Active Position
            if self.position:
                elapsed = time.time() - self.position["entry_time"]
                entry_p = self.position["entry_price"]
                cur_move_bps = ((data["bid"] - entry_p) / entry_p) * 10000.0
                target_bps = (2 * MAKER_FEE * 10000.0) + TARGET_NET_BPS

                # Take Profit Trigger
                if cur_move_bps >= target_bps:
                    exit_p = data["ask"]
                    gross_pnl = (exit_p - entry_p) * self.position["size"]
                    fees = (entry_p * self.position["size"] * MAKER_FEE) + (exit_p * self.position["size"] * MAKER_FEE)
                    net_pnl = gross_pnl - fees
                    self.capital += (self.position["cost"] + net_pnl)

                    self.trade_history.append({
                        "exit_type": "EXIT_TP_MAKER",
                        "entry_price": entry_p,
                        "exit_price": exit_p,
                        "cost": self.position["cost"],
                        "size": self.position["size"],
                        "hold_sec": elapsed,
                        "gross_pnl": gross_pnl,
                        "fees": fees,
                        "net_pnl": net_pnl
                    })
                    print(f"[{tick:04d}] {now_str} | >>> EXIT_TP (MAKER) | PnL: +{net_pnl:,.0f} TMN (+{cur_move_bps:.1f}bps) | Cap: {self.capital:,.0f} TMN")
                    self.position = None
                    time.sleep(POLL_SEC)
                    continue

                # Stop Loss Trigger
                elif cur_move_bps <= -STOP_LOSS_BPS:
                    exit_p = data["bid"]
                    gross_pnl = (exit_p - entry_p) * self.position["size"]
                    fees = (entry_p * self.position["size"] * MAKER_FEE) + (exit_p * self.position["size"] * TAKER_FEE)
                    net_pnl = gross_pnl - fees
                    self.capital += (self.position["cost"] + net_pnl)

                    self.trade_history.append({
                        "exit_type": "EXIT_SL_TAKER",
                        "entry_price": entry_p,
                        "exit_price": exit_p,
                        "cost": self.position["cost"],
                        "size": self.position["size"],
                        "hold_sec": elapsed,
                        "gross_pnl": gross_pnl,
                        "fees": fees,
                        "net_pnl": net_pnl
                    })
                    print(f"[{tick:04d}] {now_str} | >>> EXIT_SL (TAKER) | PnL: {net_pnl:,.0f} TMN ({cur_move_bps:.1f}bps) | Cap: {self.capital:,.0f} TMN")
                    self.position = None
                    time.sleep(POLL_SEC)
                    continue

                # Timeout Trigger
                elif elapsed >= MAX_HOLD_SEC:
                    exit_p = data["bid"]
                    gross_pnl = (exit_p - entry_p) * self.position["size"]
                    fees = (entry_p * self.position["size"] * MAKER_FEE) + (exit_p * self.position["size"] * TAKER_FEE)
                    net_pnl = gross_pnl - fees
                    self.capital += (self.position["cost"] + net_pnl)

                    self.trade_history.append({
                        "exit_type": "EXIT_TIMEOUT",
                        "entry_price": entry_p,
                        "exit_price": exit_p,
                        "cost": self.position["cost"],
                        "size": self.position["size"],
                        "hold_sec": elapsed,
                        "gross_pnl": gross_pnl,
                        "fees": fees,
                        "net_pnl": net_pnl
                    })
                    print(f"[{tick:04d}] {now_str} | >>> EXIT_TIMEOUT | PnL: {net_pnl:,.0f} TMN | Cap: {self.capital:,.0f} TMN")
                    self.position = None
                    time.sleep(POLL_SEC)
                    continue
                else:
                    print(f"[{tick:04d}] {now_str} | HOLDING | Move: {cur_move_bps:+.1f}bps | Time: {int(elapsed)}s/{MAX_HOLD_SEC}s")

            # 2. Check Pending Maker Order
            elif self.pending_order:
                # Market trades down through our pending bid -> filled
                if data["bid"] <= self.pending_order["price"]:
                    entry_p = self.pending_order["price"]
                    cost = self.pending_order["cost"]
                    size = cost / entry_p
                    self.position = {
                        "entry_price": entry_p,
                        "cost": cost,
                        "size": size,
                        "entry_time": time.time()
                    }
                    print(f"[{tick:04d}] {now_str} | >>> LIMIT_FILLED | Price: {entry_p:,.0f} | Size: {size:.6f} BTC")
                    self.pending_order = None
                elif time.time() - self.pending_order["time"] > PENDING_EXPIRY_SEC:
                    print(f"[{tick:04d}] {now_str} | ORDER_EXPIRED ({PENDING_EXPIRY_SEC:.0f}s elapsed, returning to scan)")
                    self.pending_order = None
                else:
                    print(f"[{tick:04d}] {now_str} | WAITING_FILL | Order: {self.pending_order['price']:,.0f} | Bid: {data['bid']:,.0f}")

            # 3. Active Scanning & Dip Placement
            else:
                if len(prices) < 8:
                    print(f"[{tick:04d}] {now_str} | WARMING_UP | Samples: {len(prices)}/8 | Mid: {mid:,.0f}")
                else:
                    min_p = min(prices)
                    max_p = max(prices)
                    pos_in_range = (mid - min_p) / (max_p - min_p + 1e-9)

                    # Active entry logic: triggers whenever market touches lower 45% of recent window
                    if pos_in_range <= 0.45:
                        order_price = data["bid"]
                        cost = self.capital * ALLOC_PCT
                        self.pending_order = {
                            "price": order_price,
                            "cost": cost,
                            "time": time.time()
                        }
                        print(f"[{tick:04d}] {now_str} | >>> PLACING_MAKER_BUY | Price: {order_price:,.0f} | Range: {pos_in_range*100:.0f}%")
                    else:
                        print(f"[{tick:04d}] {now_str} | SCANNING | Mid: {mid:,.0f} | RangePos: {pos_in_range*100:.0f}%")

            time.sleep(POLL_SEC)

if __name__ == "__main__":
    engine = ActiveWaveEngine()
    try:
        engine.run()
    except KeyboardInterrupt:
        engine.print_final_summary()
        sys.exit(0)
