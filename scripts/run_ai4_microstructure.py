# -*- coding: utf-8 -*-
"""
[ATRIA-AI4] MICROSTRUCTURE SCALPING ENGINE (WALLEX LIVE TESTER)
Strictly preserves the 4th AI logic and connects it to real Wallex Live Orderbook.
Robustly handles warming up cycles and out-of-order ticks.
"""

from __future__ import annotations
from collections import deque
from dataclasses import dataclass
from math import isfinite
from typing import Deque, Dict, Optional, Any
import sys
import time
import signal
import requests

WALLEX_BASE_URL = "https://api.wallex.ir/v1"


@dataclass
class Config:
    fee_bps_per_side: float = 20.0
    slippage_bps_per_side: float = 1.0
    extra_safety_bps: float = 1.0

    lookback_seconds: float = 30.0
    min_samples: int = 10
    max_spread_bps: float = 15.0
    min_net_edge_bps: float = 6.0
    entry_score: float = 0.65
    exit_score: float = 0.35
    cooldown_seconds: float = 8.0
    flat_wait_seconds: float = 10.0
    breakout_hold_seconds: float = 2.0
    max_signal_age_seconds: float = 1.5

    stop_atr_multiple: float = 1.4
    take_atr_multiple: float = 1.8
    max_position_seconds: float = 180.0
    max_daily_loss_fraction: float = 0.02

    min_momentum_bps: float = 1.5
    min_imbalance: float = 0.10
    min_trade_flow: float = 0.05
    min_breakout_atr: float = 0.10
    volatility_floor_bps: float = 0.5


@dataclass
class Tick:
    ts: float
    last: float
    bid: float
    ask: float
    bid_qty: float
    ask_qty: float
    trade_side: str = "unknown"
    trade_qty: float = 0.0


