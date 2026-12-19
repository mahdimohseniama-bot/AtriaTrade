import sys
import time
import signal
import json
import urllib.request
from datetime import datetime

class BtcLivePaperSession:
    def __init__(self, symbol="BTCTMN", allocation_tmn=50000000.0, poll_interval_sec=3.0):
        self.symbol = symbol
        self.balance_tmn = allocation_tmn
        self.balance_btc = 0.0
        self.initial_capital = allocation_tmn
        self.poll_interval = poll_interval_sec
        self.running = True
        
        # Real exchange fee model (Wallex Taker fee: 0.25%)
        self.fee_rate = 0.0025
        
        # Position tracking: None or dict(entry_price, amount_btc, cost_tmn, entry_time)
        self.position = None
        self.closed_trades = []
        
        # Micro-momentum strategy buffer
        self.price_history = []
        self.depth_url = f"https://api.wallex.ir/v1/depth?symbol={self.symbol}"
        self.trades_url = f"https://api.wallex.ir/v1/trades?symbol={self.symbol}"

    def fetch_live_market(self):
        req_headers = {"User-Agent": "Mozilla/5.0 (AtriaTrade Engine 1.0)"}
        try:
            # 1. Fetch Order Book
            req_d = urllib.request.Request(self.depth_url, headers=req_headers)
            with urllib.request.urlopen(req_d, timeout=5) as resp:
                d_data = json.loads(resp.read().decode("utf-8"))
            
            # 2. Fetch Latest Trades
            req_t = urllib.request.Request(self.trades_url, headers=req_headers)
            with urllib.request.urlopen(req_t, timeout=5) as resp:
                t_data = json.loads(resp.read().decode("utf-8"))
                
            depth_res = d_data.get("result", {})
            bids = depth_res.get("bid", [])
            asks = depth_res.get("ask", [])
            
            if not bids or not asks:
                return None
                
            best_bid = float(bids[0]["price"])
            best_ask = float(asks[0]["price"])
            mid_price = (best_bid + best_ask) / 2.0
            
            trades = t_data.get("result", {}).get("latestTrades", [])
            last_trade_price = float(trades[0]["price"]) if trades else mid_price
            
            return {
                "bid": best_bid,
                "ask": best_ask,
                "mid": mid_price,
                "last_trade": last_trade_price,
                "time": datetime.now().strftime("%H:%M:%S")
            }
        except Exception as e:
            return None

    def execute_logic(self, tick):
        mid = tick["mid"]
        bid = tick["bid"]
        ask = tick["ask"]
        self.price_history.append(mid)
        if len(self.price_history) > 20:
            self.price_history.pop(0)

        # Strategy logic: Momentum & Micro Mean-Reversion
        if len(self.price_history) < 5:
            print(f"[{tick['time']}] Warming up buffers... ({len(self.price_history)}/5)")
            return

        sma_fast = sum(self.price_history[-3:]) / 3.0
        sma_slow = sum(self.price_history[-5:]) / 5.0
        spread_pct = ((ask - bid) / mid) * 100.0

        # ENTRY: Fast SMA crosses above Slow SMA, no position, spread within reasonable limits (< 0.8%)
        if self.position is None:
            if sma_fast > sma_slow and spread_pct < 0.8:
                buy_price = ask  # Buy at Market Ask
                trade_size_tmn = self.balance_tmn * 0.95
                fee = trade_size_tmn * self.fee_rate
                net_cost = trade_size_tmn - fee
                btc_acquired = net_cost / buy_price
                
                self.balance_tmn -= trade_size_tmn
                self.balance_btc = btc_acquired
                self.position = {
                    "entry_price": buy_price,
                    "amount_btc": btc_acquired,
                    "cost_tmn": trade_size_tmn,
                    "entry_time": tick["time"]
                }
                print(f"\n>>> [BUY ORDER EXECUTED] Price: {buy_price:,.0f} TMN | Size: {btc_acquired:.6f} BTC | Fee: {fee:,.0f} TMN")

        # EXIT: Position open - check Take Profit, Stop Loss, or Reverse Trend
        elif self.position is not None:
            entry_p = self.position["entry_price"]
            gross_return_pct = ((bid - entry_p) / entry_p) * 100.0
            
            # Dynamic TP/SL: Take profit at +0.65% (covers 0.5% roundtrip fee), SL at -0.45%, or fast trend breakdown
            tp_hit = gross_return_pct >= 0.65
            sl_hit = gross_return_pct <= -0.45
            trend_exit = sma_fast < sma_slow and gross_return_pct > 0.20

            if tp_hit or sl_hit or trend_exit:
                sell_price = bid  # Sell at Market Bid
                gross_proceeds = self.position["amount_btc"] * sell_price
                fee = gross_proceeds * self.fee_rate
                net_proceeds = gross_proceeds - fee
                pnl_tmn = net_proceeds - self.position["cost_tmn"]
                pnl_pct = (pnl_tmn / self.position["cost_tmn"]) * 100.0
                
                self.balance_tmn += net_proceeds
                self.balance_btc = 0.0
                reason = "TAKE_PROFIT" if tp_hit else ("STOP_LOSS" if sl_hit else "TREND_EXIT")
                
                self.closed_trades.append({
                    "entry": entry_p,
                    "exit": sell_price,
                    "pnl_tmn": pnl_tmn,
                    "pnl_pct": pnl_pct,
                    "reason": reason
                })
                
                print(f"\n<<< [SELL ORDER EXECUTED] Exit: {sell_price:,.0f} TMN | Net PnL: {pnl_tmn:+,.0f} TMN ({pnl_pct:+.2f}%) | Reason: {reason}")
                self.position = None

    def print_summary(self):
        print("\n" + "="*70)
        print("               ATRIATRADE BTC LIVE PAPER SESSION REPORT               ")
        print("="*70)
        total_trades = len(self.closed_trades)
        if total_trades == 0:
            print("[SUMMARY] No trades completed during this session.")
            print(f"[FINAL BALANCE] TMN: {self.balance_tmn:,.0f} | BTC: {self.balance_btc:.6f}")
            return

        wins = [t for t in self.closed_trades if t["pnl_tmn"] > 0]
        losses = [t for t in self.closed_trades if t["pnl_tmn"] <= 0]
        win_rate = (len(wins) / total_trades) * 100.0
        total_pnl = sum(t["pnl_tmn"] for t in self.closed_trades)
        net_roi = (total_pnl / self.initial_capital) * 100.0

        print(f"Total Closed Trades : {total_trades}")
        print(f"Winning Trades       : {len(wins)}")
        print(f"Losing Trades        : {len(losses)}")
        print(f"Win Rate (Real Net)  : {win_rate:.2f}%")
        print(f"Net PnL (After Fees) : {total_pnl:+,.0f} TMN ({net_roi:+.3f}%)")
        print(f"Final Capital        : {self.balance_tmn:,.0f} TMN")
        print("="*70)

    def run(self):
        print("="*70)
        print(f"[ATRIA-BTC-SESSION] Symbol: {self.symbol} | Mode: Live Paper Forward-Test")
        print(f"[CAPITAL] {self.initial_capital:,.0f} TMN | Poll: {self.poll_interval}s | Fee: {self.fee_rate*100}%")
        print("[INFO] Press Ctrl+C at 11:30 to stop and view final performance metrics.")
        print("="*70)

        cycle = 0
        while self.running:
            try:
                cycle += 1
                tick = self.fetch_live_market()
                if tick:
                    pos_status = f"IN_POS ({self.position['entry_price']:,.0f})" if self.position else "IDLE"
                    print(f"[{cycle:04d}] {tick['time']} | Bid: {tick['bid']:,.0f} | Ask: {tick['ask']:,.0f} | Last: {tick['last_trade']:,.0f} | State: {pos_status}", end="\r")
                    self.execute_logic(tick)
                else:
                    print(f"[{cycle:04d}] Fetching live feed... Waiting next tick.", end="\r")
                time.sleep(self.poll_interval)
            except KeyboardInterrupt:
                print("\n\n[USER STOP] Terminating session cleanly...")
                self.running = False
                break
        self.print_summary()

if __name__ == "__main__":
    session = BtcLivePaperSession()
    session.run()
