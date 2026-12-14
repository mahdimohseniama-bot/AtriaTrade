import os
import pytest
from src.core.wallex_trade_journal import WallexTradeJournal

@pytest.fixture
def temp_journal(tmp_path):
    log_file = tmp_path / "test_trades.jsonl"
    return WallexTradeJournal(log_path=str(log_file))

def test_journal_record_and_load(temp_journal):
    trade = {
        "symbol": "btctmn",
        "entry_price": 1000.0,
        "exit_price": 1050.0,
        "quantity": 0.01,
        "pnl_toman": 0.50,
        "mode": "DRY_RUN"
    }
    temp_journal.record_trade(trade)
    trades = temp_journal.load_trades()
    assert len(trades) == 1
    assert trades[0]["symbol"] == "btctmn"
    assert trades[0]["pnl_toman"] == 0.50

def test_journal_summary_stats(temp_journal):
    temp_journal.record_trade({"pnl_toman": 100.0})
    temp_journal.record_trade({"pnl_toman": -50.0})
    temp_journal.record_trade({"pnl_toman": 200.0})

    stats = temp_journal.get_summary_stats()
    assert stats["total_trades"] == 3
    assert stats["total_pnl_toman"] == 250.0
    assert stats["profitable_trades"] == 2
    assert round(stats["win_rate"], 1) == 66.7
