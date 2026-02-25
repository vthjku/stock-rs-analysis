
import database as db
import sqlite3

def check_bse_anomalies():
    print("Checking BSE anomalies for 2026-02-16...")
    with db.get_db() as conn:
        # Get all BSE stock data for that date
        rows = conn.execute('''
            SELECT sd.symbol, sd.close, sd.date
            FROM stock_data sd
            JOIN stocks s ON sd.symbol = s.symbol
            WHERE s.market = 'BSE' AND sd.date >= '2026-02-10'
            ORDER BY sd.symbol, sd.date
        ''').fetchall()
        
        data_by_sym = {}
        for r in rows:
            sym = r['symbol']
            if sym not in data_by_sym: data_by_sym[sym] = []
            data_by_sym[sym].append(r)
            
        anomalies = []
        for sym, records in data_by_sym.items():
            # Find record for Feb 16
            rec_16 = next((r for r in records if r['date'] == '2026-02-16'), None)
            if not rec_16: continue
            
            # Find prev record
            prev_recs = [r for r in records if r['date'] < '2026-02-16']
            if not prev_recs: continue
            rec_prev = prev_recs[-1]
            
            p16 = rec_16['close']
            pprev = rec_prev['close']
            
            if pprev == 0: continue
            
            change = (p16 - pprev) / pprev
            if abs(change) > 0.5: # 50% jump/drop
                 anomalies.append((sym, rec_prev['date'], pprev, rec_16['date'], p16, change))

        print(f"Found {len(anomalies)} anomalies:")
        for a in anomalies[:20]:
            print(f"{a[0]}: {a[1]}={a[2]} -> {a[3]}={a[4]} ({a[5]:.1%})")
            
        print("-" * 30)
        print("Checking 532290.BO specifically:")
        rows = conn.execute("SELECT * FROM stock_data WHERE symbol = '532290.BO' ORDER BY date DESC LIMIT 5").fetchall()
        for r in rows:
            print(dict(r))

if __name__ == "__main__":
    check_bse_anomalies()
