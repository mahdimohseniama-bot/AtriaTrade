import time
import requests
from datetime import datetime

# ===========================================================================
# [ATRIA-USDT-SCALP-V8.3] SECONDS-STREAM LIVE SCALPER (FULL TRACE LOG)
# ===========================================================================
SYMBOL = "USDTTMN"
INITIAL_CAPITAL = 12_000_000.0
POSITION_SIZE_PCT = 0.20
TAKER_FEE = 0.0013  # 0.13% taker fee per side

print("===========================================================================")
print(f"[ATRIA-USDT-SCALP-V8.3] Active Target Stream: {SYMBOL}")
print(f"[CAPITAL] {INITIAL_CAPITAL:,.0f} TMN | Allocation: 20% | Micro-Targeting")
print("===========================================================================")

capital = INITIAL_CAPITAL
in_position = False
entry_price = 0.0
position_amount = 0.0
entry_tick = 0
trades_count = 0
wins = 0
losses = 0
total_pnl = 0.0

session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 (Android; Mobile; rv:120.0)",
    "Accept": "application/json"
})

def fetch_market_tick():
    try:
        url = "https://api.wallex.ir/v1/markets"
        res = session.get(url, timeout=2.0)
        if res.status_code == 200:
            data = res.json()
            syms = data.get("result", {}).get("symbols", {})
            if SYMBOL in syms:
                target = syms[SYMBOL]
                stats = target.get("stats", {})
                b = float(stats.get("bidPrice", 0) or target.get("bidPrice", 0))
                a = float(stats.get("askPrice", 0) or target.get("askPrice", 0))
                if b > 0 and a > 0:
                    return b, a
    except Exception:
        pass
    
    try:
        url = f"https://api.wallex.ir/v1/depth?symbol={SYMBOL}"
        res = session.get(url, timeout=2.0)
        if res.status_code == 200:
            data = res.json()
            bids = data.get("result", {}).get("bid", [])
            asks = data.get("result", {}).get("ask", [])
            if bids and asks:
                return float(bids[0][0]), float(asks[0][0])
    except Exception:
        pass

    return None, None

tick = 0
mid_window = []

try:
    while True:
        tick += 1
        bid, ask = fetch_market_tick()

        if not bid or not ask:
            print(f"[{tick:04d}] {datetime.now().strftime('%H:%M:%S')} | Network stream timeout, retrying...")
            time.sleep(1)
            continue

        spread = ask - bid
        mid = (bid + ask) / 2.0
        mid_window.append(mid)
        if len(mid_window) > 10:
            mid_window.pop(0)
        
        sma_10 = sum(mid_window) / len(mid_window)

        if not in_position:
            # Display real-time scan
            print(f"[{tick:04d}] {datetime.now().strftime('%H:%M:%S')} | Bid: {bid:,.0f} | Ask: {ask:,.0f} | Sprd: {spread:,.0f}T | Scanning...")
            
            # Entry condition on local dip with tight spread
            if mid < sma_10 and spread <= 15:
                entry_price = ask
                entry_tick = tick
                allocated = capital * POSITION_SIZE_PCT
                position_amount = allocated / entry_price
                in_position = True
                print(f"--> [ENTRY BUY] Price: {entry_price:,.0f} | Size: {position_amount:.2f} USDT | Capital Committed: {allocated:,.0f} TMN")
        else:
            # Active Position Evaluation
            cur_pnl_pct = (bid - entry_price) / entry_price
            gross_diff = position_amount * (bid - entry_price)
            cur_fees = (position_amount * entry_price * TAKER_FEE) + (position_amount * bid * TAKER_FEE)
            cur_net = gross_diff - cur_fees
            ticks_in_pos = tick - entry_tick

            print(f"[{tick:04d}] {datetime.now().strftime('%H:%M:%S')} | IN_POS | Bid: {bid:,.0f} | Entry: {entry_price:,.0f} | NetPnL: {cur_net:+,.0f} TMN ({cur_pnl_pct*100:+.2f}%) | Hold: {ticks_in_pos}s")

            # Condition 1: Take Profit (Positive net profit after covering all fees)
            if cur_net > 500:  # Pure net micro-profit captured
                capital += cur_net
                total_pnl += cur_net
                trades_count += 1
                wins += 1
                in_position = False
                print(f"--> [TAKE PROFIT] Exit Price: {bid:,.0f} | Net PnL: {cur_net:+,.0f} TMN | Capital: {capital:,.0f} TMN")

            # Condition 2: Risk Stop Loss (Defend against adverse breakdown)
            elif cur_pnl_pct <= -0.003:  # -0.3% max drop
                capital += cur_net
                total_pnl += cur_net
                trades_count += 1
                losses += 1
                in_position = False
                print(f"--> [STOP LOSS] Exit Price: {bid:,.0f} | Net PnL: {cur_net:+,.0f} TMN | Capital: {capital:,.0f} TMN")

            # Condition 3: Time Expiry (If stalled for 180 seconds, exit on break-even or best quote)
            elif ticks_in_pos >= 180:
                capital += cur_net
                total_pnl += cur_net
                trades_count += 1
                if cur_net > 0:
                    wins += 1
                else:
                    losses += 1
                in_position = False
                print(f"--> [TIMEOUT EXIT] Exit Price: {bid:,.0f} | Net PnL: {cur_net:+,.0f} TMN | Capital: {capital:,.0f} TMN")

        time.sleep(1)

except KeyboardInterrupt:
    print("\n\n===========================================================")
    print(" ATRIA-TRADE V8.3 SESSION REPORT")
    print(f" Total Trades : {trades_count}")
    print(f" Wins         : {wins} | Losses: {losses}")
    win_rate = (wins / trades_count * 100) if trades_count > 0 else 0.0
    print(f" Win Rate     : {win_rate:.2f}%")
    print(f" Net PnL      : {total_pnl:+,.0f} TMN")
    print(f" Final Capital: {capital:,.0f} TMN")
    print("===========================================================")
