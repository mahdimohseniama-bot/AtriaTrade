import os
import json
import glob
import math

def analyze():
    log_dir = os.path.expanduser("~/AtriaTrade/data/forward_logs")
    files = sorted(glob.glob(os.path.join(log_dir, "session_*.json")))
    if not files:
        print("[ERROR] No forward session logs found in data/forward_logs/")
        return

    all_trades = []
    total_net_pnl = 0.0

    print("=" * 80)
    print(f"[FORWARD JOURNAL ANALYZER] Found {len(files)} session log(s)")
    print("=" * 80)

    for fpath in files:
        fname = os.path.basename(fpath)
        try:
            with open(fpath, "r") as f:
                data = json.load(f)
                trades = data.get("trades", [])
                net_pnl = data.get("net_pnl", 0.0)
                total_net_pnl += net_pnl
                all_trades.extend(trades)
                print(f"File: {fname:<30} | Trades: {len(trades):<3} | Session Net PnL: {net_pnl:+12,.2f} TMN")
        except Exception as e:
            print(f"[ERROR] Failed reading {fname}: {e}")

    total_count = len(all_trades)
    print("-" * 80)
    if total_count == 0:
        print("[SUMMARY] No executed trades recorded across sessions.")
        print("=" * 80)
        return

    wins = [t for t in all_trades if t.get("net_pnl_tmn", 0.0) > 0]
    losses = [t for t in all_trades if t.get("net_pnl_tmn", 0.0) <= 0]

    win_count = len(wins)
    loss_count = len(losses)
    win_rate = (win_count / total_count) * 100.0

    gross_profit = sum(t.get("net_pnl_tmn", 0.0) for t in wins)
    gross_loss = abs(sum(t.get("net_pnl_tmn", 0.0) for t in losses))

    profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else (999.0 if gross_profit > 0 else 0.0)
    expectancy_tmn = total_net_pnl / total_count

    returns = [t.get("return_pct", 0.0) for t in all_trades]
    mean_ret = sum(returns) / total_count
    var_ret = sum((r - mean_ret) ** 2 for r in returns) / total_count if total_count > 1 else 0.0
    std_ret = math.sqrt(var_ret)
    sharpe_proxy = (mean_ret / std_ret) if std_ret > 1e-9 else 0.0

    # Drawdown calculation
    equity_curve = [0.0]
    curr_equity = 0.0
    max_equity = 0.0
    max_dd_tmn = 0.0

    for t in all_trades:
        curr_equity += t.get("net_pnl_tmn", 0.0)
        equity_curve.append(curr_equity)
        if curr_equity > max_equity:
            max_equity = curr_equity
        dd = max_equity - curr_equity
        if dd > max_dd_tmn:
            max_dd_tmn = dd

    exit_reasons = {}
    for t in all_trades:
        r = t.get("exit_reason", "UNKNOWN")
        exit_reasons[r] = exit_reasons.get(r, 0) + 1

    print("[AGGREGATED PERFORMANCE METRICS]")
    print(f"Total Completed Trades : {total_count}")
    print(f"Win / Loss Trades      : {win_count} / {loss_count}")
    print(f"Win Rate               : {win_rate:.2f}%")
    print(f"Total Fee-Adjusted PnL : {total_net_pnl:+,.2f} TMN")
    print(f"Trade Expectancy       : {expectancy_tmn:+,.2f} TMN / trade")
    print(f"Profit Factor          : {profit_factor:.3f}")
    print(f"Avg Return per Trade   : {mean_ret:+.4f}%")
    print(f"Return StdDev          : {std_ret:.4f}%")
    print(f"Trade Sharpe Proxy     : {sharpe_proxy:.3f}")
    print(f"Maximum Drawdown       : -{max_dd_tmn:,.2f} TMN")
    print("-" * 80)
    print("[EXIT REASONS BREAKDOWN]")
    for reason, cnt in exit_reasons.items():
        pct = (cnt / total_count) * 100.0
        print(f"  * {reason:<22}: {cnt} ({pct:.1f}%)")
    print("=" * 80)

if __name__ == "__main__":
    analyze()
