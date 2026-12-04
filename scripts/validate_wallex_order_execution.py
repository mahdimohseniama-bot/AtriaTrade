import logging
from src.adapters.wallex_paper import WallexPaperAdapter

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger("AtriaTradeOrderValidation")

def get_all_adapter_balances(adapter):
    if hasattr(adapter, "get_all_balances"):
        return adapter.get_all_balances()
    elif hasattr(adapter, "get_balances"):
        return adapter.get_balances()
    else:
        # Fallback to direct wallet access if methods are missing
        return getattr(adapter, "wallets", {})

def validate_response(response, expected_side, expected_symbol, expected_amount, expected_price):
    if not isinstance(response, dict):
        raise AssertionError(f"Response is not a dictionary: {response!r}")

    if response.get("status") != "success":
        raise AssertionError(f"Order was not accepted: {response!r}")

    result = response.get("result")
    if not isinstance(result, dict):
        raise AssertionError(f"Missing result object: {response!r}")

    if result.get("status") != "FILLED":
        raise AssertionError(f"Order is not FILLED: {response!r}")

    actual_side = str(result.get("side", "")).lower()
    actual_symbol = str(result.get("symbol", "")).upper()
    actual_price = float(result.get("price"))

    actual_amount = result.get("executedQty")
    if actual_amount is None:
        actual_amount = result.get("origQty")
    if actual_amount is None:
        actual_amount = result.get("quantity")
    if actual_amount is None:
        actual_amount = response.get("quantity")

    if actual_amount is None:
        raise AssertionError(f"Missing executed amount in order response: {response!r}")

    actual_amount = float(actual_amount)

    if actual_side != expected_side.lower():
        raise AssertionError(f"Unexpected side: expected={expected_side}, actual={actual_side}")

    if actual_symbol != expected_symbol.upper():
        raise AssertionError(f"Unexpected symbol: expected={expected_symbol}, actual={actual_symbol}")

    if abs(actual_amount - expected_amount) > 1e-12:
        raise AssertionError(f"Unexpected amount: expected={expected_amount}, actual={actual_amount}")

    if abs(actual_price - expected_price) > 1e-9:
        raise AssertionError(f"Unexpected price: expected={expected_price}, actual={actual_price}")

    logger.info(
        "Validated FILLED order: side=%s symbol=%s amount=%.8f price=%.2f",
        actual_side, actual_symbol, actual_amount, actual_price
    )

def main():
    symbol = "BTCTM"
    price = 3_500_000_000.0
    amount = 0.005

    adapter = WallexPaperAdapter()
    if hasattr(adapter, "set_market_price"):
        adapter.set_market_price(symbol, price)

    before = get_all_adapter_balances(adapter)
    logger.info("Balances before order: %s", before)

    place_method = getattr(adapter, "place_order", None)
    if place_method is None and hasattr(adapter, "create_order"):
        place_method = adapter.create_order

    response = place_method(
        symbol=symbol,
        side="buy",
        order_type="market",
        amount=amount,
        price=price
    )

    logger.info("Raw order response: %r", response)

    validate_response(
        response=response,
        expected_side="buy",
        expected_symbol=symbol,
        expected_amount=amount,
        expected_price=price
    )

    after = get_all_adapter_balances(adapter)
    logger.info("Balances after order: %s", after)

    btc_before = float(before.get("btc", 0.0))
    btc_after = float(after.get("btc", 0.0))

    if abs((btc_after - btc_before) - amount) > 1e-12:
        raise AssertionError(f"Unexpected BTC balance delta: expected={amount}, actual={btc_after - btc_before}")

    if float(after.get("tm", 0.0)) >= float(before.get("tm", 0.0)):
        raise AssertionError("TM balance did not decrease after BUY order")

    logger.info("Order execution validation passed successfully!")

if __name__ == "__main__":
    main()
