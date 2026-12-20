#!/usr/bin/env python3
"""
[ATRIA-ENGINE-V14.0] WALLEX ADAPTIVE MULTI-MARKET PAPER TESTER
Implements make_cfg for USDTTMN, BTCTMN, and BTCUSDT with Wallex official fee tiers.
"""

import sys
import time
import math
import signal
import requests

WALLEX_BASE_URL = "https://api.wallex.ir/v1"

def make_cfg(symbol="BTCTMN", level=1):
    """
    Returns market configuration and official Wallex fees.
    Level 1: Standard retail tier.
    """
    cfg = {
        "symbol": symbol.upper(),
        "level": level,
        "base_currency": "BTC" if "BTC" in symbol else "USDT",
        "quote_currency": "TMN" if "TMN" in symbol else "USDT"
    }
    
    # Wallex Fee Structure by Market Type & Level
    if "TMN" in symbol:
        # Toman pairs: Maker/Taker fees (Level 1 ~ 0.35% - 0.4%)
        cfg["maker_fee"] = 0.0020  # 0.20% Maker
        cfg["taker_fee"] = 0.0035  # 0.35% Taker
        cfg["target_profit_bps"] = 55   # +0.55% target to cover round-trip fee
        cfg["stop_loss_bps"] = 35       # -0.35% hard stop
        cfg["capital_quote"] = 30_000_000.0  # 30M TMN
    else:
        # Crypto-to-Crypto pairs (e.g., BTCUSDT)
        cfg["maker_fee"] = 0.0010  # 0.10% Maker
        cfg["taker_fee"] = 0.0015  # 0.15% Taker
        cfg["target_profit_bps"] = 25   # +0.25%
        cfg["stop_loss_bps"] = 20       # -0.20%
        cfg["capital_quote"] = 500.0         # 500 USDT

    return cfg