class MicrostructureScalper:
    def __init__(self, config: Optional[Config] = None):
        self.cfg = config or Config()
        self.ticks: Deque[Tick] = deque(maxlen=5000)
        self.last_action_ts = 0.0
        self.flat_since: Optional[float] = None
        self.breakout_since: Optional[float] = None
        self.position = False
        self.entry_price: Optional[float] = None
        self.entry_ts: Optional[float] = None
        self.highest_since_entry: Optional[float] = None
        self.lowest_since_entry: Optional[float] = None

    @staticmethod
    def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
        return max(lo, min(hi, x))

    @staticmethod
    def _bps(a: float, b: float) -> float:
        return ((a / b) - 1.0) * 10_000.0 if b > 0 else 0.0

    def _parse(self, raw: Dict[str, Any]) -> Tick:
        t = Tick(
            ts=float(raw["ts"]),
            last=float(raw["last"]),
            bid=float(raw["bid"]),
            ask=float(raw["ask"]),
            bid_qty=max(0.0, float(raw.get("bid_qty", 0.0))),
            ask_qty=max(0.0, float(raw.get("ask_qty", 0.0))),
            trade_side=str(raw.get("trade_side", "unknown")).lower(),
            trade_qty=max(0.0, float(raw.get("trade_qty", 0.0))),
        )
        vals = (t.ts, t.last, t.bid, t.ask, t.bid_qty, t.ask_qty, t.trade_qty)
        if not all(isfinite(v) for v in vals):
            raise ValueError("Non-finite market data")
        if min(t.last, t.bid, t.ask) <= 0 or t.ask < t.bid:
            raise ValueError("Invalid price / crossed order book")
        if t.ts <= 0:
            raise ValueError("Invalid timestamp")
        return t

    def _window(self, now: float):
        while self.ticks and now - self.ticks[0].ts > self.cfg.lookback_seconds:
            self.ticks.popleft()
        return list(self.ticks)

    def _features(self, w):
        t = w[-1]
        mid = (t.bid + t.ask) / 2.0
        spread_bps = self._bps(t.ask, t.bid)
        total_depth = t.bid_qty + t.ask_qty
        imbalance = ((t.bid_qty - t.ask_qty) / total_depth) if total_depth else 0.0

        microprice = (
            (t.ask * t.bid_qty + t.bid * t.ask_qty) / total_depth
            if total_depth else mid
        )
        microprice_bps = self._bps(microprice, mid)

        first = w[0]
        momentum_bps = self._bps(mid, (first.bid + first.ask) / 2.0)

        signed = 0.0
        total = 0.0
        for x in w:
            q = x.trade_qty
            total += q
            if x.trade_side == "buy":
                signed += q
            elif x.trade_side == "sell":
                signed -= q
        trade_flow = signed / total if total else 0.0

        returns = []
        for a, b in zip(w, w[1:]):
            if a.last > 0:
                returns.append(abs(self._bps(b.last, a.last)))
        atr_bps = sum(returns) / len(returns) if returns else 0.0
        atr_bps = max(atr_bps, self.cfg.volatility_floor_bps)

        recent_high = max(x.last for x in w[:-1]) if len(w) > 1 else t.last
        recent_low = min(x.last for x in w[:-1]) if len(w) > 1 else t.last

        return {
            "mid": mid, "spread_bps": spread_bps, "imbalance": imbalance,
            "microprice_bps": microprice_bps, "momentum_bps": momentum_bps,
            "trade_flow": trade_flow,
            "atr_bps": atr_bps, "recent_high": recent_high,
            "recent_low": recent_low,
        }

    def _friction_bps(self, spread_bps: float) -> float:
        return (
            2.0 * self.cfg.fee_bps_per_side
            + 2.0 * self.cfg.slippage_bps_per_side
            + spread_bps
            + self.cfg.extra_safety_bps
        )

    def on_market_data(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        t = self._parse(raw)
        if self.ticks and t.ts < self.ticks[-1].ts:
            return {"action": "HOLD", "reason": "out_of_order_tick", "position": self.position}

        self.ticks.append(t)
        w = self._window(t.ts)
        if len(w) < self.cfg.min_samples:
            return {
                "action": "HOLD",
                "reason": "warming_up",
                "samples": len(w),
                "required": self.cfg.min_samples,
                "position": self.position,
                "mid": (t.bid + t.ask) / 2.0,
            }

        f = self._features(w)
        friction = self._friction_bps(f["spread_bps"])

        if abs(f["momentum_bps"]) < self.cfg.min_momentum_bps * 0.5:
            if self.flat_since is None:
                self.flat_since = t.ts
        else:
            self.flat_since = None

        breakout = t.last > f["recent_high"] * (
            1.0 + self.cfg.min_breakout_atr * f["atr_bps"] / 10_000.0
        )
        if breakout:
            if self.breakout_since is None:
                self.breakout_since = t.ts
        else:
            self.breakout_since = None

        mom = self._clamp(
            (f["momentum_bps"] - self.cfg.min_momentum_bps) /
            max(4.0 * f["atr_bps"], 1.0)
        )
        imb = self._clamp((f["imbalance"] - self.cfg.min_imbalance) / 0.55)
        flow = self._clamp((f["trade_flow"] - self.cfg.min_trade_flow) / 0.70)
        micro = self._clamp(f["microprice_bps"] / max(3.0 * f["atr_bps"], 1.0))
        persistence = (
            self._clamp((t.ts - self.breakout_since) /
                        self.cfg.breakout_hold_seconds)
            if self.breakout_since is not None else 0.0
        )
        score = 0.30 * mom + 0.22 * imb + 0.22 * flow + 0.14 * micro + 0.12 * persistence

        if f["spread_bps"] > self.cfg.max_spread_bps:
            return self._result("HOLD", "spread_too_wide", score, f, friction)
        if friction >= max(f["momentum_bps"], 0.0):
            if not self.position:
                return self._result("HOLD", "cost_exceeds_observed_move",
                                    score, f, friction)

        if t.ts - self.last_action_ts < self.cfg.cooldown_seconds:
            return self._result("HOLD", "cooldown", score, f, friction)

        if not self.position:
            if (self.flat_since is not None and
                    t.ts - self.flat_since < self.cfg.flat_wait_seconds):
                return self._result("HOLD", "flat_market_wait", score, f, friction)

            if (score >= self.cfg.entry_score
                    and f["momentum_bps"] >= self.cfg.min_momentum_bps
                    and f["imbalance"] > self.cfg.min_imbalance
                    and f["trade_flow"] > self.cfg.min_trade_flow
                    and self.breakout_since is not None
                    and t.ts - self.breakout_since >= self.cfg.breakout_hold_seconds
                    and f["momentum_bps"] > friction + self.cfg.min_net_edge_bps):
                self.position = True
                self.entry_price = t.ask
                self.entry_ts = t.ts
                self.highest_since_entry = t.last
                self.lowest_since_entry = t.last
                self.last_action_ts = t.ts
                return self._result("BUY", "confirmed_positive_order_flow",
                                    score, f, friction)
            return self._result("HOLD", "no_positive_net_edge", score, f, friction)

        self.highest_since_entry = max(self.highest_since_entry or t.last, t.last)
        self.lowest_since_entry = min(self.lowest_since_entry or t.last, t.last)
        entry = self.entry_price or t.bid
        pnl_bps = self._bps(t.bid, entry)
        age = t.ts - (self.entry_ts or t.ts)
        stop_bps = self.cfg.stop_atr_multiple * f["atr_bps"]
        target_bps = max(self.cfg.take_atr_multiple * f["atr_bps"],
                         friction + self.cfg.min_net_edge_bps)

        reason = None
        if pnl_bps <= -stop_bps:
            reason = "volatility_stop"
        elif pnl_bps >= target_bps:
            reason = "net_target_reached"
        elif score <= self.cfg.exit_score and f["trade_flow"] < 0:
            reason = "order_flow_reversal"
        elif age >= self.cfg.max_position_seconds:
            reason = "time_exit"

        if reason:
            self.position = False
            self.entry_price = self.entry_ts = None
            self.highest_since_entry = self.lowest_since_entry = None
            self.last_action_ts = t.ts
            self.flat_since = t.ts
            return self._result("SELL", reason, score, f, friction, pnl_bps)

        return self._result("HOLD", "manage_open_position", score, f, friction, pnl_bps)

    def _result(self, action, reason, score, features, friction, pnl_bps=None):
        return {
            "action": action,
            "reason": reason,
            "score": round(score, 4),
            "friction_bps": round(friction, 2),
            "unrealized_pnl_bps": (round(pnl_bps, 2) if pnl_bps is not None else 0.0),
            "position": self.position,
            "mid": round(features["mid"], 1),
            "momentum_bps": round(features["momentum_bps"], 2),
            "imbalance": round(features["imbalance"], 3),
        }


# =============================================================== WALLEX RUNNER
def fetch_wallex_snapshot(symbol="BTCTMN"):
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
                    mid = (b_p + a_p) / 2.0
                    return {
                        "ts": time.time(),
                        "last": mid,
                        "bid": b_p,
                        "ask": a_p,
                        "bid_qty": b_q,
                        "ask_qty": a_q,
                        "trade_side": "buy" if b_q > a_q else "sell",
                        "trade_qty": min(b_q, a_q) * 0.1,
                    }
    except Exception:
        pass
    return None


def main():
    symbol = sys.argv[1] if len(sys.argv) > 1 else "BTCTMN"
    cfg = Config(fee_bps_per_side=20.0, min_net_edge_bps=6.0)
    engine = MicrostructureScalper(cfg)

    capital_tmn = 30_000_000.0
    pos_qty = 0.0
    entry_p = 0.0
    total_pnl_tmn = 0.0
    trades = 0
    wins = 0

    print("======================================================================")
    print(f" [ATRIA-AI4] MICROSTRUCTURE SIGNAL ENGINE | SYMBOL: {symbol}")
    print(f" Friction/Side: {cfg.fee_bps_per_side} bps | Net Edge Target: {cfg.min_net_edge_bps} bps")
    print("======================================================================")

    def handle_exit(s, f):
        wr = (wins / trades * 100) if trades else 0
        print("\n======================================================================")
        print(f" Trades: {trades} | Win Rate: {wr:.1f}% ({wins}W / {trades-wins}L)")
        print(f" Net Realized PnL: {total_pnl_tmn:+,.1f} TMN | Final Capital: {capital_tmn + total_pnl_tmn:,.1f} TMN")
        print("======================================================================\n")
        sys.exit(0)

    signal.signal(signal.SIGINT, handle_exit)

    cycle = 0
    while True:
        cycle += 1
        snap = fetch_wallex_snapshot(symbol)
        now = time.strftime("%H:%M:%S")

        if not snap:
            time.sleep(1.0)
            continue

        res = engine.on_market_data(snap)
        act = res.get("action", "HOLD")
        reason = res.get("reason", "unknown")
        has_pos = res.get("position", False)

        if act == "BUY":
            entry_p = snap["ask"]
            pos_qty = (capital_tmn * 0.5) / entry_p
            score_val = res.get("score", 0.0)
            print(f"[{cycle:04d}] {now} | >>> [BUY_SIGNAL] Price: {entry_p:,.0f} | Score: {score_val} | Reason: {reason}")
        elif act == "SELL":
            exit_p = snap["bid"]
            gross_pnl = (exit_p - entry_p) * pos_qty
            fee_tmn = (entry_p * pos_qty + exit_p * pos_qty) * (cfg.fee_bps_per_side / 10000.0)
            net_pnl = gross_pnl - fee_tmn
            total_pnl_tmn += net_pnl
            trades += 1
            if net_pnl > 0:
                wins += 1
            print(f"[{cycle:04d}] {now} | <<< [SELL_SIGNAL] Price: {exit_p:,.0f} | NetPnL: {net_pnl:+,.1f} TMN | Reason: {reason}")
        else:
            if reason == "warming_up":
                samples = res.get("samples", 0)
                req = res.get("required", 10)
                mid_val = res.get("mid", 0.0)
                print(f"[{cycle:04d}] {now} | WARMING_UP | Samples: {samples}/{req} | Mid: {mid_val:,.0f}")
            elif has_pos:
                pnl_bps = res.get("unrealized_pnl_bps", 0.0)
                mid_val = res.get("mid", 0.0)
                print(f"[{cycle:04d}] {now} | POSITION_OPEN | PnL: {pnl_bps:+.1f}bps | Mid: {mid_val:,.0f} | Reason: {reason}")
            else:
                mid_val = res.get("mid", 0.0)
                score_val = res.get("score", 0.0)
                mom_val = res.get("momentum_bps", 0.0)
                print(f"[{cycle:04d}] {now} | MONITORING | Mid: {mid_val:,.0f} | Score: {score_val} | Mom: {mom_val}bps | Reason: {reason}")

        time.sleep(1.2)


if __name__ == "__main__":
    main()
