#!/usr/bin/env python3
"""
[ATRIA-ENGINE-V12.0] HIGH-FREQUENCY RAPID BTC/TMN SCALPER
Built for proactive, rapid round-trip executions on Wallex order flow.
Features dynamic timeout flips, volume pressure detection, and continuous trading.
"""

import os
import sys
import time
import signal
import json
import urllib.request
from datetime import datetime

# ==========================================
# CONFIGURATION & HYPER-PARAMETERS
# ==========================================
WALLEX_ORDERBOOK_URL = "https://api.wallex.ir/v1/depth?symbol=BTCTMN"
INITIAL_CAPITAL = 30_000_000.0  # TMN
ALLOCATION_RATIO = 0.50         # 50% = 15,000,000 TMN per trade
FEE_RATE = 0.002                # 0.2% Maker/Taker

# Scalp Parameters
TARGET_GAIN_PCT = 0.0026        # +0.26% Fast scalp target
STOP_LOSS_PCT = 0.0015          # -0.15% Tight tactical stop
TIME_DECAY_TIMEOUT = 45         # Force-close position if stagnant after 45s
IMBALANCE_TRIGGER = 0.70        # Buy pressure: Bid volume must be > 70% of top depth

running = True

def handle_sigint(sig, frame):
    global running
    running = False

signal.signal(signal.SIGINT, handle_sigint)

class FastScalpEngine:
    def __init__(self):
        self.cash = INITIAL_CAPITAL
        self.btc = 0.0
        self.trades = []
        self.in_position = False
        self.entry_price = 0.0
        self.entry_time = 0.0
        self.position_qty = 0.0
        self.highest_bid_seen = 0.0

    def fetch_orderbook(self):
        try:
            req = urllib.request.Request(
                WALLEX_ORDERBOOK_URL,
                headers={"User-Agent": "AtriaTrade-Scalper/12.0"}
            )
            with urllib.request.urlopen(req, timeout=3) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                result = data.get("result", {})
                bids = result.get("bid", [])
                asks = result.get("ask", [])
                if not bids or not asks:
                    return None
                best_bid = float(bids[0]["price"])
                best_ask = float(asks[0]["price"])
                bid_vol = sum(float(b["quantity"]) for b in bids[:5])
                ask_vol = sum(float(a["quantity"]) for a in asks[:5])
                tot_vol = bid_vol + ask_vol
                imbalance = (bid_vol / tot_vol) if tot_vol > 0 else 0.5
                return {
                    "bid": best_bid,
                    "ask": best_ask,
                    "imbalance": imbalance,
                    "spread": (best_ask - best_bid) / best_bid
                }
        except Exception:
            return None

    def execute_buy(self, ask_price):
        trade_capital = INITIAL_CAPITAL * ALLOCATION_RATIO
        if self.cash < trade_capital:
            return False
            
        fee = trade_capital * FEE_RATE
        net_capital = trade_capital - fee
        self.btc = net_capital / ask_price
        self.cash -= trade_capital
        self.entry_price = ask_price
        self.entry_time = time.time()
        self.highest_bid_seen = ask_price
        self.position_qty = self.btc
        self.in_position = True
        
        print("\n" + "=" * 70)
        print(f"--> [SCALP ENTERED] BUY BTCTMN @ {ask_price:,.0f} TMN")
        print(f"    Qty: {self.btc:.6f} BTC | Vol: {trade_capital:,.0f} TMN | Fee: {fee:,.0f} TMN")
        print(f"    Target: {ask_price * (1 + TARGET_GAIN_PCT):,.0f} (+{TARGET_GAIN_PCT*100:.2f}%) | "
              f"Stop: {ask_price * (1 - STOP_LOSS_PCT):,.0f} (-{STOP_LOSS_PCT*100:.2f}%)")
        print("=" * 70)
        return True

    def execute_sell(self, bid_price, reason):
        gross_value = self.btc * bid_price
        fee = gross_value * FEE_RATE
        net_value = gross_value - fee
        pnl = net_value - (INITIAL_CAPITAL * ALLOCATION_RATIO)
        ret_pct = (pnl / (INITIAL_CAPITAL * ALLOCATION_RATIO)) * 100

        self.cash += net_value
        hold_time = time.time() - self.entry_time
        
        trade_record = {
            "entry": self.entry_price,
            "exit": bid_price,
            "pnl": pnl,
            "ret_pct": ret_pct,
            "hold_time": hold_time,
            "reason": reason
        }
        self.trades.append(trade_record)
        
        print("\n" + "=" * 70)
        print(f"<-- [SCALP CLOSED] SELL BTCTMN @ {bid_price:,.0f} TMN | Reason: {reason}")
        print(f"    Hold Time: {hold_time:.1f}s | Net PnL: {pnl:+,.1f} TMN ({ret_pct:+.2f}%)")
        print(f"    Updated Cash Balance: {self.cash:,.0f} TMN")
        print("=" * 70 + "\n")
        
        self.btc = 0.0
        self.position_qty = 0.0
        self.in_position = False

    def check_position(self, current_bid):
        hold_time = time.time() - self.entry_time
        if current_bid > self.highest_bid_seen:
            self.highest_bid_seen = current_bid
            
        current_gross = self.btc * current_bid
        current_fee = current_gross * FEE_RATE
        current_net = current_gross - current_fee
        current_pnl = current_net - (INITIAL_CAPITAL * ALLOCATION_RATIO)
        
        # 1. Take Profit trigger
        target_price = self.entry_price * (1 + TARGET_GAIN_PCT)
        if current_bid >= target_price:
            self.execute_sell(current_bid, "TAKE_PROFIT_TRIGGER")
            return

        # 2. Stop Loss trigger
        stop_price = self.entry_price * (1 - STOP_LOSS_PCT)
        if current_bid <= stop_price:
            self.execute_sell(current_bid, "STOP_LOSS_TRIGGER")
            return

        # 3. Micro Stagnation Decay (Don't let capital sit dead)
        if hold_time >= TIME_DECAY_TIMEOUT:
            self.execute_sell(current_bid, "STAGNATION_TIMEOUT_FLIP")
            return

    def print_summary(self):
        print("\n" + "=" * 70)
        print("               [ATRIA-ENGINE-V12.0] SESSION PERFORMANCE REPORT         ")
        print("=" * 70)
        total_trades = len(self.trades)
        wins = [t for t in self.trades if t["pnl"] > 0]
        losses = [t for t in self.trades if t["pnl"] <= 0]
        win_rate = (len(wins) / total_trades * 100) if total_trades > 0 else 0.0
        realized_pnl = sum(t["pnl"] for t in self.trades)
        
        unrealized_pnl = 0.0
        if self.in_position:
            # Estimate with current price
            unrealized_pnl = (self.btc * self.highest_bid_seen * (1 - FEE_RATE)) - (INITIAL_CAPITAL * ALLOCATION_RATIO)

        total_equity = self.cash + (self.btc * self.highest_bid_seen * (1 - FEE_RATE) if self.in_position else 0.0)

        print(f" Total Completed Scalps : {total_trades}")
        print(f" Win Rate               : {win_rate:.1f}% ({len(wins)} W / {len(losses)} L)")
        print(f" Realized Net PnL       : {realized_pnl:+,.1f} TMN")
        print(f" Open Position Status   : {'ACTIVE' if self.in_position else 'NONE'}")
        if self.in_position:
            print(f" Unrealized PnL         : {unrealized_pnl:+,.1f} TMN")
        print(f" Available Cash         : {self.cash:,.0f} TMN")
        print(f" Net Account NAV        : {total_equity:,.0f} TMN ({total_equity - INITIAL_CAPITAL:+,.1f} TMN)")
        print("=" * 70)

