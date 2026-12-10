import logging
import os
import sys
import time

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.adapters.wallex_paper import WallexPaperAdapter
from src.core.risk_manager import RiskManager
from src.strategies.sma_cross_strategy import SMACrossStrategy

try:
    from src.core.wallex_paper_live_runner import WallexPaperLiveRunner
except ImportError:
    WallexPaperLiveRunner = None


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("WallexPaperRunner")


class AlertNotifier:
    """Default no-op notifier used by the paper runner."""

    def notify(self, title: str = "", message: str = "", **kwargs):
        logger.info("Notify: [%s] %s", title, message)

    def send_alert(self, message: str = "", title: str = "", **kwargs):
        self.notify(title=title, message=message, **kwargs)


def _extract_price(ticker):
    if not isinstance(ticker, dict):
        return 0.0

    value = ticker.get("price", ticker.get("last_price", 0.0))

    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _notify(notifier, title: str, message: str):
    notify = getattr(notifier, "notify", None)
    if callable(notify):
        notify(title=title, message=message)


def run_loop(
    duration_seconds=4,
    interval_seconds=2,
    symbol="BTCUSDT",
    runner=None,
    **kwargs,
):
    """
    Execute a bounded paper-trading loop.

    This function is intentionally dependency-injectable through module-level
    classes so the integration tests can replace the adapter, risk manager,
    strategy, and notifier with mocks.
    """
    start_time = time.time()

    adapter = kwargs.pop("adapter", None) or WallexPaperAdapter()
    risk = kwargs.pop("risk", None) or RiskManager()
    strategy = kwargs.pop("strategy", None) or SMACrossStrategy(symbol=symbol)
    notifier = kwargs.pop("notifier", None) or AlertNotifier()

    position = None
    results = []

    while (time.time() - start_time) < duration_seconds:
        try:
            ticker = adapter.get_ticker(symbol)
        except StopIteration:
            break
        except Exception as exc:
            logger.warning("Failed to fetch ticker: %s", exc)
            break

        if not ticker:
            break

        price = _extract_price(ticker)
        if price <= 0:
            break

        can_trade = getattr(risk, "can_trade_today", None)
        if callable(can_trade) and not can_trade():
            time.sleep(interval_seconds)
            continue

        signal_generator = getattr(strategy, "generate_signal", None)
        signal = signal_generator(price=price) if callable(signal_generator) else "HOLD"

        if signal == "BUY" and position is None:
            order = adapter.place_order(
                symbol=symbol,
                side="buy",
                amount=1.0,
                price=price,
            )
            order = order or {}
            position = {
                "symbol": symbol,
                "entry_price": price,
                "order_id": order.get("order_id"),
            }

            _notify(
                notifier,
                "ORDER_BUY_FILLED",
                f"BUY order executed at {price}",
            )
            results.append(
                {
                    "event": "buy",
                    "price": price,
                    "order": order,
                }
            )

        elif position is not None and (
            signal == "SELL"
            or price >= position["entry_price"] * 1.02
        ):
            order = adapter.place_order(
                symbol=symbol,
                side="sell",
                amount=1.0,
                price=price,
            )
            order = order or {}

            _notify(
                notifier,
                "POSITION_EXIT_TP",
                f"SELL order executed at {price} (TP Exit)",
            )
            results.append(
                {
                    "event": "sell",
                    "price": price,
                    "order": order,
                }
            )
            position = None

        time.sleep(interval_seconds)

    return results


def run_forward_paper_simulation():
    if WallexPaperLiveRunner is None:
        raise RuntimeError("WallexPaperLiveRunner is unavailable")

    symbol = "USDTTMN"
    runner = WallexPaperLiveRunner(
        symbol=symbol,
        trade_amount=10.0,
        stop_loss_pct=0.015,
        take_profit_pct=0.02,
        initial_balances={"tmn": 25_000_000.0, "usdt": 100.0},
    )
    strategy = SMACrossStrategy(symbol=symbol, fast_period=3, slow_period=5)

    simulated_ticks = [
        310000.0,
        310500.0,
        310200.0,
        309800.0,
        310000.0,
        308500.0,
        308000.0,
        311500.0,
        313000.0,
        315000.0,
        317500.0,
        321000.0,
    ]

    print("=== STARTING WALLEX PAPER FORWARD CYCLE ===")
    start_tmn = runner.adapter.get_balance("tmn")
    start_usdt = runner.adapter.get_balance("usdt")
    print(
        f"Initial Balances | TMN: {start_tmn:,.2f} | "
        f"USDT: {start_usdt:,.2f}"
    )

    for idx, price in enumerate(simulated_ticks, 1):
        signal = strategy.generate_signal(price)
        result = runner.process_tick(
            price,
            signal=signal if signal in ["BUY", "SELL"] else None,
        )
        print(
            f"Tick {idx:02d} | Price: {price:,.0f} | "
            f"Signal: {signal or 'NONE'} | Action: {result['action']}"
        )

    end_tmn = runner.adapter.get_balance("tmn")
    end_usdt = runner.adapter.get_balance("usdt")
    net_pnl = end_tmn - start_tmn

    print("\n=== WALLEX FORWARD TEST COMPLETED ===")
    print(f"Final Balances   | TMN: {end_tmn:,.2f} | USDT: {end_usdt:,.2f}")
    print(f"Net TMN PnL      | {net_pnl:+,.2f} TMN")

    assert net_pnl > 0, "Strategy should have closed with net profit"
    print("STATUS: FORWARD_PAPER_SIMULATION_SUCCESS")


if __name__ == "__main__":
    run_forward_paper_simulation()
