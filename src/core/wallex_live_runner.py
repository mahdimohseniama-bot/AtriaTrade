import time
import logging
from typing import Dict, Any, Optional
from src.exchange.adapters.wallex_live import WallexLiveClient
from src.strategies.wallex_micro_strategy import WallexMicroStrategy
from src.core.wallex_trade_journal import WallexTradeJournal

logger = logging.getLogger("AtriaTrade.WallexLiveRunner")
if not logger.handlers:
    handler = logging.StreamHandler()
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

class WallexLiveRunner:
    """
    Live trading runner and orchestrator for Wallex.
    Safely executes micro-orders, tracks real market spread,
    enforces capital tripwires, and persists journal records.
    """
    def __init__(
        self,
        client: WallexLiveClient,
        symbol: str = "btctmn",
        interval_seconds: int = 10,
        max_order_toman: float = 500_000.0,
        max_daily_loss_toman: float = 200_000.0,
        max_spread_pct: float = 0.80,
        strategy: Optional[WallexMicroStrategy] = None,
        journal: Optional[WallexTradeJournal] = None
    ):
        self.client = client
        self.symbol = self.client.normalize_symbol(symbol)
        self.interval_seconds = interval_seconds
        self.max_order_toman = max_order_toman
        self.max_daily_loss_toman = max_daily_loss_toman
        self.max_spread_pct = max_spread_pct
        self.strategy = strategy or WallexMicroStrategy()
        self.journal = journal or WallexTradeJournal()

        self.running = False
        self.daily_realized_loss = 0.0
        self.total_orders_placed = 0
        self.current_position: Optional[Dict[str, Any]] = None

    def get_latest_market_snapshot(self) -> Dict[str, Any]:
        """Fetch and parse live orderbook snapshot from Wallex."""
        depth = self.client.get_order_book(self.symbol)
        if not depth.get("success"):
            logger.warning(f"Failed to fetch orderbook for {self.symbol}: {depth.get('error')}")
            return {"valid": False, "error": depth.get("error")}

        res = depth.get("result", {})
        bids = res.get("bid", [])
        asks = res.get("ask", [])

        if not bids or not asks:
            return {"valid": False, "error": "Empty orderbook received"}

        try:
            best_bid = float(bids[0]["price"]) if isinstance(bids[0], dict) else float(bids[0][0])
            best_ask = float(asks[0]["price"]) if isinstance(asks[0], dict) else float(asks[0][0])
            spread_pct = ((best_ask - best_bid) / best_bid) * 100.0 if best_bid > 0 else 0.0

            return {
                "valid": True,
                "symbol": self.symbol,
                "best_bid": best_bid,
                "best_ask": best_ask,
                "mid_price": (best_bid + best_ask) / 2.0,
                "spread_pct": round(spread_pct, 4),
                "raw_bids": bids,
                "raw_asks": asks
            }
        except (KeyError, IndexError, ValueError) as e:
            logger.error(f"Error parsing orderbook data: {e}")
            return {"valid": False, "error": str(e)}

    def evaluate_spread_safety(self, snapshot: Dict[str, Any]) -> bool:
        """Check if market spread is tight enough for safe micro-execution."""
        if not snapshot.get("valid"):
            return False
        spread = snapshot.get("spread_pct", 99.0)
        if spread > self.max_spread_pct:
            logger.warning(f"Spread too wide ({spread:.3f}% > {self.max_spread_pct}%). Skipping execution cycle.")
            return False
        return True

    def execute_live_cycle(self, dry_run: bool = True) -> Dict[str, Any]:
        """Execute a single evaluation cycle: check spread, risk rules, and signals."""
        snapshot = self.get_latest_market_snapshot()
        if not snapshot.get("valid"):
            return {"status": "skipped", "reason": "invalid_market_snapshot"}

        spread_ok = self.evaluate_spread_safety(snapshot)
        if not spread_ok:
            return {"status": "skipped", "reason": "excessive_spread", "spread_pct": snapshot["spread_pct"]}

        if self.daily_realized_loss >= self.max_daily_loss_toman:
            logger.critical(f"Daily loss tripwire triggered! ({self.daily_realized_loss:,.0f} TM >= {self.max_daily_loss_toman:,.0f} TM). Halting execution.")
            return {"status": "halted", "reason": "daily_loss_limit_reached"}

        signal = self.strategy.evaluate_signal(snapshot, snapshot.get("raw_bids", []), snapshot.get("raw_asks", []))
        execution_result = "NONE"

        if signal == "BUY" and self.current_position is None:
            price = snapshot["best_ask"]
            qty = round(self.max_order_toman / price, 6) if price > 0 else 0.0
            if qty > 0:
                if dry_run:
                    execution_result = f"SIMULATED_BUY @ {price:,.0f} TM (qty: {qty})"
                    self.current_position = {"entry_price": price, "quantity": qty, "symbol": self.symbol}
                    self.total_orders_placed += 1
                else:
                    order_res = self.client.safe_place_order(self.symbol, "buy", "limit", price, qty)
                    if order_res.get("success"):
                        execution_result = f"LIVE_BUY_PLACED @ {price:,.0f} TM"
                        self.current_position = {"entry_price": price, "quantity": qty, "symbol": self.symbol}
                        self.total_orders_placed += 1
                    else:
                        execution_result = f"BUY_FAILED: {order_res.get('error')}"

        elif signal == "SELL" and self.current_position is not None:
            price = snapshot["best_bid"]
            qty = self.current_position["quantity"]
            entry_price = self.current_position["entry_price"]
            pnl_tm = (price - entry_price) * qty

            trade_record = {
                "symbol": self.symbol,
                "entry_price": entry_price,
                "exit_price": price,
                "quantity": qty,
                "pnl_toman": round(pnl_tm, 2),
                "mode": "DRY_RUN" if dry_run else "REAL"
            }

            if dry_run:
                execution_result = f"SIMULATED_SELL @ {price:,.0f} TM | PnL: {pnl_tm:+,.0f} TM"
                self.journal.record_trade(trade_record)
                self.current_position = None
                self.total_orders_placed += 1
                if pnl_tm < 0:
                    self.daily_realized_loss += abs(pnl_tm)
            else:
                order_res = self.client.safe_place_order(self.symbol, "sell", "limit", price, qty)
                if order_res.get("success"):
                    execution_result = f"LIVE_SELL_PLACED @ {price:,.0f} TM | PnL: {pnl_tm:+,.0f} TM"
                    self.journal.record_trade(trade_record)
                    self.current_position = None
                    self.total_orders_placed += 1
                    if pnl_tm < 0:
                        self.daily_realized_loss += abs(pnl_tm)
                else:
                    execution_result = f"SELL_FAILED: {order_res.get('error')}"

        return {
            "status": "ready",
            "symbol": self.symbol,
            "mid_price": snapshot["mid_price"],
            "spread_pct": snapshot["spread_pct"],
            "signal": signal,
            "execution": execution_result,
            "dry_run": dry_run
        }

    def run_loop(self, iterations: Optional[int] = None, dry_run: bool = True) -> None:
        """Run continuous live/dry monitoring loop with clean exit."""
        self.running = True
        logger.info(f"Starting Wallex Live Runner loop for {self.symbol} (Dry-Run: {dry_run}, Interval: {self.interval_seconds}s)")
        count = 0
        try:
            while self.running:
                res = self.execute_live_cycle(dry_run=dry_run)
                if res.get("status") == "halted":
                    break

                if res.get("status") == "ready":
                    exec_info = f" | Exec: {res['execution']}" if res['execution'] != "NONE" else ""
                    logger.info(f"[CYCLE {count+1}] Symbol={res['symbol']} | Mid={res['mid_price']:,.0f} TM | Spread={res['spread_pct']:.3f}% | Sig={res['signal']}{exec_info}")

                count += 1
                if iterations is not None and count >= iterations:
                    break

                time.sleep(self.interval_seconds)
        except KeyboardInterrupt:
            logger.info("Termination signal received. Shutting down gracefully...")
        finally:
            self.running = False
            summary = self.journal.get_summary_stats()
            logger.info(f"Session finished. Cycles: {count} | Total Trades: {summary['total_trades']} | Total PnL: {summary['total_pnl_toman']:+,.0f} TM")