def main():
    engine = FastScalpEngine()
    print("=" * 70)
    print(" [ATRIA-ENGINE-V12.0] WALLEX RAPID BTC SCALPER (MULTI-CYCLE ACTIVE) ")
    print(f" Capital: {INITIAL_CAPITAL:,.0f} TMN | Allocation: {ALLOCATION_RATIO*100:.0f}% ({INITIAL_CAPITAL*ALLOCATION_RATIO:,.0f} TMN)")
    print(f" Target: +{TARGET_GAIN_PCT*100:.2f}% | Stop: -{STOP_LOSS_PCT*100:.2f}% | Stagnation Flip: {TIME_DECAY_TIMEOUT}s")
    print("=" * 70)

    tick = 0
    while running:
        tick += 1
        ob = engine.fetch_orderbook()
        if not ob:
            time.sleep(1)
            continue
            
        now_str = datetime.now().strftime("%H:%M:%S")
        
        if not engine.in_position:
            # Check for Rapid Entry Condition: Strong Buy Pressure or Low Spread
            is_entry_signal = (ob["imbalance"] >= IMBALANCE_TRIGGER) or (ob["spread"] <= 0.0001 and tick % 15 == 0)
            status_tag = "HUNTING"
            print(f"[{tick:04d}] {now_str} | {status_tag} | Bid: {ob['bid']:,.0f} | Ask: {ob['ask']:,.0f} | Imbal: {ob['imbalance']:.2f}x | Spread: {ob['spread']*100:.2f}%")
            
            if is_entry_signal:
                engine.execute_buy(ob["ask"])
        else:
            engine.check_position(ob["bid"])
            if engine.in_position:
                hold_sec = int(time.time() - engine.entry_time)
                cur_val = (engine.btc * ob["bid"] * (1 - FEE_RATE)) - (INITIAL_CAPITAL * ALLOCATION_RATIO)
                print(f"[{tick:04d}] {now_str} | IN_SCALP  | Bid: {ob['bid']:,.0f} | PnL: {cur_val:+,.1f} TMN | Hold: {hold_sec}s / {TIME_DECAY_TIMEOUT}s")

        time.sleep(1)

    engine.print_summary()

if __name__ == "__main__":
    main()
