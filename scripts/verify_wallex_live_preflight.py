import sys
import os
import json
import urllib.request
import urllib.error

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

def check_wallex_public_connectivity():
    print("=== STEP 2.1: WALLEX LIVE READ-ONLY PRE-FLIGHT CHECK ===")
    url = "https://api.wallex.ir/v1/depth?symbol=USDTTMN"
    headers = {
        "User-Agent": "AtriaTrade-Bot/1.0",
        "Accept": "application/json"
    }
    
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            status_code = response.getcode()
            raw_data = response.read().decode("utf-8")
            data = json.loads(raw_data)
            
            if status_code != 200 or not data.get("success", False):
                print(f"FAILED: Wallex API responded with status {status_code}")
                return False
            
            result = data.get("result", {})
            asks = result.get("ask", [])
            bids = result.get("bid", [])
            
            if not asks or not bids:
                print("FAILED: Orderbook depth is empty.")
                return False
            
            best_ask = float(asks[0]["price"])
            best_bid = float(bids[0]["price"])
            spread = best_ask - best_bid
            spread_pct = (spread / best_ask) * 100
            
            print(f"STATUS          : HTTP {status_code} OK")
            print(f"PAIR            : USDTTMN")
            print(f"BEST BID (BUY)  : {best_bid:,.0f} TMN")
            print(f"BEST ASK (SELL) : {best_ask:,.0f} TMN")
            print(f"LIVE SPREAD     : {spread:,.0f} TMN ({spread_pct:.3f}%)")
            
            # Risk Gate: Spread must be strictly under 0.8% for safe live entry
            if spread_pct > 0.8:
                print(f"RISK_REJECT     : Spread {spread_pct:.2f}% exceeds max threshold (0.80%)")
                return False
                
            print("MARKET_CONDITION: LIQUID AND SAFE FOR MICROLOT TRADING")
            print("PREFLIGHT_STATUS: READONLY_GATE_PASSED")
            return True
            
    except urllib.error.URLError as e:
        print(f"NETWORK_ERROR   : Unable to reach Wallex ({e.reason})")
        return False
    except Exception as ex:
        print(f"ERROR           : {str(ex)}")
        return False

if __name__ == "__main__":
    success = check_wallex_public_connectivity()
    sys.exit(0 if success else 1)
