"""
Database layer for Stock RS Analysis.
Uses SQLite to store stock metadata and daily OHLCV + RS data.
Supports multiple markets (IN for NSE, US for S&P 500).
"""

import sqlite3
import os
from contextlib import contextmanager

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'stock_rs.db')


@contextmanager
def get_db():
    """Context manager for database connections."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """Create tables if they don't exist, and run migrations."""
    with get_db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS stocks (
                symbol TEXT PRIMARY KEY,
                name TEXT,
                last_updated TEXT,
                market TEXT DEFAULT 'IN'
            );

            CREATE TABLE IF NOT EXISTS stock_data (
                symbol TEXT NOT NULL,
                date TEXT NOT NULL,
                open REAL,
                high REAL,
                low REAL,
                close REAL,
                volume INTEGER,
                rs_line REAL,
                rs_new_high INTEGER DEFAULT 0,
                price_new_high INTEGER DEFAULT 0,
                rs_new_low INTEGER DEFAULT 0,
                PRIMARY KEY (symbol, date),
                FOREIGN KEY (symbol) REFERENCES stocks(symbol)
            );

            CREATE INDEX IF NOT EXISTS idx_stock_data_date ON stock_data(date);
            CREATE INDEX IF NOT EXISTS idx_stock_data_rs_new_high ON stock_data(rs_new_high);
            CREATE INDEX IF NOT EXISTS idx_stock_data_rs_new_low ON stock_data(rs_new_low);
            CREATE INDEX IF NOT EXISTS idx_stock_data_price_new_high ON stock_data(price_new_high);
        """)

        # Migration: add market column if missing (for existing databases)
        cols = [r['name'] for r in conn.execute("PRAGMA table_info(stocks)").fetchall()]
        if 'market' not in cols:
            conn.execute("ALTER TABLE stocks ADD COLUMN market TEXT DEFAULT 'IN'")

        # Create index for market filtering
        conn.execute("CREATE INDEX IF NOT EXISTS idx_stocks_market ON stocks(market)")


def upsert_stock(symbol, name=None, market='IN'):
    """Insert or update a stock record."""
    with get_db() as conn:
        conn.execute(
            """INSERT INTO stocks (symbol, name, market) VALUES (?, ?, ?)
               ON CONFLICT(symbol) DO UPDATE SET
                   name=COALESCE(excluded.name, stocks.name),
                   market=excluded.market""",
            (symbol, name, market)
        )


def update_stock_timestamp(symbol, timestamp):
    """Update the last_updated timestamp for a stock."""
    with get_db() as conn:
        conn.execute(
            "UPDATE stocks SET last_updated = ? WHERE symbol = ?",
            (timestamp, symbol)
        )


def upsert_stock_data_batch(rows):
    """
    Batch insert/update stock data rows.
    Each row: (symbol, date, open, high, low, close, volume, rs_line, rs_new_high, price_new_high, rs_new_low)
    """
    with get_db() as conn:
        conn.executemany(
            """INSERT INTO stock_data
               (symbol, date, open, high, low, close, volume, rs_line, rs_new_high, price_new_high, rs_new_low)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(symbol, date) DO UPDATE SET
                   open=excluded.open,
                   high=excluded.high,
                   low=excluded.low,
                   close=excluded.close,
                   volume=excluded.volume,
                   rs_line=excluded.rs_line,
                   rs_new_high=excluded.rs_new_high,
                   price_new_high=excluded.price_new_high,
                   rs_new_low=excluded.rs_new_low
            """,
            rows
        )


def get_all_symbols(market=None):
    """Return all stock symbols, optionally filtered by market."""
    with get_db() as conn:
        if market:
            rows = conn.execute(
                "SELECT symbol, name, last_updated FROM stocks WHERE market = ? ORDER BY symbol",
                (market,)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT symbol, name, last_updated FROM stocks ORDER BY symbol"
            ).fetchall()
        return [dict(r) for r in rows]


def get_stock_data(symbol, start_date=None, end_date=None):
    """Return stock data for a given symbol within optional date range."""
    query = "SELECT * FROM stock_data WHERE symbol = ?"
    params = [symbol]

    if start_date:
        query += " AND date >= ?"
        params.append(start_date)
    if end_date:
        query += " AND date <= ?"
        params.append(end_date)

    query += " ORDER BY date"

    with get_db() as conn:
        rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]


def get_screener_results(signal_type='rs_high', days=5, market=None):
    """
    Return stocks matching a screener filter.
    signal_type: 'rs_high', 'rs_low', 'price_high'
    days: number of recent trading days to look back
    market: 'IN' or 'US' (optional filter)
    """
    column_map = {
        'rs_high': 'rs_new_high',
        'rs_low': 'rs_new_low',
        'price_high': 'price_new_high'
    }

    col = column_map.get(signal_type, 'rs_new_high')

    with get_db() as conn:
        # Get the last N distinct dates (optionally filtered by market)
        if market:
            dates = conn.execute(
                """SELECT DISTINCT sd.date FROM stock_data sd
                   JOIN stocks s ON sd.symbol = s.symbol
                   WHERE s.market = ?
                   ORDER BY sd.date DESC LIMIT ?""",
                (market, days)
            ).fetchall()
        else:
            dates = conn.execute(
                "SELECT DISTINCT date FROM stock_data ORDER BY date DESC LIMIT ?",
                (days,)
            ).fetchall()

        if not dates:
            return []

        cutoff_date = dates[-1]['date']

        market_clause = "AND s.market = ?" if market else ""
        params = [cutoff_date]
        if market:
            params.append(market)

        rows = conn.execute(
            f"""SELECT sd.symbol, s.name, sd.date, sd.close, sd.rs_line,
                       sd.rs_new_high, sd.price_new_high, sd.rs_new_low,
                       COALESCE(counts.rs_high_count, 0) as rs_high_count
                FROM stock_data sd
                JOIN stocks s ON sd.symbol = s.symbol
                LEFT JOIN (
                    SELECT sd2.symbol, SUM(sd2.rs_new_high) as rs_high_count
                    FROM stock_data sd2
                    JOIN stocks s2 ON sd2.symbol = s2.symbol
                    WHERE sd2.date >= ? {'AND s2.market = ?' if market else ''}
                    GROUP BY sd2.symbol
                ) counts ON sd.symbol = counts.symbol
                WHERE sd.date >= ? {market_clause} AND sd.{col} = 1
                ORDER BY sd.date DESC, sd.symbol""",
            ([cutoff_date, market] if market else [cutoff_date]) + params
        ).fetchall()

        return [dict(r) for r in rows]


def get_stock_count(market=None):
    """Return the number of stocks in the database."""
    with get_db() as conn:
        if market:
            row = conn.execute(
                "SELECT COUNT(*) as cnt FROM stocks WHERE market = ?", (market,)
            ).fetchone()
        else:
            row = conn.execute("SELECT COUNT(*) as cnt FROM stocks").fetchone()
        return row['cnt']


def get_data_date_range(market=None):
    """Return the min and max dates in the stock_data table."""
    with get_db() as conn:
        if market:
            row = conn.execute(
                """SELECT MIN(sd.date) as min_date, MAX(sd.date) as max_date
                   FROM stock_data sd
                   JOIN stocks s ON sd.symbol = s.symbol
                   WHERE s.market = ?""",
                (market,)
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT MIN(date) as min_date, MAX(date) as max_date FROM stock_data"
            ).fetchone()
        return dict(row) if row else {'min_date': None, 'max_date': None}


def get_last_date_for_symbol(symbol):
    """Return the last date for which we have data for a given symbol."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT MAX(date) as last_date FROM stock_data WHERE symbol = ?",
            (symbol,)
        ).fetchone()
        return row['last_date'] if row else None


def get_all_last_dates(market=None):
    """Return a dict of symbol -> last_date for all stocks."""
    with get_db() as conn:
        if market:
            rows = conn.execute(
                """SELECT sd.symbol, MAX(sd.date) as last_date
                   FROM stock_data sd
                   JOIN stocks s ON sd.symbol = s.symbol
                   WHERE s.market = ?
                   GROUP BY sd.symbol""",
                (market,)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT symbol, MAX(date) as last_date FROM stock_data GROUP BY symbol"
            ).fetchall()
        return {r['symbol']: r['last_date'] for r in rows}
