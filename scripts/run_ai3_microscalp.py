# -*- coding: utf-8 -*-
"""
[ATRIA-AI3] MICRO-SCALP ENGINE WITH ECONOMIC GATE (WALLEX LIVE TESTER)
Strictly preserves the 3rd AI logic and connects it to real Wallex Live Orderbook.
"""

from __future__ import annotations
from collections import deque, Counter
from dataclasses import dataclass
from typing import Optional, Dict, Any
import sys
import time
import signal
import requests

WALLEX_BASE_URL = "https://api.wallex.ir/v1"

@dataclass
class Cfg:
    capital: float = 30_000_000.0      # 30M TMN
    fee_rate: float = 0.0020           # 0.20% Maker / Base fee per side
    slippage_bps: float = 1.0
    min_net_bps: float = 8.0           # Minimum net profit target in BPS

    window_sec: float = 120.0          # Stats window
    # --- flat / breakout ---
    flat_tol_bps: float = 1.5          # Tolerance for "Flat"
    flat_min_sec: float = 10.0         # Min flat duration
    trigger_bps: float = 3.0           # Breakout trigger
    confirm_sec: float = 4.0           # Confirmation delay
    hold_ratio: float = 0.6            # Breakout floor hold ratio
    max_chase_bps: float = 25.0        # Max chase limit
    imb_min: float = 0.10              # Min buyer imbalance
    # --- range ---
    use_range_mode: bool = True
    range_entry_pct: float = 0.20
    range_min_slope_bps: float = -3.0
    # --- exit ---
    tp_capture: float = 0.7
    rr_min: float = 1.5
    max_hold_sec: float = 180.0
    # --- risk ---
    risk_pct: float = 0.01
    max_alloc_pct: float = 0.5
    qty_step: float = 0.00001
    cooldown_sec: float = 15.0
    max_consec_losses: int = 4
    pause_after_losses_sec: float = 600.0
    daily_loss_limit_pct: float = 0.02


class Position:
    __slots__ = ("entry", "qty", "tp", "sl", "t0", "cost_bps", "tp_bps", "be", "mode")

    def __init__(self, entry, qty, tp, sl, t0, cost_bps, tp_bps, mode):
        self.entry, self.qty, self.tp, self.sl, self.t0 = entry, qty, tp, sl, t0
        self.cost_bps, self.tp_bps, self.be, self.mode = cost_bps, tp_bps, False, mode


