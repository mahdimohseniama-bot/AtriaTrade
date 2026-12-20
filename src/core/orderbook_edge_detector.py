from typing import Dict, Any, Tuple

class OrderBookEdgeDetector:
    def __init__(self, min_imbalance_ratio: float = 1.05, min_spread_guard_pct: float = 0.003, min_ofi_trigger: float = 0.05):
        self.min_imbalance_ratio = min_imbalance_ratio
        self.min_spread_guard_pct = min_spread_guard_pct
        self.min_ofi_trigger = min_ofi_trigger
        self.recent_ofi = []

    def compute_order_flow_imbalance(self, orderbook: Dict[str, Any], depth_levels: int = 5) -> float:
        bids = orderbook.get("raw_bids") or orderbook.get("bids", [])
        asks = orderbook.get("raw_asks") or orderbook.get("asks", [])
        
        if not bids or not asks:
            return 0.0
            
        def extract_volume(orders):
            vol = 0.0
            for item in orders[:depth_levels]:
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    vol += float(item[1])
                elif isinstance(item, dict):
                    vol += float(item.get("quantity", item.get("vol", 0.0)))
            return vol

        bid_vol = extract_volume(bids)
        ask_vol = extract_volume(asks)
        
        total_vol = bid_vol + ask_vol
        if total_vol <= 0:
            return 0.0
            
        imbalance = (bid_vol - ask_vol) / total_vol
        return round(imbalance, 3)

    def compute_imbalance(self, orderbook: Dict[str, Any]) -> float:
        return self.compute_order_flow_imbalance(orderbook)

    def evaluate_entry(self, orderbook: Dict[str, Any]) -> Tuple[bool, str, Dict[str, Any]]:
        best_bid = orderbook.get("best_bid", 0.0)
        best_ask = orderbook.get("best_ask", 0.0)
        spread_pct = orderbook.get("spread_pct", 0.0)
        
        ofi = self.compute_order_flow_imbalance(orderbook)
        self.recent_ofi.append(ofi)
        if len(self.recent_ofi) > 10:
            self.recent_ofi.pop(0)

        metrics = {
            "best_bid": best_bid,
            "best_ask": best_ask,
            "spread_pct": spread_pct,
            "imbalance": ofi,
            "ofi_detail": f"ORDER_FLOW_BUY_EDGE (OFI: {ofi:+.2f})"
        }

        # 1. Spread filter guard
        if spread_pct > self.min_spread_guard_pct:
            return False, f"EXCESSIVE_SPREAD ({spread_pct*100:.3f}% > {self.min_spread_guard_pct*100:.3f}%)", metrics

        # 2. Flow trigger: Positive OFI above micro-threshold
        if ofi < self.min_ofi_trigger:
            return False, f"INSUFFICIENT_BUY_PRESSURE (OFI: {ofi:+.2f})", metrics

        return True, "EDGE_CONFIRMED", metrics
