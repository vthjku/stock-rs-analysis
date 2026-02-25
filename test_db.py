import database as db
import traceback
import time

# Test 1: Without filters (market scoped to IN)
print("Test 1: RS High screener for IN market, no vol/price filters...")
t0 = time.time()
try:
    results = db.get_screener_results(signal_type='rs_high', days=5, market='IN')
    print(f'  Found {len(results)} stocks in {time.time()-t0:.2f}s')
    if results:
        r = results[0]
        print(f'  Sample: {r.get("symbol")}, vol_change: {r.get("vol_change_pct",0):.2f}%, price_change: {r.get("price_change_pct",0):.2f}%')
except Exception as e:
    traceback.print_exc()

# Test 2: With filters
print("\nTest 2: RS High screener for IN market, vol_change>=30, price_change>=2...")
t0 = time.time()
try:
    results = db.get_screener_results(signal_type='rs_high', days=5, market='IN', min_vol_change=30.0, min_price_change=2.0)
    print(f'  Found {len(results)} stocks in {time.time()-t0:.2f}s')
    for r in results[:5]:
        print(f'  {r.get("symbol")}: Vol {r.get("vol_change_pct",0):.2f}%, Price {r.get("price_change_pct",0):.2f}%')
except Exception as e:
    traceback.print_exc()

print("\nDone.")
