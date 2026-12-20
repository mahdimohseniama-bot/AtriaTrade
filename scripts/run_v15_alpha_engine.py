# -*- coding: utf-8 -*-
"""
[ATRIA-V15] HYBRID ALPHA ENGINE (WALLEX BTCTMN SPECIALIZED)
Advanced Microstructure Orderbook Dynamics + Dual Maker Flow + Friction Defense
Engineered specifically for beating local exchange fee tiers.
"""

from __future__ import annotations
import sys
import time
import signal
import requests
from collections import deque
from dataclasses import dataclass
from typing import Deque, Dict, Optional, Any

WALLEX_BASE_URL = "https://api.wallex.ir/v1"

@dataclass
class EngineConfig:
    symbol: str = "BTCTMN"
    capital_tmn: float = 30_000_000.0
    allocation_ratio: float = 0.50     # 50% capital per trade = 15M TMN
    maker_fee_pct: float = 0.0020       # 0.20% maker fee
    taker_fee_pct: float = 0.0035       # 0.35% emergency taker fee
    
    # Microstructure thresholds
    min_order_imbalance: float = 0.18   # Buyer book weight dominance
    min_spread_bps: float = 0.5         # Min spread to justify maker entry
    target_net_profit_pct: float = 0.0045 # Target +0.45% net move (~60k TMN on 15M)
    stop_loss_pct: float = 0.0038       # Hard stop -0.38%
    max_hold_seconds: int = 150         # Max hold before evaluating maker trail
    poll_interval: float = 1.0


class AlphaMicroEngine:
    def __init__(self, config: EngineConfig):
        self.cfg = config
        self.history: Deque[Dict[str, float]] = deque(maxlen=60)
        self.in_position = False
        self.entry_price = 0.0
        self.entry_qty = 0.0
        self.entry_time = 0.0
        self.target_price = 0.0
        self.stop_price = 0.0
        self.trade_count = 0
        self.win_count = 0
        self.realized_pnl_tmn = 0.0

    def calculate_microprice(self, bid: float, ask: float, b_qty: float, a_qty: float) -> float:
        total = b_qty + a_qty
        if total <= 0:
            return (bid + ask) / 2.0
        return (ask * b_qty + bid * a_qty) / total

    def evaluate(self, snap: Dict[str, Any]) -> Dict[str, Any]:
        bid = snap["bid"]
        ask = snap["ask"]
        b_qty = snap["bid_qty"]
        a_qty = snap["ask_qty"]
        mid = (bid + ask) / 2.0
        spread_bps = ((ask / bid) - 1.0) * 10_000.0 if bid > 0 else 0.0
        
        tot_qty = b_qty + a_qty
        imbalance = ((b_qty - a_qty) / tot_qty) if tot_qty > 0 else 0.0
        microprice = self.calculate_microprice(bid, ask, b_qty, a_qty)

        self.history.append({
            "mid": mid,
            "micro": microprice,
            "imb": imbalance,
            "ts": snap["ts"]
        })

        if len(self.history) < 5:
            return {"action": "WARMING", "samples": len(self.history), "mid": mid}

        # Short trend analysis (last 5 samples)
        oldest = self.history[-5]
        momentum_bps = ((mid / oldest["mid"]) - 1.0) * 10_000.0

        # State 1: In Position -> Position Risk Manager
        if self.in_position:
            elapsed = time.time() - self.entry_time
            current_bid = bid
            gross_pct = (current_bid - self.entry_price) / self.entry_price
            
            # Check Take Profit
            if current_bid >= self.target_price:
                return self._exit_trade(current_bid, "TAKE_PROFIT_HIT", maker=True)

            # Check Hard Stop Loss
            if current_bid <= self.stop_price:
                return self._exit_trade(current_bid, "STOP_LOSS_TRIGGERED", maker=False)

            # Check Order Flow Reversal (Severe book flip against us)
            if imbalance < -0.35 and momentum_bps < -2.0 and elapsed > 20:
                return self._exit_trade(current_bid, "ORDERBOOK_COLLAPSE_EXIT", maker=False)

            # Timeout exit (Trail Maker Exit)
            if elapsed >= self.cfg.max_hold_seconds:
                # If profitable or break-even, try to exit at ask or current bid
                return self._exit_trade(current_bid, "TIMEOUT_ROTATION", maker=False)

            return {
                "action": "HOLD",
                "elapsed": int(elapsed),
                "unrealized_pct": gross_pct * 100.0,
                "current_price": current_bid,
                "target": self.target_price,
                "stop": self.stop_price
            }

        # State 2: Monitoring -> Entry Signal Detection
        # Require:
        # 1. Strong Buyer Imbalance (buyers outnumber sellers)
        # 2. Microprice trending above Mid (aggressive buying pressure)
        # 3. Positive micro-momentum
        # 4. Healthy spread (not zero, not abnormally wide)
        if (imbalance >= self.cfg.min_order_imbalance and 
            microprice > mid and 
            momentum_bps >= 0.8 and 
            spread_bps >= self.cfg.min_spread_bps):
            
            # Enter as Maker on Best Bid (queue capture)
            entry_p = bid
            self.in_position = True
            self.entry_price = entry_p
            trade_capital = self.cfg.capital_tmn * self.cfg.allocation_ratio
            self.entry_qty = trade_capital / entry_p
            self.entry_time = time.time()
            
            # Target = Entry + fees + target net move
            roundtrip_fee = 2 * self.cfg.maker_fee_pct
            total_target_pct = roundtrip_fee + self.cfg.target_net_profit_pct
            self.target_price = entry_p * (1.0 + total_target_pct)
            self.stop_price = entry_p * (1.0 - self.cfg.stop_loss_pct)
            
            return {
                "action": "ENTRY_MAKER",
                "price": entry_p,
                "qty": self.entry_qty,
                "target": self.target_price,
                "stop": self.stop_price,
                "imbalance": imbalance,
                "mom_bps": momentum_bps
            }

        return {
            "action": "SCAN",
            "mid": mid,
            "imbalance": imbalance,
            "mom_bps": momentum_bps,
            "spread_bps": spread_bps
        }

    def _exit_trade(self, exit_price: float, reason: str, maker: bool) -> Dict[str, Any]:
        pos_val = self.entry_price * self.entry_qty
        exit_val = exit_price * self.entry_qty
        gross_pnl = exit_val - pos_val
        
        entry_fee = pos_val * self.cfg.maker_fee_pct
        exit_fee = exit_val * (self.cfg.maker_fee_pct if maker else self.cfg.taker_fee_pct)
        total_fee = entry_fee + exit_fee
        net_pnl = gross_pnl - total_fee

        self.in_position = False
        self.trade_count += 1
        self.realized_pnl_tmn += net_pnl
        if net_pnl > 0:
            self.win_count += 1

        return {
            "action": "EXIT",
            "reason": reason,
            "exit_price": exit_price,
            "net_pnl_tmn": net_pnl,
            "net_pnl_pct": (net_pnl / pos_val) * 100.0,
            "fee_tmn": total_fee,
            "maker_exit": maker
        }


