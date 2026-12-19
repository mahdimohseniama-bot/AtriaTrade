import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.adapters.wallex_paper import WallexPaperAdapter
from src.core.dynamic_trailing_stop import DynamicTrailingStop

def test_trailing_ratchet_simulation():
    print("[WALLEX-TRAILING-RATCHET] Starting ratchet and stop-hit simulation...")
    adapter = WallexPaperAdapter()
    symbol = "USDTTMN"
    ticker = adapter.get_ticker(symbol)
    base_price = float(ticker.get("bid", 290000.0))

    qty = 10.0
    print(f"[WALLEX-TRAILING-RATCHET] Base Entry: {qty} USDT @ {base_price:,.0f} TMN")
    
    # 0.5% activation, 0.4% trailing offset
    tracker = DynamicTrailingStop(
        symbol=symbol,
        side="LONG",
        entry_price=base_price,
        activation_pct=0.005,
        default_offset_pct=0.004
    )

    # 1. Price pumps +1.0% -> Trailing must activate and ratchet stop upwards
    pump_price = base_price * 1.010
    res_pump = tracker.update(pump_price)
    print(f"[PUMP +1.0%] Price: {pump_price:,.0f} | Active: {res_pump['is_active']} | StopPrice: {res_pump['stop_price']:,.0f}")
    assert res_pump["is_active"] is True, "Trailing stop should be active after +1.0% pump"
    assert res_pump["stop_price"] > base_price, "Stop price should be locked in profit above entry"

    # 2. Price dumps below stop_price -> Stop hit triggered
    dump_price = res_pump["stop_price"] - 50.0
    res_dump = tracker.update(dump_price)
    print(f"[DUMP TRIGGER] Price: {dump_price:,.0f} | StopHit: {res_dump['stop_hit']} | Closed by Ratchet Stop")
    assert res_dump["stop_hit"] is True, "Stop hit flag must be True when price drops below stop_price"

    # Execute paper exit
    exit_order = adapter.place_order(symbol=symbol, side="sell", order_type="limit", amount=qty, price=dump_price)
    realized_pnl = (dump_price - base_price) * qty
    print(f"[WALLEX-TRAILING-RATCHET] Paper Exit Status: {exit_order.get('status')} | Realized PnL: {realized_pnl:+,.0f} TMN")
    print("[WALLEX-TRAILING-RATCHET] Ratchet simulation PASSED.")

if __name__ == "__main__":
    test_trailing_ratchet_simulation()
