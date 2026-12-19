import json
import time
import urllib.request
from datetime import datetime, timezone

SYMBOL = "USDTTMN"
POLL_SECONDS = 5
TIMEOUT_SECONDS = 8

BASE_URL = "https://api.wallex.ir/v1"


def fetch_json(path):
    url = f"{BASE_URL}/{path}?symbol={SYMBOL}"
    headers = {
        "User-Agent": "AtriaTrade-ReadOnly-Diagnostic/1.0",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
    }
    request = urllib.request.Request(url, headers=headers)

    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        body = response.read().decode("utf-8")
        return json.loads(body)


def parse_trade_time(value):
    if not value:
        return None

    try:
        text = value.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except (TypeError, ValueError):
        return None


def get_market_snapshot():
    snapshot = {
        "received_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "bid": None,
        "ask": None,
        "last_price": None,
        "trade_timestamp": None,
        "trade_age_seconds": None,
        "depth_error": None,
        "trades_error": None,
    }

    try:
        data = fetch_json("depth")
        result = data.get("result") or {}
        bids = result.get("bid") or []
        asks = result.get("ask") or []

        if bids and asks:
            snapshot["bid"] = float(bids[0]["price"])
            snapshot["ask"] = float(asks[0]["price"])
        else:
            snapshot["depth_error"] = "Order book has no bid or ask levels."
    except Exception as exc:
        snapshot["depth_error"] = f"{type(exc).__name__}: {exc}"

    try:
        data = fetch_json("trades")
        result = data.get("result") or {}
        trades = result.get("latestTrades") or []

        if trades:
            latest = trades[0]
            snapshot["last_price"] = float(latest["price"])
            snapshot["trade_timestamp"] = latest.get("timestamp")

            trade_time = parse_trade_time(snapshot["trade_timestamp"])
            if trade_time is not None:
                age = datetime.now(timezone.utc) - trade_time
                snapshot["trade_age_seconds"] = round(age.total_seconds(), 1)
        else:
            snapshot["trades_error"] = "No trades returned by the endpoint."
    except Exception as exc:
        snapshot["trades_error"] = f"{type(exc).__name__}: {exc}"

    return snapshot


def main():
    print("=" * 78)
    print("[ATRIA-WALLEX-DIAGNOSTIC] Read-only market data check")
    print(f"[MARKET] {SYMBOL} | [POLL] {POLL_SECONDS}s")
    print("[MODE] No paper orders. No real orders. Press Ctrl+C to stop.")
    print("=" * 78)

    previous = None
    cycle = 0

    try:
        while True:
            cycle += 1
            snapshot = get_market_snapshot()

            bid = snapshot["bid"]
            ask = snapshot["ask"]
            last_price = snapshot["last_price"]
            trade_time = snapshot["trade_timestamp"]
            trade_age = snapshot["trade_age_seconds"]

            changed = (
                previous is not None
                and (
                    bid != previous["bid"]
                    or ask != previous["ask"]
                    or last_price != previous["last_price"]
                    or trade_time != previous["trade_timestamp"]
                )
            )

            duplicate_trade = (
                previous is not None
                and trade_time is not None
                and trade_time == previous["trade_timestamp"]
            )

            print(
                f"[CYCLE {cycle:04d}] "
                f"Received: {snapshot['received_at']} | "
                f"Bid: {bid} | Ask: {ask} | Last: {last_price} | "
                f"TradeTime: {trade_time} | TradeAgeSec: {trade_age} | "
                f"ChangedSincePrevious: {changed} | "
                f"SameLatestTrade: {duplicate_trade}"
            )

            if snapshot["depth_error"]:
                print(f"[DEPTH ERROR] {snapshot['depth_error']}")
            if snapshot["trades_error"]:
                print(f"[TRADES ERROR] {snapshot['trades_error']}")

            previous = snapshot
            time.sleep(POLL_SECONDS)

    except KeyboardInterrupt:
        print("\n[STOPPED] Diagnostic stopped by user. No orders were placed.")


if __name__ == "__main__":
    main()