def fetch_wallex_depth(symbol="BTCTMN") -> Optional[Dict[str, Any]]:
    try:
        r = requests.get(f"{WALLEX_BASE_URL}/depth?symbol={symbol}", timeout=2.0)
        if r.status_code == 200:
            d = r.json()
            if d.get("success") and "result" in d:
                bids = d["result"].get("bid", [])
                asks = d["result"].get("ask", [])
                if bids and asks:
                    b_p, b_q = float(bids[0]["price"]), float(bids[0]["quantity"])
                    a_p, a_q = float(asks[0]["price"]), float(asks[0]["quantity"])
                    return {
                        "ts": time.time(),
                        "bid": b_p,
                        "ask": a_p,
                        "bid_qty": b_q,
                        "ask_qty": a_q
                    }
    except Exception:
        pass
    return None


def main():
    cfg = EngineConfig(symbol="BTCTMN")
    engine = AlphaMicroEngine(cfg)

    print("======================================================================")
    print(f" [ATRIA-V15] ALPHA MICROSTRUCTURE ENGINE | PAIR: {cfg.symbol}")
    print(f" Capital: {cfg.capital_tmn:,.0f} TMN | Allocation: {cfg.allocation_ratio*100:.0f}%")
    print(f" Maker Fee: {cfg.maker_fee_pct*100:.2f}% | Target Net Profit: {cfg.target_net_profit_pct*100:.2f}%")
    print("======================================================================")

    def sigint_handler(sig, frame):
        wr = (engine.win_count / engine.trade_count * 100.0) if engine.trade_count > 0 else 0.0
        print("\n======================================================================")
        print(" [ATRIA-V15] SESSION SUMMARY REPORT")
        print(f" Total Trades: {engine.trade_count} | Wins: {engine.win_count} | Win Rate: {wr:.1f}%")
        print(f" Net Realized PnL: {engine.realized_pnl_tmn:+,.2f} TMN")
        print(f" Final Simulated Capital: {cfg.capital_tmn + engine.realized_pnl_tmn:,.2f} TMN")
        print("======================================================================\n")
        sys.exit(0)

    signal.signal(signal.SIGINT, sigint_handler)

    tick = 0
    while True:
        tick += 1
        now_str = time.strftime("%H:%M:%S")
        snap = fetch_wallex_depth(cfg.symbol)

        if not snap:
            time.sleep(cfg.poll_interval)
            continue

        res = engine.evaluate(snap)
        act = res["action"]

        if act == "WARMING":
            print(f"[{tick:04d}] {now_str} | WARMING_UP | Samples: {res['samples']}/5 | Mid: {res['mid']:,.0f}")
        elif act == "SCAN":
            print(f"[{tick:04d}] {now_str} | SCANNING | Mid: {res['mid']:,.0f} | Imb: {res['imbalance']:+.2f} | Mom: {res['mom_bps']:+.1f}bps | Sprd: {res['spread_bps']:.1f}bps")
        elif act == "ENTRY_MAKER":
            print(f"[{tick:04d}] {now_str} | >>> [ENTRY_MAKER_FILLED] Price: {res['price']:,.0f} | Target: {res['target']:,.0f} | Stop: {res['stop']:,.0f}")
        elif act == "HOLD":
            print(f"[{tick:04d}] {now_str} | IN_POSITION | Hold: {res['elapsed']}s | PnL: {res['unrealized_pct']:+.2f}% | Price: {res['current_price']:,.0f}")
        elif act == "EXIT":
            print(f"[{tick:04d}] {now_str} | <<< [POSITION_CLOSED] Reason: {res['reason']} | NetPnL: {res['net_pnl_tmn']:+,.1f} TMN ({res['net_pnl_pct']:+.2f}%)")

        time.sleep(cfg.poll_interval)


if __name__ == "__main__":
    main()