class WallexLiveTester:
    def __init__(self, config):
        self.cfg = config
        self.symbol = config["symbol"]
        self.cash = config["capital_quote"]
        self.initial_cash = self.cash
        self.maker_fee = config["maker_fee"]
        self.taker_fee = config["taker_fee"]
        
        # Position tracking
        self.in_position = False
        self.entry_price = 0.0
        self.position_qty = 0.0
        self.entry_time = 0.0
        self.entry_cost = 0.0
        
        # Statistics
        self.trades = 0
        self.wins = 0
        self.losses = 0
        self.total_realized_pnl = 0.0
        self.running = True

    def fetch_orderbook(self):
        try:
            url = f"{WALLEX_BASE_URL}/depth?symbol={self.symbol}"
            res = requests.get(url, timeout=3.5)
            if res.status_code == 200:
                data = res.json()
                if data.get("success") and "result" in data:
                    bids = data["result"].get("bid", [])
                    asks = data["result"].get("ask", [])
                    if bids and asks:
                        best_bid = float(bids[0]["price"])
                        bid_vol = float(bids[0]["quantity"])
                        best_ask = float(asks[0]["price"])
                        ask_vol = float(asks[0]["quantity"])
                        return best_bid, bid_vol, best_ask, ask_vol
        except Exception:
            pass
        return None, None, None, None

    def execute_cycle(self):
        print(f"======================================================================")
        print(f" [ATRIA-V14.0] WALLEX ADAPTIVE ENGINE | SYMBOL: {self.symbol}")
        print(f" Capital: {self.cash:,.2f} {self.cfg['quote_currency']} | Maker Fee: {self.maker_fee*100:.2f}% | Taker Fee: {self.taker_fee*100:.2f}%")
        print(f" Target: +{self.cfg['target_profit_bps']/100:.2f}% | Stop: -{self.cfg['stop_loss_bps']/100:.2f}%")
        print(f"======================================================================")

        cycle_count = 0
        while self.running:
            cycle_count += 1
            best_bid, bid_vol, best_ask, ask_vol = self.fetch_orderbook()
            
            if not best_bid or not best_ask:
                time.sleep(1.0)
                continue

            spread_val = best_ask - best_bid
            spread_pct = (spread_val / best_bid) * 100.0
            imbalance = bid_vol / (ask_vol + 1e-9)

            now_str = time.strftime("%H:%M:%S")

            if not self.in_position:
                # ENTRY CONDITIONS: Imbalance pressure + Adequate spread filtering
                # Maker entry simulation inside bid-ask
                if imbalance >= 1.5 and spread_pct <= 0.15:
                    # Place Maker Buy at best_bid
                    buy_price = best_bid
                    alloc = self.cash * 0.50
                    self.position_qty = alloc / buy_price
                    fee = alloc * self.maker_fee
                    self.entry_cost = alloc + fee
                    self.cash -= self.entry_cost
                    self.entry_price = buy_price
                    self.entry_time = time.time()
                    self.in_position = True
                    print(f"[{cycle_count:04d}] {now_str} | [BUY_FILLED_MAKER] Price: {buy_price:,.2f} | Qty: {self.position_qty:.6f} | Fee: {fee:,.2f}")
                else:
                    print(f"[{cycle_count:04d}] {now_str} | SCANNING | Bid: {best_bid:,.2f} | Ask: {best_ask:,.2f} | Spread: {spread_pct:.2f}% | Imbal: {imbalance:.2f}x")
            else:
                # MANAGE POSITION
                elapsed = time.time() - self.entry_time
                current_pnl_pct = ((best_bid - self.entry_price) / self.entry_price) * 100.0
                
                target_pct = self.cfg["target_profit_bps"] / 100.0
                stop_pct = -(self.cfg["stop_loss_bps"] / 100.0)

                should_exit = False
                exit_reason = ""
                exit_price = best_bid

                if current_pnl_pct >= target_pct:
                    should_exit = True
                    exit_reason = "TAKE_PROFIT"
                elif current_pnl_pct <= stop_pct:
                    should_exit = True
                    exit_reason = "STOP_LOSS"
                elif elapsed > 60.0:
                    should_exit = True
                    exit_reason = "TIMEOUT_60S"

                if should_exit:
                    gross_revenue = self.position_qty * exit_price
                    exit_fee = gross_revenue * self.taker_fee
                    net_revenue = gross_revenue - exit_fee
                    trade_pnl = net_revenue - self.entry_cost
                    trade_pnl_pct = (trade_pnl / self.entry_cost) * 100.0

                    self.cash += net_revenue
                    self.total_realized_pnl += trade_pnl
                    self.trades += 1
                    if trade_pnl > 0:
                        self.wins += 1
                    else:
                        self.losses += 1

                    self.in_position = False
                    print(f"[{cycle_count:04d}] {now_str} | [{exit_reason}] ExitPrice: {exit_price:,.2f} | NetPnL: {trade_pnl:+,.2f} ({trade_pnl_pct:+.2f}%) | Hold: {elapsed:.1f}s")
                else:
                    print(f"[{cycle_count:04d}] {now_str} | HOLDING | PnL: {current_pnl_pct:+.2f}% | Elapsed: {elapsed:.1f}s | CurBid: {best_bid:,.2f}")

            time.sleep(1.5)

    def print_summary(self):
        win_rate = (self.wins / self.trades * 100.0) if self.trades > 0 else 0.0
        nav = self.cash
        print("\n======================================================================")
        print(f" Total Trades Completed: {self.trades}")
        print(f" Win Rate              : {win_rate:.1f}% ({self.wins} W / {self.losses} L)")
        print(f" Realized Net PnL      : {self.total_realized_pnl:+,.2f} {self.cfg['quote_currency']}")
        print(f" Final Account NAV     : {nav:,.2f} {self.cfg['quote_currency']}")
        print("======================================================================\n")

if __name__ == "__main__":
    symbol_input = sys.argv[1] if len(sys.argv) > 1 else "BTCTMN"
    cfg = make_cfg(symbol_input, level=1)
    tester = WallexLiveTester(cfg)

    def sig_handler(sig, frame):
        tester.running = False
        tester.print_summary()
        sys.exit(0)

    signal.signal(signal.SIGINT, sig_handler)
    tester.execute_cycle()
