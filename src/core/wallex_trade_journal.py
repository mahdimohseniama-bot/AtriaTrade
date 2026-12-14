import json
import os
from datetime import datetime, timezone
from typing import Dict, Any, List

class WallexTradeJournal:
    """
    Lightweight, persistent JSONL trade logger for Wallex micro-orders.
    Ensures trade records survive process terminations on mobile/Termux.
    """
    def __init__(self, log_path: str = "logs/wallex_trades.jsonl"):
        self.log_path = log_path
        os.makedirs(os.path.dirname(self.log_path), exist_ok=True)

    def record_trade(self, trade_data: Dict[str, Any]) -> None:
        """Append a completed or simulated trade to the JSONL log."""
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            **trade_data
        }
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def load_trades(self) -> List[Dict[str, Any]]:
        """Read all recorded trades from the log."""
        if not os.path.exists(self.log_path):
            return []
        trades = []
        with open(self.log_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        trades.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        return trades

    def get_summary_stats(self) -> Dict[str, Any]:
        """Compute summary statistics for logged trades."""
        trades = self.load_trades()
        total = len(trades)
        if total == 0:
            return {"total_trades": 0, "total_pnl_toman": 0.0, "win_rate": 0.0}

        realized_pnl = sum(t.get("pnl_toman", 0.0) for t in trades)
        profitable = sum(1 for t in trades if t.get("pnl_toman", 0.0) > 0)
        win_rate = (profitable / total) * 100.0

        return {
            "total_trades": total,
            "total_pnl_toman": round(realized_pnl, 2),
            "profitable_trades": profitable,
            "win_rate": round(win_rate, 2)
        }
