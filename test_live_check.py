import requests

try:
    res = requests.get("https://api.wallex.ir/v1/depth?symbol=USDTTMN", timeout=5)
    data = res.json()
    if data.get("success"):
        result = data.get("result", {})
        bids = result.get("bid", [])
        asks = result.get("ask", [])
        top_bid = bids[0]["price"] if bids else 0
        top_ask = asks[0]["price"] if asks else 0
        print(f"SUCCESS: Top Bid={top_bid}, Top Ask={top_ask}")
    else:
        print("API returned success=false")
except Exception as e:
    print(f"Network/Filter note: {e}")