class MicroScalpEngine:
    def __init__(self, cfg: Cfg):
        self.c = cfg
        self.buf = deque()
        self.pos: Optional[Position] = None
        self.pending: Optional[Dict[str, Any]] = None
        self.flat_ref = None
        self.flat_since = None
        self.last_flat_ts = None
        self.last_exit_ts = -1e18
        self.halted_until = -1e18
        self.consec_losses = 0
        self.day_key = None
        self.day_pnl = 0.0
        self.total_pnl = 0.0
        self.trades = 0
        self.wins = 0
        self.skips: Counter = Counter()

    def _push(self, ts, mid):
        self.buf.append((ts, mid))
        lim = ts - self.c.window_sec
        while self.buf and self.buf[0][0] < lim:
            self.buf.popleft()

    def _range_stats(self):
        mids = [m for _, m in self.buf]
        lo, hi = min(mids), max(mids)
        mid = mids[-1]
        return lo, hi, (hi - lo) / mid * 1e4

    def _slope_bps(self, ts, secs=30.0):
        ref = None
        for t, m in self.buf:
            if t >= ts - secs:
                ref = m
                break
        if ref is None:
            return 0.0
        return (self.buf[-1][1] - ref) / ref * 1e4

    def _roll_day(self, ts):
        k = int(ts // 86400)
        if k != self.day_key:
            self.day_key, self.day_pnl = k, 0.0

    def _cost_bps(self, bid, ask):
        spread = (ask - bid) / ((ask + bid) / 2) * 1e4
        return 2 * self.c.fee_rate * 1e4 + spread + self.c.slippage_bps, spread

    def _update_flat(self, ts, mid):
        c = self.c
        if self.flat_ref is None:
            self.flat_ref, self.flat_since, self.last_flat_ts = mid, ts, ts
            return None
        dev = (mid - self.flat_ref) / self.flat_ref * 1e4
        if abs(dev) <= c.flat_tol_bps:
            self.last_flat_ts = ts
            return None
        if abs(dev) < c.trigger_bps:
            if ts - self.last_flat_ts > 10:
                self.flat_ref, self.flat_since, self.last_flat_ts = mid, ts, ts
            return None
        flat_dur = self.last_flat_ts - self.flat_since
        ev = None
        if dev > 0 and flat_dur >= c.flat_min_sec:
            ev = {"level": self.flat_ref, "t0": ts, "brk": mid, "peak": mid, "flat_dur": flat_dur}
        elif dev < 0:
            self.skips["breakdown_ignored"] += 1
        self.flat_ref, self.flat_since, self.last_flat_ts = mid, ts, ts
        return ev

    def on_tick(self, ts: float, bid: float, ask: float,
                bid_qty: Optional[float] = None, ask_qty: Optional[float] = None):
        mid = (bid + ask) / 2
        self._push(ts, mid)
        self._roll_day(ts)
        ev = self._update_flat(ts, mid)
        if self.pos:
            return self._manage(ts, bid, ask)
        if ts < self.halted_until or ts - self.last_exit_ts < self.c.cooldown_sec:
            return None
        if self.day_pnl <= -self.c.daily_loss_limit_pct * self.c.capital:
            self.skips["daily_loss_halt"] += 1
            return None
        if len(self.buf) < 10:
            return None

        if ev and not self.pending:
            self.pending = ev
        if self.pending:
            act = self._confirm_breakout(ts, mid, bid, ask, bid_qty, ask_qty)
            if act:
                return act
        if self.c.use_range_mode and not self.pending:
            return self._range_entry(ts, mid, bid, ask, bid_qty, ask_qty)
        return None

    def _confirm_breakout(self, ts, mid, bid, ask, bq, aq):
        c, p = self.c, self.pending
        p["peak"] = max(p["peak"], mid)
        floor = p["level"] + c.hold_ratio * (p["brk"] - p["level"])
        if mid < floor:
            self.pending = None
            self.skips["fakeout"] += 1
            return None
        if ts - p["t0"] < c.confirm_sec:
            return None
        self.pending = None
        if (mid - p["level"]) / p["level"] * 1e4 > c.max_chase_bps:
            self.skips["chase_too_far"] += 1
            return None
        if not self._imbalance_ok(bq, aq):
            self.skips["imbalance"] += 1
            return None
        return self._try_enter(ts, bid, ask, "breakout")

    def _range_entry(self, ts, mid, bid, ask, bq, aq):
        c = self.c
        if ts - self.buf[0][0] < c.window_sec * 0.6:
            return None
        lo, hi, rng_bps = self._range_stats()
        if hi <= lo:
            return None
        pos_in = (mid - lo) / (hi - lo)
        if pos_in > c.range_entry_pct:
            return None
        if self._slope_bps(ts) < c.range_min_slope_bps:
            self.skips["falling_knife"] += 1
            return None
        if not self._imbalance_ok(bq, aq):
            self.skips["imbalance"] += 1
            return None
        return self._try_enter(ts, bid, ask, "range")

    def _imbalance_ok(self, bq, aq):
        if bq is None or aq is None or (bq + aq) <= 0:
            return True
        return (bq - aq) / (bq + aq) >= self.c.imb_min

    def _try_enter(self, ts, bid, ask, mode):
        c = self.c
        _, _, rng_bps = self._range_stats()
        cost_bps, spread_bps = self._cost_bps(bid, ask)
        expected = c.tp_capture * rng_bps
        need = cost_bps + c.min_net_bps
        if expected < need:
            self.skips["edge_below_cost"] += 1
            return None
        tp_bps = expected
        sl_bps = max(tp_bps / c.rr_min, cost_bps * 0.5)
        entry = ask
        tp = entry * (1 + tp_bps / 1e4)
        sl = entry * (1 - sl_bps / 1e4)
        qty_risk = c.capital * c.risk_pct / (sl_bps / 1e4) / entry
        qty_cap = c.capital * c.max_alloc_pct / entry
        qty = min(qty_risk, qty_cap)
        if qty <= 0:
            return None
        self.pos = Position(entry, qty, tp, sl, ts, cost_bps, tp_bps, mode)
        return {"action": "BUY", "type": "LIMIT_IOC", "price": entry, "qty": qty,
                "tp": tp, "sl": sl, "reason": mode,
                "expected_bps": round(expected, 1), "cost_bps": round(cost_bps, 1)}

    def _manage(self, ts, bid, ask):
        p = self.pos
        gross_bps = (bid - p.entry) / p.entry * 1e4
        if not p.be and gross_bps >= p.tp_bps * 0.5:
            p.sl = max(p.sl, p.entry * (1 + p.cost_bps / 1e4))
            p.be = True
        reason = None
        if bid >= p.tp:
            reason = "TP"
        elif bid <= p.sl:
            reason = "SL_BE" if p.be else "SL"
        elif ts - p.t0 >= self.c.max_hold_sec:
            reason = "TIME"
        if not reason:
            return None
        pnl = p.qty * (bid - p.entry) - self.c.fee_rate * p.qty * (p.entry + bid)
        self._close(ts, pnl)
        return {"action": "SELL", "type": "LIMIT_IOC", "price": bid, "qty": p.qty,
                "reason": reason, "net_pnl": round(pnl, 1)}

    def _close(self, ts, pnl):
        self.pos = None
        self.last_exit_ts = ts
        self.trades += 1
        self.total_pnl += pnl
        self.day_pnl += pnl
        if pnl > 0:
            self.wins += 1
            self.consec_losses = 0
        else:
            self.consec_losses += 1
            if self.consec_losses >= self.c.max_consec_losses:
                self.halted_until = ts + self.c.pause_after_losses_sec
                self.consec_losses = 0
                self.skips["loss_streak_pause"] += 1


# =============================================================== WALLEX RUNNER
def fetch_wallex(symbol="BTCTMN"):
    try:
        r = requests.get(f"{WALLEX_BASE_URL}/depth?symbol={symbol}", timeout=2.5)
        if r.status_code == 200:
            d = r.json()
            if d.get("success") and "result" in d:
                bids = d["result"].get("bid", [])
                asks = d["result"].get("ask", [])
                if bids and asks:
                    return (float(bids[0]["price"]), float(bids[0]["quantity"]),
                            float(asks[0]["price"]), float(asks[0]["quantity"]))
    except Exception:
        pass
    return None, None, None, None


def main():
    symbol = sys.argv[1] if len(sys.argv) > 1 else "BTCTMN"
    # Setting fee_rate to 0.0020 (0.20% Maker)
    cfg = Cfg(capital=30_000_000.0, fee_rate=0.0020, min_net_bps=6.0)
    eng = MicroScalpEngine(cfg)

    print("======================================================================")
    print(f" [ATRIA-AI3] MICRO-SCALP WITH ECONOMIC GATE ACTIVE | PAIR: {symbol}")
    print(f" Capital: {cfg.capital:,.0f} TMN | Fee: {cfg.fee_rate*100:.2f}% | MinNet: {cfg.min_net_bps} BPS")
    print("======================================================================")

    def sig(s, f):
        wr = (eng.wins / eng.trades * 100) if eng.trades else 0
        print("\n======================================================================")
        print(f" Total Trades : {eng.trades} | WinRate: {wr:.1f}% ({eng.wins}W / {eng.trades - eng.wins}L)")
        print(f" Net Realized : {eng.total_pnl:+,.1f} TMN | Remaining: {cfg.capital + eng.total_pnl:,.1f} TMN")
        print(f" Skips/Gates  : {dict(eng.skips)}")
        print("======================================================================\n")
        sys.exit(0)

    signal.signal(signal.SIGINT, sig)

    cycle = 0
    while True:
        cycle += 1
        ts = time.time()
        bid, bq, ask, aq = fetch_wallex(symbol)
        now = time.strftime("%H:%M:%S")

        if not bid or not ask:
            time.sleep(1.0)
            continue

        act = eng.on_tick(ts, bid, ask, bq, aq)
        mid = (bid + ask) / 2
        spread_bps = (ask - bid) / mid * 10000

        if act:
            if act["action"] == "BUY":
                print(f"[{cycle:04d}] {now} | >>> [BUY_ORDER] Price: {act['price']:,.0f} | Qty: {act['qty']:.6f} | TP: {act['tp']:,.0f} | SL: {act['sl']:,.0f} | Reason: {act['reason']} (Exp:{act['expected_bps']}bps > Cost:{act['cost_bps']}bps)")
            elif act["action"] == "SELL":
                print(f"[{cycle:04d}] {now} | <<< [SELL_ORDER] Price: {act['price']:,.0f} | NetPnL: {act['net_pnl']:+,.1f} TMN | Reason: {act['reason']}")
        else:
            if eng.pos:
                elap = ts - eng.pos.t0
                cur_pnl = (bid - eng.pos.entry) / eng.pos.entry * 100
                print(f"[{cycle:04d}] {now} | POSITION_ACTIVE | Hold: {elap:.1f}s | CurPnL: {cur_pnl:+.2f}% | TP: {eng.pos.tp:,.0f} | SL: {eng.pos.sl:,.0f}")
            else:
                top_skip = list(eng.skips.items())[-1] if eng.skips else ("None", 0)
                print(f"[{cycle:04d}] {now} | MONITORING | Mid: {mid:,.0f} | Spread: {spread_bps:.1f}bps | Gate: {top_skip[0]}({top_skip[1]})")

        time.sleep(1.2)


if __name__ == "__main__":
    main()
