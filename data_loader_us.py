"""
Data loader for US Stock RS Analysis.
Fetches NASDAQ-listed stock data via yfinance and calculates RS Line metrics
against the S&P 500 index (^GSPC).
"""

import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

MAX_WORKERS = 1

import database as db

# Configuration
HIGH_PERIOD = 250
BASE_SYMBOL = '^GSPC'
DATA_DAYS = 3000

# Global loading state (separate from NSE loader)
us_loading_state = {
    'is_loading': False,
    'total': 0,
    'completed': 0,
    'current_symbol': '',
    'errors': [],
    'lock': threading.Lock()
}


def get_loading_state():
    """Return a snapshot of the current US loading state."""
    with us_loading_state['lock']:
        return {
            'is_loading': us_loading_state['is_loading'],
            'total': us_loading_state['total'],
            'completed': us_loading_state['completed'],
            'current_symbol': us_loading_state['current_symbol'],
            'errors': list(us_loading_state['errors'][-20:])
        }


def tickers_nasdaq():
    """Fetch NASDAQ-listed ticker symbols using yahoo_fin."""
    try:
        from yahoo_fin import stock_info as si
        symbols = si.tickers_nasdaq()
        print(f"Fetched {len(symbols)} NASDAQ tickers")
        return [(s, None) for s in symbols]
    except Exception as e:
        print(f"Error fetching NASDAQ tickers: {e}")
        return None


def load_base_symbol():
    """Download S&P 500 index data."""
    end_date = datetime.now(IST).date()
    start_date = end_date - timedelta(days=DATA_DAYS)
    base_data = yf.download(BASE_SYMBOL, start=start_date, end=end_date, progress=False)
    return base_data


def _extract_row_values(row):
    """Extract OHLCV values from a DataFrame row, handling multi-level columns."""
    try:
        open_val = float(row['Open'].iloc[0]) if hasattr(row['Open'], 'iloc') else float(row['Open'])
        high_val = float(row['High'].iloc[0]) if hasattr(row['High'], 'iloc') else float(row['High'])
        low_val = float(row['Low'].iloc[0]) if hasattr(row['Low'], 'iloc') else float(row['Low'])
        close_val = float(row['Close'].iloc[0]) if hasattr(row['Close'], 'iloc') else float(row['Close'])
        vol_val = int(row['Volume'].iloc[0]) if hasattr(row['Volume'], 'iloc') else int(row['Volume'])
    except (KeyError, IndexError):
        open_val = float(row.get('Open', 0))
        high_val = float(row.get('High', 0))
        low_val = float(row.get('Low', 0))
        close_val = float(row.get('Close', 0))
        vol_val = int(row.get('Volume', 0))

    # Handle NaN
    if np.isnan(open_val): open_val = 0.0
    if np.isnan(high_val): high_val = 0.0
    if np.isnan(low_val): low_val = 0.0
    if np.isnan(close_val): close_val = 0.0

    return open_val, high_val, low_val, close_val, vol_val


