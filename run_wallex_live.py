#!/usr/bin/env python3
import os
import sys
import argparse
from src.exchange.adapters.wallex_live import WallexLiveClient
from src.core.wallex_live_runner import WallexLiveRunner
from src.strategies.wallex_micro_strategy import WallexMicroStrategy
from src.core.wallex_trade_journal import WallexTradeJournal

def parse_args():
    parser = argparse.ArgumentParser(description="AtriaTrade Wallex Live & Dry-Run Execution Interface")
    parser.add_argument("--symbol", type=str, default="BTCTM", help="Trading symbol (e.g., BTCTM, USDTTM)")
    parser.add_argument("--interval", type=int, default=5, help="Polling interval in seconds (default: 5)")
    parser.add_argument("--iterations", type=int, default=None, help="Max iterations to run (None for infinite)")
    parser.add_argument("--dry-run", action="store_true", default=False, help="Run in simulation mode without real orders")
    parser.add_argument("--max-order", type=float, default=500_000.0, help="Max capital per micro-order in Toman")
    parser.add_argument("--max-loss", type=float, default=200_000.0, help="Daily loss tripwire in Toman")
    parser.add_argument("--max-spread", type=float, default=0.80, help="Max spread allowed in percentage (default: 0.8%)")
    parser.add_argument("--log-path", type=str, default="logs/wallex_trades.jsonl", help="Path to trade journal JSONL")
    return parser.parse_args()

def main():
    args = parse_args()

    print("=================================================================")
    print(" [AtriaTrade] Wallex Live Trading Session Initializer")
    print(f" Symbol: {args.symbol} | Interval: {args.interval}s | Dry-Run: {args.dry_run}")
    print(f" Limits -> Max Order: {args.max_order:,.0f} TM | Daily Loss Cap: {args.max_loss:,.0f} TM | Max Spread: {args.max_spread}%")
    print(f" Journal Log: {args.log_path}")
    print("=================================================================")

    api_key = os.environ.get("WALLEX_API_KEY", "")
    client = WallexLiveClient(api_key=api_key)

    print("[STATUS] Verifying depth connection...")
    depth = client.get_order_book(args.symbol)
    if not depth.get("success"):
        print(f"[FATAL] Cannot connect to Wallex orderbook: {depth.get('error')}")
        sys.exit(1)

    result = depth.get("result", {})
    best_bid = result.get("bid", [{}])[0].get("price", "N/A")
    best_ask = result.get("ask", [{}])[0].get("price", "N/A")
    spread = ((float(best_ask) - float(best_bid)) / float(best_bid)) * 100.0 if best_bid != "N/A" and float(best_bid) > 0 else 0.0

    print(f"[OK] Depth connected: Best Bid={float(best_bid):,.0f} TM | Best Ask={float(best_ask):,.0f} TM | Spread={spread:.3f}%")
    print("[RUNNING] Starting monitoring cycles...")

    journal = WallexTradeJournal(log_path=args.log_path)
    strategy = WallexMicroStrategy(imbalance_threshold=0.25, window_size=5)

    runner = WallexLiveRunner(
        client=client,
        symbol=args.symbol,
        interval_seconds=args.interval,
        max_order_toman=args.max_order,
        max_daily_loss_toman=args.max_loss,
        max_spread_pct=args.max_spread,
        strategy=strategy,
        journal=journal
    )

    runner.run_loop(iterations=args.iterations, dry_run=args.dry_run)

    # Print final session trade journal summary
    stats = journal.get_summary_stats()
    print("=================================================================")
    print(" [AtriaTrade] Session Journal Summary")
    print(f" Total Trades: {stats['total_trades']} | Win Rate: {stats['win_rate']}%")
    print(f" Realized PnL: {stats['total_pnl_toman']:+,.0f} TM")
    print("=================================================================")

if __name__ == "__main__":
    main()
