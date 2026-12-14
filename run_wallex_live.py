import os
import sys
import argparse
from src.exchange.adapters.wallex_live import WallexLiveClient
from src.exchange.adapters.wallex_safety_guard import WallexLiveSafetyGuard
from src.core.wallex_live_runner import WallexLiveRunner

def parse_args():
    parser = argparse.ArgumentParser(description="AtriaTrade Wallex Live Micro-Trading Runner")
    parser.add_argument("--symbol", default="BTCTM", help="Trading pair symbol (default: BTCTM)")
    parser.add_argument("--interval", type=int, default=5, help="Loop interval in seconds (default: 5)")
    parser.add_argument("--iterations", type=int, default=None, help="Max cycles to run before exiting (default: infinite)")
    parser.add_argument("--max-order-tm", type=float, default=500_000.0, help="Max per-order value in Toman (default: 500,000)")
    parser.add_argument("--max-daily-loss-tm", type=float, default=200_000.0, help="Max daily loss tripwire in Toman (default: 200,000)")
    parser.add_argument("--max-spread", type=float, default=0.80, help="Max allowable spread percentage (default: 0.80)")
    parser.add_argument("--dry-run", action="store_true", help="Monitor and log without placing orders")
    return parser.parse_args()

def main():
    args = parse_args()
    api_key = os.getenv("WALLEX_API_KEY", "")

    print("=" * 65)
    print(" [AtriaTrade] Wallex Live Trading Session Initializer")
    print(f" Symbol: {args.symbol} | Interval: {args.interval}s | Dry-Run: {args.dry_run}")
    print(f" Limits -> Max Order: {args.max_order_tm:,.0f} TM | Daily Loss Cap: {args.max_daily_loss_tm:,.0f} TM | Max Spread: {args.max_spread}%")
    print("=" * 65)

    if not args.dry_run and not api_key:
        print("[ERROR] WALLEX_API_KEY is not set. Export it or run with --dry-run mode.")
        sys.exit(1)

    guard = WallexLiveSafetyGuard(
        max_order_value_toman=args.max_order_tm,
        max_daily_loss_toman=args.max_daily_loss_tm
    )
    client = WallexLiveClient(api_key=api_key, safety_guard=guard)
    runner = WallexLiveRunner(
        client=client,
        symbol=args.symbol,
        interval_seconds=args.interval,
        max_order_toman=args.max_order_tm,
        max_daily_loss_toman=args.max_daily_loss_tm,
        max_spread_pct=args.max_spread
    )

    print("[STATUS] Verifying depth connection...")
    initial_check = runner.get_latest_market_snapshot()
    if not initial_check.get("valid"):
        print(f"[ERROR] Could not connect to market depth: {initial_check.get('error')}")
        sys.exit(1)

    print(f"[OK] Depth connected: Best Bid={initial_check['best_bid']:,.0f} TM | Best Ask={initial_check['best_ask']:,.0f} TM | Spread={initial_check['spread_pct']:.3f}%")
    print("[RUNNING] Starting monitoring cycles...")

    runner.run_loop(iterations=args.iterations, dry_run=args.dry_run)

if __name__ == "__main__":
    main()
