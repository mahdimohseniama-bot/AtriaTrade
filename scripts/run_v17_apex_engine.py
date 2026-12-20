import asyncio
import time
import aiohttp
import json
import math
from datetime import datetime

API_URL = "https://api.wallex.ir/v1/depth?symbol=BTCTMN"
BASE_CAPITAL = 30000000.0
ALLOCATION_PER_TRADE = 15000000.0
MAKER_FEE = 0.0020
TAKER_FEE = 0.0025
ROUNDTRIP_FEE_BPS = (TAKER_FEE + MAKER_FEE) * 10000  # 45.0 bps

TARGET_NET_BPS = 20.0
PRICE_STOP_LOSS_BPS = 35.0
MAX_HOLD_SECONDS = 180
COOLDOWN_SECONDS = 15

class ApexSniperPro:
    def __init__(self):
        self.capital = BASE_CAPITAL
        self.total_pnl = 0.0
        self.total_deals = 0
        self.trades_history = []
        self.in_position = False
        self.entry_price = 0.0
        self.entry_time = 0.0
        self.last_exit_time = 0.0
        
        self.price_history = []
        self.imbalance_history = []

    def calculate_orderbook_metrics(self, data):
        try:
            result = data.get("result", {})
            bid_list = result.get("bid", [])
            ask_list = result.get("ask", [])
            
            if not bid_list or not ask_list:
                return None

            best_bid = float(bid_list[0].get("price", 0))
            best_ask = float(ask_list[0].get("price", 0))
            
            if best_bid <= 0 or best_ask <= 0:
                return None

            mid_price = (best_bid + best_ask) / 2.0
            spread_bps = ((best_ask - best_bid) / mid_price) * 10000

            bid_vol = sum(float(b.get("sum", 0)) for b in bid_list[:5])
            ask_vol = sum(float(a.get("sum", 0)) for a in ask_list[:5])
            total_vol = bid_vol + ask_vol
            
            imbalance = (bid_vol - ask_vol) / total_vol if total_vol > 0 else 0.0

            return {
                "best_bid": best_bid,
                "best_ask": best_ask,
                "mid_price": mid_price,
                "spread_bps": spread_bps,
                "imbalance": imbalance
            }
        except Exception:
            return None

    def evaluate_entry(self, metrics):
        if self.in_position:
            return
        
        current_time = time.time()
        if current_time - self.last_exit_time < COOLDOWN_SECONDS:
            return

        spread = metrics["spread_bps"]
        imb = metrics["imbalance"]

        # V17.6 Logic: Tight spread (< 28 bps) and strong buyer imbalance (> 0.28)
        if spread <= 28.0 and imb > 0.28:
            self.in_position = True
            self.entry_price = metrics["best_ask"]
            self.entry_time = current_time
            sys.stdout.write(f"\n[BUY] Executed at {self.entry_price:,.0f} TMN | Spread: {spread:.1f} bps | Imb: {imb:+.2f}\n")
            sys.stdout.flush()

    def evaluate_exit(self, metrics):
        if not self.in_position:
            return

        current_time = time.time()
        current_price = metrics["best_bid"]
        hold_duration = current_time - self.entry_time

        price_change_bps = ((current_price - self.entry_price) / self.entry_price) * 10000
        net_pnl_bps = price_change_bps - ROUNDTRIP_FEE_BPS

        exit_reason = None

        if net_pnl_bps >= TARGET_NET_BPS:
            exit_reason = "TAKE_PROFIT"
        elif price_change_bps <= -PRICE_STOP_LOSS_BPS:
            exit_reason = "STOP_LOSS"
        elif hold_duration >= MAX_HOLD_SECONDS:
            exit_reason = "TIMEOUT"

        if exit_reason:
            raw_pnl_tmn = ALLOCATION_PER_TRADE * (price_change_bps / 10000)
            fee_tmn = ALLOCATION_PER_TRADE * (ROUNDTRIP_FEE_BPS / 10000)
            net_pnl_tmn = raw_pnl_tmn - fee_tmn

            self.capital += net_pnl_tmn
            self.total_pnl += net_pnl_tmn
            self.total_deals += 1

            tag = "WIN" if net_pnl_tmn > 0 else "LOSS"
            self.trades_history.append({
                "deal": self.total_deals,
                "tag": tag,
                "entry": self.entry_price,
                "exit": current_price,
                "pnl_tmn": net_pnl_tmn,
                "net_bps": net_pnl_bps,
                "hold_s": hold_duration,
                "reason": exit_reason
            })

            sys.stdout.write(f"[{tag}] Exit at {current_price:,.0f} TMN | PnL: {net_pnl_tmn:+,.0f} TMN ({net_pnl_bps:+.1f} bps) | Reason: {exit_reason}\n")
            sys.stdout.flush()

            self.in_position = False
            self.last_exit_time = current_time

    def render_cli(self, metrics):
        status = "IN POSITION" if self.in_position else "SCANNING"
        spread = metrics["spread_bps"]
        imb = metrics["imbalance"]
        sys.stdout.write(f"\r[STATUS: {status}] Mid: {metrics['mid_price']:,.0f} | Spread: {spread:4.1f}bps | Imb: {imb:+5.2f} | Deals: {self.total_deals}")
        sys.stdout.flush()

    def print_session_summary(self):
        import sys
        sys.stdout.write("\n" + "=" * 80 + "\n")
        sys.stdout.write(" [ATRIA-V17.6] APEX SNIPER PRO - SESSION SUMMARY REPORT\n")
        sys.stdout.write("=" * 80 + "\n")
        sys.stdout.write(f" • Initial Capital : {BASE_CAPITAL:,.0f} TMN\n")
        sys.stdout.write(f" • Current Capital : {self.capital:,.0f} TMN\n")
        ret_pct = (self.total_pnl / BASE_CAPITAL) * 100
        sys.stdout.write(f" • Net PnL         : {self.total_pnl:+,.0f} TMN ({ret_pct:+.2f}%)\n")
        sys.stdout.write(f" • Total Closed    : {self.total_deals}\n")
        wins = [t for t in self.trades_history if t["tag"] == "WIN"]
        losses = [t for t in self.trades_history if t["tag"] == "LOSS"]
        win_rate = (len(wins) / self.total_deals * 100) if self.total_deals > 0 else 0.0
        sys.stdout.write(f" • Wins / Losses   : {len(wins)} Wins / {len(losses)} Losses\n")
        sys.stdout.write(f" • Win Rate        : {win_rate:.1f}%\n")
        sys.stdout.write("-" * 80 + "\n")
        sys.stdout.write(" Trade Execution Logs:\n")
        for i, t in enumerate(self.trades_history, 1):
            sys.stdout.write(f"  [{i:02d}] {t['tag']} | Buy: {t['entry']:,.0f} -> Sell: {t['exit']:,.0f} | PnL: {t['pnl_tmn']:+,.0f} TMN ({t['net_bps']:+.1f} bps) | Hold: {t['hold_s']:.0f}s | Reason: {t['reason']}\n")
        sys.stdout.write("-" * 80 + "\n")
        sys.stdout.write(" [INFO] Apex Sniper Pro safely terminated.\n\n")
        sys.stdout.flush()

