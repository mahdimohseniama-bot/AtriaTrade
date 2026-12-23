#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
[ATRIA-ENGINE-V11.0] ADAPTIVE TREND-FILTERED MICRO-SCALPER (PAPER)
"""

import argparse
import csv
import os
import random
import signal
import sys
import time
from collections import deque
from datetime import datetime

import requests

# ----------------------------- CONFIG -------------------------------------
SYMBOL = "USDTTMN"
INITIAL_CAPITAL = 12_000_000.0

POLL_INTERVAL = 0.20
TRADE_PCT = 0.20
RISK_PCT = 0.0005
MIN_QTY_USDT = 1.0
MAX_QTY_USDT = 50.0

TARGET_TMN = 4.0
STOP_LOSS_TMN = 8.0
MAX_HOLD_SECONDS = 45
ORDER_TTL_SECONDS = 1.5

FAST_EMA_ALPHA = 0.20
SLOW_EMA_ALPHA = 0.03
TREND_MIN_GAP_TMN = 0.5
PULLBACK_MAX_TMN = 6.0

MAX_SPREAD_TMN = 15.0
MIN_SPREAD_TMN = 0.0

COOLDOWN_AFTER_LOSS_S = 8.0
COOLDOWN_AFTER_WIN_S = 1.0
MAX_CONSECUTIVE_LOSSES = 3
LONG_PAUSE_S = 30.0

ATR_WINDOW = 30
TARGET_MIN = 2.0
TARGET_MAX = 12.0
STOP_MIN = 4.0
STOP_MAX = 18.0
ATR_TARGET_MULT = 0.9
ATR_STOP_MULT = 1.6

FEE_PCT = 0.0
CSV_TRADES = "logs/paper_trades_v11.csv"
CSV_TICKS = "logs/paper_ticks_v11.csv"

# ----------------------------- GLOBALS ------------------------------------
session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/122.0",
    "Accept": "application/json",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
})

running = True


def _stop_handler(signum, frame):
    global running
    running = False


signal.signal(signal.SIGINT, _stop_handler)
signal.signal(signal.SIGTERM, _stop_handler)


# ----------------------------- DATA FEED ----------------------------------
def _parse_level(level):
    if isinstance(level, dict):
        price = level.get("price")
        qty = level.get("quantity", level.get("qty", 0))
        return float(price), float(qty)
    if isinstance(level, (list, tuple)) and len(level) >= 2:
        return float(level[0]), float(level[1])
    return None, None


def _extract_side(side):
    levels = []
    if isinstance(side, dict):
        for p, q in side.items():
            try:
                levels.append((float(p), float(q)))
            except (TypeError, ValueError):
                pass
    elif isinstance(side, list):
        for lv in side:
            p, q = _parse_level(lv)
            if p is not None:
                levels.append((p, q))
    return levels


def fetch_live_orderbook():
    ts = int(time.time() * 1000)
    url = f"https://api.wallex.ir/v1/depth?symbol={SYMBOL}&_={ts}"
    try:
        r = session.get(url, timeout=2.5)
        if r.status_code == 200:
            res = r.json().get("result", {})
            bids = _extract_side(res.get("bid", []))
            asks = _extract_side(res.get("ask", []))
            if bids and asks:
                b_price, b_qty = max(bids, key=lambda x: x[0])
                a_price, a_qty = min(asks, key=lambda x: x[0])
                if b_price > 0 and a_price > 0:
                    return b_price, b_qty, a_price, a_qty
    except Exception:
        pass
    return None, None, None, None


class MockFeed:
    def __init__(self, base=289960.0):
        self.price = base
        self.t = 0
        self.trend = 1
        self.trend_ticks = 0

    def fetch(self):
        self.t += 1
        self.trend_ticks += 1
        if self.trend_ticks > 120:
            self.trend_ticks = 0
            self.trend = -self.trend
        self.price += self.trend * 0.15
        wave = (self.t % 10)
        osc = wave if wave <= 5 else 10 - wave
        bid = round(self.price + osc - 2)
        bid += random.choice([-1, 0, 0, 1])
        spread = 2.0
        ask = bid + spread
        return bid, 5000.0, ask, 5000.0


# ----------------------------- ENGINE -------------------------------------
class Engine:
    def __init__(self, args):
        self.args = args
        self.capital = INITIAL_CAPITAL
        self.peak_capital = INITIAL_CAPITAL
        self.max_drawdown_pct = 0.0

        self.in_pos = False
        self.entry_price = 0.0
        self.pos_qty = 0.0
        self.entry_time = None
        self.highest_bid = 0.0
        self.stop_price = 0.0
        self.sell_order_price = 0.0
        self.trade_target = args.target
        self.trade_stop = args.stop_loss

        self.buy_order_price = None
        self.buy_order_time = None

        self.fast_ema = None
        self.slow_ema = None
        self.last_bid = 0.0
        self.last_ask = 0.0
        self.tick = 0
        self.start_time = time.time()
        self.first_tick_time = None
        self.last_tick_time = None

        self.trades = []
        self.total_fees = 0.0
        self.spread_hist = deque(maxlen=5000)
        self.bid_hist = deque(maxlen=ATR_WINDOW + 1)

        self.cooldown_until = 0.0
        self.consecutive_losses = 0

        self._init_csv()

    def _init_csv(self):
        os.makedirs(os.path.dirname(CSV_TRADES), exist_ok=True)
        os.makedirs(os.path.dirname(CSV_TICKS), exist_ok=True)
        if not os.path.exists(CSV_TRADES) or os.path.getsize(CSV_TRADES) == 0:
            with open(CSV_TRADES, "w", newline="") as f:
                csv.writer(f).writerow([
                    "timestamp", "outcome", "entry_price", "exit_price",
                    "qty", "gross_pnl", "fee", "net_pnl", "duration_s",
                    "capital", "trades_total",
                ])
        if not os.path.exists(CSV_TICKS) or os.path.getsize(CSV_TICKS) == 0:
            with open(CSV_TICKS, "w", newline="") as f:
                csv.writer(f).writerow([
                    "timestamp", "tick", "bid", "ask", "spread",
                    "bid_qty", "ask_qty", "fast_ema", "slow_ema",
                    "state", "equity", "trades_total",
                ])

    def _unrealized(self, bid):
        if not self.in_pos:
            return 0.0
        return self.pos_qty * (bid - self.entry_price)

    def _equity(self, bid):
        return self.capital + self._unrealized(bid)

    def _atr(self):
        if len(self.bid_hist) < 5:
            return None
        moves = [abs(self.bid_hist[i] - self.bid_hist[i - 1])
                 for i in range(1, len(self.bid_hist))]
        return sum(moves) / len(moves)

    def _adaptive_params(self):
        atr = self._atr()
        if atr is None:
            return self.args.target, self.args.stop_loss
        target = max(TARGET_MIN, min(TARGET_MAX, atr * ATR_TARGET_MULT))
        stop = max(STOP_MIN, min(STOP_MAX, atr * ATR_STOP_MULT))
        target = max(1.0, min(self.args.target * 2.0, target))
        stop = max(2.0, min(self.args.stop_loss * 2.0, stop))
        return target, stop

    def _position_size(self, entry_price, stop_dist):
        risk_amount = self.capital * self.args.risk_pct
        qty_by_risk = risk_amount / max(stop_dist, 0.5)
        qty_by_cap = (self.capital * self.args.trade_pct) / entry_price
        qty = min(qty_by_risk, qty_by_cap)
        qty = max(MIN_QTY_USDT, min(MAX_QTY_USDT, qty))
        return qty

    def _record_trade(self, outcome, exit_price, gross_pnl, duration):
        buy_notional = self.pos_qty * self.entry_price
        sell_notional = self.pos_qty * exit_price
        fee = (buy_notional + sell_notional) * self.args.fee
        net_pnl = gross_pnl - fee
        self.capital += net_pnl
        self.total_fees += fee
        self.trades.append({
            "pnl": net_pnl,
            "gross": gross_pnl,
            "fee": fee,
            "duration": duration,
            "outcome": outcome,
        })
        now = time.time()
        if net_pnl < 0:
            self.consecutive_losses += 1
            self.cooldown_until = now + self.args.cooldown_loss
            if self.consecutive_losses >= MAX_CONSECUTIVE_LOSSES:
                self.cooldown_until = now + LONG_PAUSE_S
                self.consecutive_losses = 0
                print(f"--> [RISK-PAUSE] {MAX_CONSECUTIVE_LOSSES} losses in a row; pausing {LONG_PAUSE_S:.0f}s")
        else:
            self.consecutive_losses = 0
            self.cooldown_until = now + self.args.cooldown_win

        now_iso = datetime.now().isoformat()
        with open(CSV_TRADES, "a", newline="") as f:
            csv.writer(f).writerow([
                now_iso, outcome, f"{self.entry_price:.2f}", f"{exit_price:.2f}",
                f"{self.pos_qty:.6f}", f"{gross_pnl:.2f}", f"{fee:.2f}",
                f"{net_pnl:.2f}", duration, f"{self.capital:.2f}", len(self.trades),
            ])
        return net_pnl, fee

    def _log_tick(self, bid, ask, spread, b_qty, a_qty, state):
        now_iso = datetime.now().isoformat()
        equity = self._equity(bid)
        with open(CSV_TICKS, "a", newline="") as f:
            csv.writer(f).writerow([
                now_iso, self.tick, f"{bid:.2f}", f"{ask:.2f}", f"{spread:.2f}",
                f"{b_qty:.2f}", f"{a_qty:.2f}",
                f"{self.fast_ema:.2f}" if self.fast_ema is not None else "",
                f"{self.slow_ema:.2f}" if self.slow_ema is not None else "",
                state, f"{equity:.2f}", len(self.trades),
            ])

    def on_tick(self, bid, b_qty, ask, a_qty):
        self.tick += 1
        now = time.time()
        if self.first_tick_time is None:
            self.first_tick_time = now
        self.last_tick_time = now
        self.last_bid, self.last_ask = bid, ask
        spread = ask - bid
        self.spread_hist.append(spread)
        self.bid_hist.append(bid)

        if self.fast_ema is None:
            self.fast_ema = bid
            self.slow_ema = bid
        else:
            self.fast_ema = FAST_EMA_ALPHA * bid + (1 - FAST_EMA_ALPHA) * self.fast_ema
            self.slow_ema = SLOW_EMA_ALPHA * bid + (1 - SLOW_EMA_ALPHA) * self.slow_ema

        equity = self._equity(bid)
        if equity > self.peak_capital:
            self.peak_capital = equity
        dd = ((self.peak_capital - equity) / self.peak_capital * 100.0) if self.peak_capital > 0 else 0.0
        if dd > self.max_drawdown_pct:
            self.max_drawdown_pct = dd

        now_str = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        trend_gap = self.fast_ema - self.slow_ema
        uptrend = trend_gap >= TREND_MIN_GAP_TMN
        spread_ok = MIN_SPREAD_TMN <= spread <= self.args.max_spread

        if not self.in_pos:
            if self.buy_order_price is not None and (not uptrend or not spread_ok):
                print(f"[{self.tick:06d}] {now_str} | CANCEL| Trend/Spread invalid "
                      f"(gap {trend_gap:+.2f}, sprd {spread:.1f})")
                self.buy_order_price = None
                self.buy_order_time = None

            cooling = now < self.cooldown_until
            if cooling:
                state = "COOLDOWN"
                print(f"[{self.tick:06d}] {now_str} | COOLD| Bid {bid:,.0f} Ask {ask:,.0f} | "
                      f"Pause {self.cooldown_until - now:.1f}s left")
            elif not spread_ok:
                state = "SPREAD"
                print(f"[{self.tick:06d}] {now_str} | SPRD  | Bid {bid:,.0f} Ask {ask:,.0f} "
                      f"Sprd {spread:,.1f} > max {self.args.max_spread:.0f}")
            elif not uptrend:
                state = "NO_TREND"
                print(f"[{self.tick:06d}] {now_str} | TREND | Bid {bid:,.0f} Ask {ask:,.0f} | "
                      f"Fast {self.fast_ema:,.1f} Slow {self.slow_ema:,.1f} gap {trend_gap:+.2f} (need +{TREND_MIN_GAP_TMN})")
            else:
                pullback = self.fast_ema - bid
                if self.buy_order_price is None:
                    if -2.0 <= pullback <= PULLBACK_MAX_TMN:
                        self.buy_order_price = bid
                        self.buy_order_time = now
                        print(f"[{self.tick:06d}] {now_str} | SCAN  | Bid {bid:,.0f} Ask {ask:,.0f} "
                              f"Sprd {spread:,.1f} | PLACE BUY @ {self.buy_order_price:,.0f} "
                              f"(pullback {pullback:+.1f})")
                    else:
                        print(f"[{self.tick:06d}] {now_str} | WAIT  | Bid {bid:,.0f} Ask {ask:,.0f} | "
                              f"gap {trend_gap:+.2f} pullback {pullback:+.1f} (waiting dip)")
                        state = "WAIT_DIP"
                        self._log_tick(bid, ask, spread, b_qty, a_qty, state)
                        return

                if self.buy_order_price is not None:
                    if ask <= self.buy_order_price:
                        fill_price = min(self.buy_order_price, ask)
                        target, stop = self._adaptive_params()
                        self.trade_target = target
                        self.trade_stop = stop
                        self.pos_qty = self._position_size(fill_price, stop)
                        self.entry_price = fill_price
                        self.entry_time = now
                        self.highest_bid = bid
                        self.stop_price = fill_price - stop
                        self.sell_order_price = fill_price + target
                        self.in_pos = True
                        self.buy_order_price = None
                        self.buy_order_time = None
                        state = "IN_POS"
                        print(f"--> [BUY FILLED] @ {fill_price:,.2f} | Qty {self.pos_qty:,.2f} USDT | "
                              f"Target +{target:.1f} ({self.sell_order_price:,.0f}) | "
                              f"Stop -{stop:.1f} ({self.stop_price:,.0f}) | "
                              f"Risk {self.pos_qty*stop:,.0f} TMN")
                    elif now - self.buy_order_time >= self.args.order_ttl:
                        old = self.buy_order_price
                        self.buy_order_price = bid
                        self.buy_order_time = now
                        print(f"[{self.tick:06d}] {now_str} | SCAN  | Bid {bid:,.0f} Ask {ask:,.0f} | "
                              f"REPRICE BUY {old:,.0f} -> {self.buy_order_price:,.0f}")
                        state = "SCAN"
                    else:
                        print(f"[{self.tick:06d}] {now_str} | SCAN  | Bid {bid:,.0f} Ask {ask:,.0f} | "
                              f"Waiting BUY @ {self.buy_order_price:,.0f} (ask {ask:,.0f})")
                        state = "SCAN"

            self._log_tick(bid, ask, spread, b_qty, a_qty, state)
            return

        elapsed = now - self.entry_time
        upnl = self._unrealized(bid)

        if bid > self.highest_bid:
            self.highest_bid = bid
            profit_from_entry = self.highest_bid - self.entry_price
            if profit_from_entry >= self.trade_target * 0.6:
                new_stop = self.highest_bid - max(2.0, self.trade_stop * 0.5)
                if new_stop > self.stop_price:
                    self.stop_price = new_stop
                    print(f"--> [TRAIL] Stop raised to {self.stop_price:,.0f}")

        exit_reason = None
        exit_price = bid
        if bid >= self.sell_order_price:
            exit_reason = "TARGET"
        elif bid <= self.stop_price:
            exit_reason = "TRAIL_PROFIT" if bid > self.entry_price else "STOP_LOSS"
        elif elapsed >= self.args.max_hold:
            exit_reason = "TIMEOUT"

        if exit_reason:
            gross = self.pos_qty * (exit_price - self.entry_price)
            net, fee = self._record_trade(exit_reason, exit_price, gross, int(elapsed))
            self.in_pos = False
            self.buy_order_price = None
            self.buy_order_time = None
            print(f"--> [{exit_reason}] @ {exit_price:,.2f} | Gross {gross:+,.1f} | Fee {fee:,.1f} | "
                  f"Net {net:+,.1f} TMN | Capital {self.capital:,.0f} | Trades {len(self.trades)}")
            state = "COOLDOWN" if now < self.cooldown_until else "SCAN"
        else:
            print(f"[{self.tick:06d}] {now_str} | IN_POS| Bid {bid:,.0f} Ask {ask:,.0f} | "
                  f"Entry {self.entry_price:,.0f} SellLim {self.sell_order_price:,.0f} "
                  f"Stop {self.stop_price:,.0f} | uPnL {upnl:+,.1f}T | Age {elapsed:.1f}s")
            state = "IN_POS"

        self._log_tick(bid, ask, spread, b_qty, a_qty, state)

    def print_summary(self):
        trades = self.trades
        total = len(trades)
        wins = [t for t in trades if t["pnl"] > 0]
        losses = [t for t in trades if t["pnl"] < 0]
        win_rate = (len(wins) / total * 100.0) if total else 0.0
        gross_profit = sum(t["pnl"] for t in wins)
        gross_loss = abs(sum(t["pnl"] for t in losses))
        net_realized = sum(t["pnl"] for t in trades)
        unrealized = self._unrealized(self.last_bid) if self.in_pos else 0.0
        final_equity = self.capital + unrealized
        profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else (999.0 if gross_profit > 0 else 0.0)
        avg_trade = (net_realized / total) if total else 0.0
        elapsed_total = max(1e-9, (self.last_tick_time or time.time()) - self.start_time)
        trades_per_min = total / (elapsed_total / 60.0)
        avg_hold = (sum(t["duration"] for t in trades) / total) if total else 0.0
        best = max((t["pnl"] for t in trades), default=0.0)
        worst = min((t["pnl"] for t in trades), default=0.0)
        avg_spread = (sum(self.spread_hist) / len(self.spread_hist)) if self.spread_hist else 0.0

        print("\n" + "=" * 78)
        print("                 [ATRIA-ENGINE-V11.0] SESSION SUMMARY")
        print("=" * 78)
        print(f"Symbol / Mode          : {SYMBOL} / {'MOCK' if self.args.mock else 'LIVE'} / Maker-Limit")
        print(f"Session Duration       : {elapsed_total:.1f}s ({elapsed_total/60:.2f} min)")
        print(f"Total Ticks Processed  : {self.tick}")
        print(f"Avg Spread             : {avg_spread:,.2f} TMN")
        print(f"Completed Trades       : {total}  ({trades_per_min:.1f} trades/min)")
        print(f"Win Rate (Net)         : {win_rate:.2f}% ({len(wins)} W / {len(losses)} L)")
        print(f"Gross Realized PnL     : {net_realized + self.total_fees:+,.2f} TMN")
        print(f"Total Fees Paid        : {self.total_fees:,.2f} TMN")
        print(f"Net Realized PnL       : {net_realized:+,.2f} TMN")
        if self.in_pos:
            print(f"Open Position          : {self.pos_qty:.2f} USDT @ {self.entry_price:,.2f}")
            print(f"Unrealized PnL         : {unrealized:+,.2f} TMN (at bid {self.last_bid:,.0f})")
        print(f"Final Equity (NAV)     : {final_equity:,.2f} TMN")
        print(f"Equity Delta           : {final_equity - INITIAL_CAPITAL:+,.2f} TMN")
        print(f"Max Peak-to-Valley DD  : {self.max_drawdown_pct:.3f}%")
        print(f"Profit Factor          : {profit_factor:.2f}")
        print(f"Expectancy Per Trade   : {avg_trade:+,.2f} TMN")
        print(f"Avg Hold Time          : {avg_hold:.1f}s")
        print(f"Best / Worst Trade     : {best:+,.2f} / {worst:+,.2f} TMN")
        print(f"Trades CSV             : {CSV_TRADES}")
        print(f"Ticks CSV              : {CSV_TICKS}")
        print("=" * 78)
        print("NOTE: Paper simulation. Maker fills are modeled when market crosses the")
        print("limit price. Real fills depend on queue position, latency and fees.")
        print("=" * 78)


def parse_args():
    p = argparse.ArgumentParser(description="Atria V11 adaptive trend-filtered paper scalper")
    p.add_argument("--mock", action="store_true")
    p.add_argument("--duration", type=float, default=0.0)
    p.add_argument("--fee", type=float, default=FEE_PCT)
    p.add_argument("--target", type=float, default=TARGET_TMN)
    p.add_argument("--stop-loss", type=float, default=STOP_LOSS_TMN)
    p.add_argument("--max-hold", type=float, default=MAX_HOLD_SECONDS)
    p.add_argument("--order-ttl", type=float, default=ORDER_TTL_SECONDS)
    p.add_argument("--poll", type=float, default=POLL_INTERVAL)
    p.add_argument("--trade-pct", type=float, default=TRADE_PCT)
    p.add_argument("--risk-pct", type=float, default=RISK_PCT)
    p.add_argument("--max-spread", type=float, default=MAX_SPREAD_TMN)
    p.add_argument("--cooldown-loss", type=float, default=COOLDOWN_AFTER_LOSS_S)
    p.add_argument("--cooldown-win", type=float, default=COOLDOWN_AFTER_WIN_S)
    return p.parse_args()


def main():
    args = parse_args()
    engine = Engine(args)
    feed = MockFeed() if args.mock else None

    print("=" * 78)
    print("[ATRIA-ENGINE-V11.0] ADAPTIVE TREND-FILTERED MICRO-SCALPER")
    print(f"Capital: {INITIAL_CAPITAL:,.0f} TMN | MaxAlloc: {args.trade_pct*100:.0f}% | "
          f"Risk/Trade: {args.risk_pct*100:.3f}% ({INITIAL_CAPITAL*args.risk_pct:,.0f} TMN)")
    print(f"Base Target: {args.target:,.1f}T | Base Stop: {args.stop_loss:,.1f}T | "
          f"MaxSpread: {args.max_spread:.0f}T | Poll: {args.poll*1000:.0f}ms")
    print(f"MaxHold: {args.max_hold:.0f}s | OrderTTL: {args.order_ttl:.1f}s | "
          f"Fee: {args.fee*100:.3f}%/side | Mode: {'MOCK' if args.mock else 'LIVE WALLEX'}")
    print("Ctrl+C to stop & print summary")
    print("=" * 78)

    try:
        while running:
            if args.duration > 0 and (time.time() - engine.start_time) >= args.duration:
                break

            if feed is not None:
                bid, b_qty, ask, a_qty = feed.fetch()
            else:
                bid, b_qty, ask, a_qty = fetch_live_orderbook()

            if not bid or not ask:
                print(f"[{engine.tick:06d}] {datetime.now().strftime('%H:%M:%S.%f')[:-3]} | "
                      f"[FEED-SYNC] Awaiting depth snapshot...")
                time.sleep(max(0.05, args.poll))
                continue

            engine.on_tick(bid, b_qty, ask, a_qty)
            time.sleep(max(0.01, args.poll))
    finally:
        engine.print_summary()


if __name__ == "__main__":
    main()
