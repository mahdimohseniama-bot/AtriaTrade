class SMACrossStrategy:
    def __init__(self, fast_period=3, slow_period=5):
        self.fast_period = fast_period
        self.slow_period = slow_period

    def generate_signal(self, prices):
        if len(prices) < self.slow_period:
            return None
        
        fast_sma = sum(prices[-self.fast_period:]) / self.fast_period
        slow_sma = sum(prices[-self.slow_period:]) / self.slow_period
        
        if fast_sma > slow_sma:
            return "buy"
        elif fast_sma < slow_sma:
            return "sell"
        return None