import sys
GLOBAL_SNIPER = ApexSniperPro()

async def main():
    sniper = GLOBAL_SNIPER
    print("=" * 85)
    print("[ATRIA-V17.6] APEX SNIPER PRO DEPLOYED | SMART REBOUND & RISK SHIELD")
    print(f"Initial Capital: {BASE_CAPITAL:,.0f} TMN | Position Size: {ALLOCATION_PER_TRADE:,.0f} TMN")
    print(f"Target Net: +{TARGET_NET_BPS} bps | Price Drop SL: -{PRICE_STOP_LOSS_BPS} bps | Hold: {MAX_HOLD_SECONDS}s")
    print("=" * 85)

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    timeout = aiohttp.ClientTimeout(total=4)
    connector = aiohttp.TCPConnector(limit=5, keepalive_timeout=60)

    async with aiohttp.ClientSession(timeout=timeout, connector=connector, headers=headers) as session:
        while True:
            t0 = time.time()
            try:
                async with session.get(API_URL) as response:
                    if response.status == 200:
                        raw_data = await response.read()
                        data = json.loads(raw_data)
                        metrics = sniper.calculate_orderbook_metrics(data)
                        if metrics:
                            sniper.price_history.append(metrics["mid_price"])
                            sniper.imbalance_history.append(metrics["imbalance"])

                            sniper.evaluate_exit(metrics)
                            sniper.evaluate_entry(metrics)
                            sniper.render_cli(metrics)

                elapsed = time.time() - t0
                sleep_time = max(0.05, 1.0 - elapsed)
                await asyncio.sleep(sleep_time)

            except asyncio.CancelledError:
                break
            except Exception:
                await asyncio.sleep(1.0)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    finally:
        GLOBAL_SNIPER.print_session_summary()