def process_stock(symbol, base_data, name=None):
    """
    Download and process a single US stock.
    Calculates RS Line, RS New High, Price New High, RS New Low.
    Stores results in the database with market='US'.
    """
    end_date = datetime.now(IST).date()
    start_date = end_date - timedelta(days=DATA_DAYS)

    try:
        stock_data = yf.download(symbol, start=start_date, end=end_date, progress=False)

        if stock_data.empty:
            return False, f"{symbol}: No data returned"

        stock_close = stock_data[['Close']].round(2).ffill().squeeze()
        base_symbol_close = base_data['Close'].reindex(stock_close.index, method='ffill').squeeze().round(2)

        rs_line = (stock_close / base_symbol_close * 1000 * 7).round(2)

        rolling_max_rs = rs_line.rolling(window=HIGH_PERIOD, min_periods=1).max()
        rolling_min_rs = rs_line.rolling(window=HIGH_PERIOD, min_periods=1).min()
        rolling_max_high = stock_data['High'].rolling(window=HIGH_PERIOD, min_periods=1).max()

        rs_new_high = (rs_line > rolling_max_rs.shift(1)).astype(int)
        price_new_high = (stock_data['High'].squeeze() > rolling_max_high.shift(1).squeeze()).astype(int)
        rs_new_low = (rs_line < rolling_min_rs.shift(1)).astype(int)

        db.upsert_stock(symbol, name, market='US')

        rows = []
        for i, (idx, row) in enumerate(stock_data.iterrows()):
            date_str = idx.strftime('%Y-%m-%d') if hasattr(idx, 'strftime') else str(idx)
            open_val, high_val, low_val, close_val, vol_val = _extract_row_values(row)

            rs_val = float(rs_line.iloc[i]) if i < len(rs_line) else 0.0
            rsh = int(rs_new_high.iloc[i]) if i < len(rs_new_high) else 0
            pnh = int(price_new_high.iloc[i]) if i < len(price_new_high) else 0
            rsl = int(rs_new_low.iloc[i]) if i < len(rs_new_low) else 0
            if np.isnan(rs_val): rs_val = 0.0

            rows.append((
                symbol, date_str,
                round(open_val, 2), round(high_val, 2), round(low_val, 2), round(close_val, 2),
                vol_val, round(rs_val, 2), rsh, pnh, rsl
            ))

        db.upsert_stock_data_batch(rows)
        db.update_stock_timestamp(symbol, datetime.now(IST).isoformat())

        return True, f"{symbol}: {len(rows)} rows loaded"

    except Exception as e:
        return False, f"{symbol}: {str(e)}"


def process_stock_incremental(symbol, base_data, last_date_str):
    """Incrementally update a single US stock (only missing days)."""
    end_date = datetime.now(IST).date()
    last_date = datetime.strptime(last_date_str, '%Y-%m-%d').date()
    fetch_start = last_date + timedelta(days=1)

    if fetch_start >= end_date:
        return True, f"{symbol}: Already up to date"

    try:
        history_start = fetch_start - timedelta(days=HIGH_PERIOD + 50)
        stock_data = yf.download(symbol, start=history_start, end=end_date, progress=False)

        if stock_data.empty:
            return True, f"{symbol}: No new data"

        stock_close = stock_data[['Close']].round(2).ffill().squeeze()
        base_symbol_close = base_data['Close'].reindex(stock_close.index, method='ffill').squeeze().round(2)

        rs_line = (stock_close / base_symbol_close * 1000 * 7).round(2)

        rolling_max_rs = rs_line.rolling(window=HIGH_PERIOD, min_periods=1).max()
        rolling_min_rs = rs_line.rolling(window=HIGH_PERIOD, min_periods=1).min()
        rolling_max_high = stock_data['High'].rolling(window=HIGH_PERIOD, min_periods=1).max()

        rs_new_high = (rs_line > rolling_max_rs.shift(1)).astype(int)
        price_new_high = (stock_data['High'].squeeze() > rolling_max_high.shift(1).squeeze()).astype(int)
        rs_new_low = (rs_line < rolling_min_rs.shift(1)).astype(int)

        rows = []
        new_count = 0
        for i, (idx, row) in enumerate(stock_data.iterrows()):
            date_str = idx.strftime('%Y-%m-%d') if hasattr(idx, 'strftime') else str(idx)
            if date_str <= last_date_str:
                continue

            open_val, high_val, low_val, close_val, vol_val = _extract_row_values(row)

            rs_val = float(rs_line.iloc[i]) if i < len(rs_line) else 0.0
            rsh = int(rs_new_high.iloc[i]) if i < len(rs_new_high) else 0
            pnh = int(price_new_high.iloc[i]) if i < len(price_new_high) else 0
            rsl = int(rs_new_low.iloc[i]) if i < len(rs_new_low) else 0
            if np.isnan(rs_val): rs_val = 0.0

            rows.append((
                symbol, date_str,
                round(open_val, 2), round(high_val, 2), round(low_val, 2), round(close_val, 2),
                vol_val, round(rs_val, 2), rsh, pnh, rsl
            ))
            new_count += 1

        if rows:
            db.upsert_stock_data_batch(rows)
            db.update_stock_timestamp(symbol, datetime.now(IST).isoformat())

        return True, f"{symbol}: {new_count} new rows added"

    except Exception as e:
        return False, f"{symbol}: {str(e)}"


