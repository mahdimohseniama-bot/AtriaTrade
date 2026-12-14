import os
import json
import pytest
from unittest.mock import MagicMock
from src.core.wallex_live_runner import WallexLiveRunner
from src.strategies.wallex_micro_strategy import WallexMicroStrategy
from src.core.wallex_trade_journal import WallexTradeJournal

def test_full_wallex_paper_session_flow(tmp_path):
    log_file = tmp_path / "test_session_trades.jsonl"
    journal = WallexTradeJournal(log_path=str(log_file))
    strategy = WallexMicroStrategy(imbalance_threshold=0.20, window_size=3)

    mock_client = MagicMock()
    mock_client.normalize_symbol.return_value = "btctmn"
    mock_client.get_order_book.return_value = {
        "success": True,
        "result": {
            "bid": [{"price": "10000000", "quantity": "2.5"}],
            "ask": [{"price": "10020000", "quantity": "0.5"}]
        }
    }

    runner = WallexLiveRunner(
        client=mock_client,
        symbol="BTCTM",
        interval_seconds=0,
        max_order_toman=300_000.0,
        max_daily_loss_toman=100_000.0,
        max_spread_pct=0.5,
        strategy=strategy,
        journal=journal
    )

    # Run 4 cycles to trigger warmup (3) and execution (1 buy) in dry-run
    runner.run_loop(iterations=4, dry_run=True)

    # Verify daily realized loss tracking
    assert runner.daily_realized_loss == 0.0

    # Verify simulated buy position was captured with exact runner keys
    assert runner.current_position is not None
    assert runner.current_position["symbol"] == "btctmn"
    assert runner.current_position["entry_price"] == 10020000.0
    assert runner.current_position["quantity"] > 0

    # Simulate position close to record completed trade into journal using dict
    trade_record = {
        "symbol": "btctmn",
        "entry_price": 10020000.0,
        "exit_price": 10040000.0,
        "quantity": 0.02994,
        "pnl_toman": 598.8,
        "mode": "DRY_RUN",
        "timestamp": 1700000000
    }
    journal.record_trade(trade_record)

    stats = journal.get_summary_stats()
    assert stats["total_trades"] >= 1
    assert stats["win_rate"] == 100.0
    assert os.path.exists(str(log_file))
