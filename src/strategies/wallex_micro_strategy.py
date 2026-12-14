from typing import Dict, Any, List

class WallexMicroStrategy:
    """
    Micro-capital strategy using orderbook imbalance and short-term mid-price momentum.
    Tailored for low-spread pairs like BTC/TMN on Wallex.
    """
    def __init__(self, imbalance_threshold: float = 0.25, window_size: int = 5):
        self.imbalance_threshold = imbalance_threshold
        self.window_size = window_size
        self.mid_history: List[float] = []

    def calculate_imbalance(self, bids: List[Any], asks: List[Any]) -> float:
        """
        Calculate order book depth imbalance: (bid_vol - ask_vol) / (bid_vol + ask_vol)
        Ranges between -1.0 (heavy sell wall) and +1.0 (heavy buy wall).
        """
        if not bids or not asks:
            return 0.0

        bid_vol = 0.0
        for b in bids[:5]:
            qty = float(b["quantity"]) if isinstance(b, dict) else float(b[1])
            bid_vol += qty

        ask_vol = 0.0
        for a in asks[:5]:
            qty = float(a["quantity"]) if isinstance(a, dict) else float(a[1])
            ask_vol += qty

        total_vol = bid_vol + ask_vol
        if total_vol <= 0:
            return 0.0

        return (bid_vol - ask_vol) / total_vol

    def evaluate_signal(self, snapshot: Dict[str, Any], bids: List[Any], asks: List[Any]) -> str:
        """
        Evaluate trading signal: 'BUY', 'SELL', or 'HOLD'.
        """
        if not snapshot.get("valid"):
            return "HOLD"

        mid_price = snapshot.get("mid_price", 0.0)
        self.mid_history.append(mid_price)
        if len(self.mid_history) > self.window_size:
            self.mid_history.pop(0)

        if len(self.mid_history) < 3:
            return "HOLD"

        imbalance = self.calculate_imbalance(bids, asks)
        momentum = self.mid_history[-1] - self.mid_history[0]

        if imbalance > self.imbalance_threshold and momentum > 0:
            return "BUY"
        elif imbalance < -self.imbalance_threshold and momentum < 0:
            return "SELL"

        return "HOLD"