def load_all_stocks(symbols_list=None, max_stocks=None):
    """Load data for all (or specified) US stocks. Runs in background thread."""
    with us_loading_state['lock']:
        if us_loading_state['is_loading']:
            return False, "Loading already in progress"
        us_loading_state['is_loading'] = True
        us_loading_state['completed'] = 0
        us_loading_state['errors'] = []

    def _worker():
        try:
            if symbols_list:
                tickers = symbols_list
            else:
                nasdaq = tickers_nasdaq()
                if nasdaq is None:
                    with us_loading_state['lock']:
                        us_loading_state['is_loading'] = False
                        us_loading_state['errors'].append("Failed to fetch NASDAQ tickers")
                    return
                tickers = nasdaq

            if max_stocks:
                tickers = tickers[:max_stocks]

            # Skip stocks already in the database
            existing = {s['symbol'] for s in db.get_all_symbols(market='US')}
            tickers = [t for t in tickers if (t[0] if isinstance(t, tuple) else t) not in existing]

            if not tickers:
                with us_loading_state['lock']:
                    us_loading_state['is_loading'] = False
                print("All US stocks already downloaded. Use 'Update Data' to refresh.")
                return

            with us_loading_state['lock']:
                us_loading_state['total'] = len(tickers)

            print("Downloading S&P 500 base index data...")
            base_data = load_base_symbol()

            def _process_item(item):
                if isinstance(item, tuple):
                    symbol, name = item
                else:
                    symbol, name = item, None
                with us_loading_state['lock']:
                    us_loading_state['current_symbol'] = symbol
                print(f"Processing US: {symbol}...")
                success, msg = process_stock(symbol, base_data, name)
                with us_loading_state['lock']:
                    us_loading_state['completed'] += 1
                    if not success:
                        us_loading_state['errors'].append(msg)
                print(msg)

            with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
                executor.map(_process_item, tickers)

        except Exception as e:
            with us_loading_state['lock']:
                us_loading_state['errors'].append(f"Fatal: {str(e)}")
            print(f"Fatal error: {e}")
        finally:
            with us_loading_state['lock']:
                us_loading_state['is_loading'] = False
                us_loading_state['current_symbol'] = ''

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()
    return True, "US loading started"


def update_all_stocks():
    """Incrementally update all US stocks. Runs in background thread."""
    with us_loading_state['lock']:
        if us_loading_state['is_loading']:
            return False, "Loading already in progress"
        us_loading_state['is_loading'] = True
        us_loading_state['completed'] = 0
        us_loading_state['errors'] = []

    def _worker():
        try:
            last_dates = db.get_all_last_dates(market='US')

            if not last_dates:
                with us_loading_state['lock']:
                    us_loading_state['is_loading'] = False
                    us_loading_state['errors'].append("No US stocks in database. Use 'Load Data' first.")
                return

            symbols = list(last_dates.keys())

            with us_loading_state['lock']:
                us_loading_state['total'] = len(symbols)

            print("Downloading S&P 500 base data for update...")
            base_data = load_base_symbol()

            def _update_item(symbol):
                with us_loading_state['lock']:
                    us_loading_state['current_symbol'] = symbol
                last_date = last_dates[symbol]
                if not last_date:
                    print(f"Full load for US: {symbol}...")
                    success, msg = process_stock(symbol, base_data)
                else:
                    print(f"Updating US: {symbol} from {last_date}...")
                    success, msg = process_stock_incremental(symbol, base_data, last_date)
                with us_loading_state['lock']:
                    us_loading_state['completed'] += 1
                    if not success:
                        us_loading_state['errors'].append(msg)
                print(msg)

            with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
                executor.map(_update_item, symbols)

        except Exception as e:
            with us_loading_state['lock']:
                us_loading_state['errors'].append(f"Fatal: {str(e)}")
            print(f"Fatal error: {e}")
        finally:
            with us_loading_state['lock']:
                us_loading_state['is_loading'] = False
                us_loading_state['current_symbol'] = ''

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()
    return True, "US update started"
