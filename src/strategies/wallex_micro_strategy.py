from typing import Dict, Any, List

class WallexMicroStrategy:
    """
    Micro-imbalance and orderbook flow strategy designed for Wallex market microstructure.
    Analyzes top-of-book bid/ask volume asymmetry to generate BUY/SELL/HOLD signals.
    """
    def __init__(self, imbalance_threshold: float = 0.25, window_size: int = 5, rolling_window: int = None):
        self.imbalance_threshold = imbalance_threshold
        self.window_size = rolling_window if rolling_window is not None else window_size
        self.history: List[float] = []

    def calculate_imbalance(self, bids: List[Any], asks: List[Any], depth_levels: int = 5) -> float:
        """
        Calculate volume imbalance ratio between top bids and asks:
        Imbalance = (Bid_Vol - Ask_Vol) / (Bid_Vol + Ask_Vol)
        Range: [-1.0 (Full Bearish) to +1.0 (Full Bullish)]
        """
        if not bids or not asks:
            return 0.0

        bid_vol = 0.0
        ask_vol = 0.0

        for b in bids[:depth_levels]:
            qty = float(b.get("quantity", 0.0)) if isinstance(b, dict) else float(b[1])
            bid_vol += qty

        for a in asks[:depth_levels]:
            qty = float(a.get("quantity", 0.0)) if isinstance(a, dict) else float(a[1])
            ask_vol += qty

        total_vol = bid_vol + ask_vol
        if total_vol == 0:
            return 0.0

        imbalance = (bid_vol - ask_vol) / total_vol
        return round(imbalance, 4)

    # Alias for compatibility with older references
    calculate_orderbook_imbalance = calculate_imbalance

    def evaluate_signal(self, snapshot: Dict[str, Any], bids: List[Any], asks: List[Any]) -> str:
        """
        Evaluate entry/exit signals based on orderbook imbalance and history window.
        Returns: 'BUY', 'SELL', or 'HOLD'
        """
        imbalance = self.calculate_imbalance(bids, asks)
        self.history.append(imbalance)
        if len(self.history) > self.window_size:
            self.history.pop(0)

        # Require at least 3 samples to establish reliable trend
        if len(self.history) < 3:
            return "HOLD"

        avg_imbalance = sum(self.history) / len(self.history)

        if avg_imbalance >= self.imbalance_threshold:
            return "BUY"
        elif avg_imbalance <= -self.imbalance_threshold:
            return "SELL"
        return "HOLD"
