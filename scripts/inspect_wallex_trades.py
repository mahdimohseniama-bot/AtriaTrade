"""
ATRIA TRADE - WALLEX API RAW TRADE KEYS INSPECTOR (XAUTTMN)
Inspects exact schema returned by Wallex trades endpoint.
All terminal logs strictly 100% English.
"""
import requests
import json

SYMBOL = "XAUTTMN"
URLS = [
    f"https://api.wallex.ir/v1/trades?symbol={SYMBOL}",
    f"https://api.wallex.ir/v1/markets",
    f"https://api.wallex.ir/v1/depth?symbol={SYMBOL}"
]

print("=" * 80)
print(f"[*] CHECKING WALLEX ENDPOINTS STRUCTURE FOR {SYMBOL}")
print("=" * 80)

# Check trades endpoint
try:
    r = requests.get(URLS[0], timeout=4.0)
    print(f"[*] /v1/trades HTTP Status: {r.status_code}")
    if r.status_code == 200:
        data = r.json()
        print(f"[*] Trades Top Keys: {list(data.keys())}")
        result = data.get("result", {})
        if isinstance(result, dict):
            print(f"[*] Result Keys: {list(result.keys())}")
            for k, v in result.items():
                if isinstance(v, list):
                    print(f"[*] Key '{k}' contains {len(v)} items")
                    if len(v) > 0:
                        print(f"[*] First item in '{k}': {v[0]}")
        elif isinstance(result, list):
            print(f"[*] Result is list with {len(result)} items")
            if len(result) > 0:
                print(f"[*] First item: {result[0]}")
except Exception as e:
    print(f"[!] Error fetching trades: {e}")

# Check markets endpoint to see 24h stats of XAUTTMN
print("-" * 80)
try:
    r2 = requests.get(URLS[1], timeout=4.0)
    if r2.status_code == 200:
        res = r2.json().get("result", {})
        symbols = res.get("symbols", {})
        xaut = symbols.get(SYMBOL, {})
        if xaut:
            stats = xaut.get("stats", {})
            print(f"[*] Wallex Markets 24h Stats for {SYMBOL}:")
            print(f"    - Last Price: {float(stats.get('lastPrice', 0)):,.0f} TMN")
            print(f"    - 24h High:   {float(stats.get('highPrice', 0)):,.0f} TMN")
            print(f"    - 24h Low:    {float(stats.get('lowPrice', 0)):,.0f} TMN")
            print(f"    - 24h Vol:    {float(stats.get('volume', 0)):.4f} XAUT")
            print(f"    - 24h Value:  {float(stats.get('value', 0)):,.0f} TMN")
except Exception as e:
    print(f"[!] Error fetching markets: {e}")

print("=" * 80)
print("[*] INSPECTION COMPLETE.")
print("=" * 80)
