from src.adapters.paper_factory import PaperExchangeFactory

adapter = PaperExchangeFactory.create_adapter("wallex", initial_balances={"tmn": 20_000_000.0, "usdt": 100.0})
print("Initial:", adapter.get_balances())

o1 = adapter.place_order(symbol="USDTTMN", side="BUY", order_type="MARKET", amount=10.0)
print("Buy order:", o1)
print("Balances after BUY:", adapter.get_balances())

o2 = adapter.place_order(symbol="USDTTMN", side="SELL", order_type="MARKET", amount=10.0)
print("Sell order:", o2)
print("Balances after SELL:", adapter.get_balances())
