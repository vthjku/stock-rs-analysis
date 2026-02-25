
import database as db
import sqlite3

def fix_bse():
    print("Fixing BSE data for 2026-02-16...")
    with db.get_db() as conn:
        # Check count first
        cursor = conn.execute("SELECT count(*) FROM stock_data sd JOIN stocks s ON sd.symbol = s.symbol WHERE sd.date = '2026-02-16' AND s.market = 'BSE'")
        count = cursor.fetchone()[0]
        print(f"Found {count} BSE records for 2026-02-16.")
        
        if count > 0:
            print("Deleting...")
            # SQLite doesn't support JOIN in DELETE directly in all versions, 
            # so we use subquery
            conn.execute("DELETE FROM stock_data WHERE date = '2026-02-16' AND symbol IN (SELECT symbol FROM stocks WHERE market = 'BSE')")
            print("Deletion complete.")
            
            # Verify
            cursor = conn.execute("SELECT count(*) FROM stock_data sd JOIN stocks s ON sd.symbol = s.symbol WHERE sd.date = '2026-02-16' AND s.market = 'BSE'")
            new_count = cursor.fetchone()[0]
            print(f"Remaining records: {new_count}")
        else:
            print("Nothing to delete.")

if __name__ == "__main__":
    fix_bse()
