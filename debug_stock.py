
import database as db
import sqlite3

def check(sym):
    print(f"\n--- Checking {sym} ---")
    with db.get_db() as conn:
        row = conn.execute("SELECT * FROM stocks WHERE symbol = ?", (sym,)).fetchone()
        if row:
            print(f"STOCKS TABLE: {dict(row)}")
        else:
            print("STOCKS TABLE: Not found")
            return

        data = conn.execute("SELECT * FROM stock_data WHERE symbol = ? ORDER BY date DESC LIMIT 5", (sym,)).fetchall()
        print("LATEST DATA:")
        for d in data:
            d = dict(d)
            print(f"Date: {d['date']}, Close: {d['close']}, RS: {d['rs_line']}, Vol: {d['volume']}")

if __name__ == "__main__":
    check("BLBLIMITED.NS")
    check("532290.BO")
