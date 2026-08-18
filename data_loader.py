"""
Data loader for Stock RS Analysis.
Fetches NSE stock data via yfinance and calculates RS Line metrics.
Adapted from user's original script.
"""

import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
import requests
import io
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

MAX_WORKERS = 1

import database as db

# Configuration
HIGH_PERIOD = 250
BASE_SYMBOL = '^NSEI'
DATA_DAYS = 3000

# Global loading state
loading_state = {
    'is_loading': False,
    'total': 0,
    'completed': 0,
    'current_symbol': '',
    'errors': [],
    'lock': threading.Lock()
}


def get_loading_state():
    """Return a snapshot of the current loading state."""
    with loading_state['lock']:
        return {
            'is_loading': loading_state['is_loading'],
            'total': loading_state['total'],
            'completed': loading_state['completed'],
            'current_symbol': loading_state['current_symbol'],
            'errors': list(loading_state['errors'][-20:])  # last 20 errors
        }


def tickers_nse():
    """Fetch all NSE equity ticker symbols."""
    base_url = 'https://www.nseindia.com'
    session = requests.Session()
    headers = {
        'user-agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                       'AppleWebKit/537.36 (KHTML, like Gecko) '
                       'Chrome/80.0.3987.149 Safari/537.36'),
        'accept-language': 'en,gu;q=0.9,hi;q=0.8',
        'accept-encoding': 'gzip, deflate, br'
    }

    try:
        r = session.get(base_url, headers=headers, timeout=10)
        cookies = dict(r.cookies)
        csv_url = 'https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv'
        response = session.get(csv_url, headers=headers, cookies=cookies, timeout=10)
        content = response.content
        df = pd.read_csv(io.StringIO(content.decode('utf-8')))
        tickers = df.iloc[:, 0]
        names = df.iloc[:, 1] if df.shape[1] > 1 else tickers
        return list(zip(tickers.apply(lambda x: x.strip() + '.NS'), names))
    except Exception as e:
        print(f"Error fetching ticker symbols: {e}")
        return None


def load_base_symbol():
    """Download NIFTY 50 base symbol data."""
    end_date = datetime.now(IST).date()
    start_date = end_date - timedelta(days=DATA_DAYS)
    base_data = yf.download(BASE_SYMBOL, start=start_date, end=end_date, progress=False)
    return base_data


def process_stock(symbol, base_data, name=None):
    """
    Download and process a single stock.
    Calculates RS Line, RS New High, Price New High, RS New Low.
    Stores results in the database.
    """
    end_date = datetime.now(IST).date()
    start_date = end_date - timedelta(days=DATA_DAYS)

    try:
        stock_data = yf.download(symbol, start=start_date, end=end_date, progress=False)

        if stock_data.empty:
            return False, f"{symbol}: No data returned"

        # Extract Close prices as Series
        stock_close = stock_data[['Close']].round(2).ffill().squeeze()

        # Align base symbol close prices
        base_symbol_close = base_data['Close'].reindex(stock_close.index, method='ffill').squeeze().round(2)

        # Calculate RS Line
        rs_line = (stock_close / base_symbol_close * 1000 * 7).round(2)

        # Rolling calculations
        rolling_max_rs = rs_line.rolling(window=HIGH_PERIOD, min_periods=1).max()
        rolling_min_rs = rs_line.rolling(window=HIGH_PERIOD, min_periods=1).min()
        rolling_max_high = stock_data['High'].rolling(window=HIGH_PERIOD, min_periods=1).max()

        # Calculate flags
        rs_new_high = (rs_line > rolling_max_rs.shift(1)).astype(int)
        price_new_high = (stock_data['High'].squeeze() > rolling_max_high.shift(1).squeeze()).astype(int)
        rs_new_low = (rs_line < rolling_min_rs.shift(1)).astype(int)

        # Upsert stock record
        db.upsert_stock(symbol, name, market='IN')

        # Prepare batch data
        rows = []
        for i, (idx, row) in enumerate(stock_data.iterrows()):
            date_str = idx.strftime('%Y-%m-%d') if hasattr(idx, 'strftime') else str(idx)

            # Handle both single-level and multi-level columns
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

            rs_val = float(rs_line.iloc[i]) if i < len(rs_line) else 0.0
            rsh = int(rs_new_high.iloc[i]) if i < len(rs_new_high) else 0
            pnh = int(price_new_high.iloc[i]) if i < len(price_new_high) else 0
            rsl = int(rs_new_low.iloc[i]) if i < len(rs_new_low) else 0

            # Handle NaN values
            if np.isnan(open_val): open_val = 0.0
            if np.isnan(high_val): high_val = 0.0
            if np.isnan(low_val): low_val = 0.0
            if np.isnan(close_val): close_val = 0.0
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


def load_all_stocks(symbols_list=None, max_stocks=None):
    """
    Load data for all (or specified) stocks.
    Runs in a background thread.
    """
    with loading_state['lock']:
        if loading_state['is_loading']:
            return False, "Loading already in progress"
        loading_state['is_loading'] = True
        loading_state['completed'] = 0
        loading_state['errors'] = []

    def _worker():
        try:
            # Fetch ticker list if not provided
            if symbols_list:
                tickers = symbols_list
            else:
                nse_tickers = tickers_nse()
                if nse_tickers is None:
                    with loading_state['lock']:
                        loading_state['is_loading'] = False
                        loading_state['errors'].append("Failed to fetch NSE tickers")
                    return
                tickers = nse_tickers

            if max_stocks:
                tickers = tickers[:max_stocks]

            # Skip stocks already in the database
            existing = {s['symbol'] for s in db.get_all_symbols(market='IN')}
            tickers = [t for t in tickers if (t[0] if isinstance(t, tuple) else t) not in existing]

            if not tickers:
                with loading_state['lock']:
                    loading_state['is_loading'] = False
                print("All stocks already downloaded. Use 'Update Data' to refresh.")
                return

            with loading_state['lock']:
                loading_state['total'] = len(tickers)

            # Load base symbol
            print("Downloading NIFTY 50 base data...")
            base_data = load_base_symbol()

            def _process_item(item):
                if isinstance(item, tuple):
                    symbol, name = item
                else:
                    symbol, name = item, None
                with loading_state['lock']:
                    loading_state['current_symbol'] = symbol
                print(f"Processing {symbol}...")
                success, msg = process_stock(symbol, base_data, name)
                with loading_state['lock']:
                    loading_state['completed'] += 1
                    if not success:
                        loading_state['errors'].append(msg)
                print(msg)

            with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
                executor.map(_process_item, tickers)

        except Exception as e:
            with loading_state['lock']:
                loading_state['errors'].append(f"Fatal: {str(e)}")
            print(f"Fatal error: {e}")
        finally:
            with loading_state['lock']:
                loading_state['is_loading'] = False
                loading_state['current_symbol'] = ''

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()
    return True, "Loading started"


def process_stock_incremental(symbol, base_data, last_date_str):
    """
    Incrementally update a single stock.
    Only fetches data from last_date onwards, but still uses full history
    for RS rolling calculations.
    """
    now_ist = datetime.now(IST)
    end_date = now_ist.date()
    # After 3:30 PM IST (market close), include today's data
    # yfinance 'end' is exclusive, so we add 1 day to include today
    if now_ist.hour > 15 or (now_ist.hour == 15 and now_ist.minute >= 30):
        end_date = end_date + timedelta(days=1)

    # Parse last_date and fetch from the day after
    from datetime import date as date_type
    last_date = datetime.strptime(last_date_str, '%Y-%m-%d').date()
    fetch_start = last_date + timedelta(days=1)

    if fetch_start >= end_date:
        return True, f"{symbol}: Already up to date"

    try:
        # We need enough history for rolling calculations (HIGH_PERIOD days before fetch_start)
        history_start = fetch_start - timedelta(days=HIGH_PERIOD + 50)  # extra buffer
        stock_data = yf.download(symbol, start=history_start, end=end_date, progress=False)

        if stock_data.empty:
            return True, f"{symbol}: No new data"

        # Extract Close prices as Series
        stock_close = stock_data[['Close']].round(2).ffill().squeeze()

        # Align base symbol close prices
        base_symbol_close = base_data['Close'].reindex(stock_close.index, method='ffill').squeeze().round(2)

        # Calculate RS Line on full fetched range
        rs_line = (stock_close / base_symbol_close * 1000 * 7).round(2)

        # Rolling calculations on full range
        rolling_max_rs = rs_line.rolling(window=HIGH_PERIOD, min_periods=1).max()
        rolling_min_rs = rs_line.rolling(window=HIGH_PERIOD, min_periods=1).min()
        rolling_max_high = stock_data['High'].rolling(window=HIGH_PERIOD, min_periods=1).max()

        # Calculate flags
        rs_new_high = (rs_line > rolling_max_rs.shift(1)).astype(int)
        price_new_high = (stock_data['High'].squeeze() > rolling_max_high.shift(1).squeeze()).astype(int)
        rs_new_low = (rs_line < rolling_min_rs.shift(1)).astype(int)

        # Only store rows AFTER last_date (new data only)
        rows = []
        new_count = 0
        for i, (idx, row) in enumerate(stock_data.iterrows()):
            date_str = idx.strftime('%Y-%m-%d') if hasattr(idx, 'strftime') else str(idx)

            # Skip rows we already have
            if date_str <= last_date_str:
                continue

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

            rs_val = float(rs_line.iloc[i]) if i < len(rs_line) else 0.0
            rsh = int(rs_new_high.iloc[i]) if i < len(rs_new_high) else 0
            pnh = int(price_new_high.iloc[i]) if i < len(price_new_high) else 0
            rsl = int(rs_new_low.iloc[i]) if i < len(rs_new_low) else 0

            if np.isnan(open_val): open_val = 0.0
            if np.isnan(high_val): high_val = 0.0
            if np.isnan(low_val): low_val = 0.0
            if np.isnan(close_val): close_val = 0.0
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


def update_all_stocks():
    """
    Incrementally update all stocks in the database.
    Only fetches data for days not yet stored. Runs in a background thread.
    """
    with loading_state['lock']:
        if loading_state['is_loading']:
            return False, "Loading already in progress"
        loading_state['is_loading'] = True
        loading_state['completed'] = 0
        loading_state['errors'] = []

    def _worker():
        try:
            # Get all NSE symbols and their last dates
            last_dates = db.get_all_last_dates(market='IN')

            if not last_dates:
                with loading_state['lock']:
                    loading_state['is_loading'] = False
                    loading_state['errors'].append("No stocks in database. Use 'Load Data' first.")
                return

            symbols = list(last_dates.keys())

            with loading_state['lock']:
                loading_state['total'] = len(symbols)

            # Load base symbol
            print("Downloading NIFTY 50 base data for update...")
            base_data = load_base_symbol()

            def _update_item(symbol):
                with loading_state['lock']:
                    loading_state['current_symbol'] = symbol
                last_date = last_dates[symbol]
                if not last_date:
                    print(f"Full load for {symbol} (no existing data)...")
                    success, msg = process_stock(symbol, base_data)
                else:
                    print(f"Updating {symbol} from {last_date}...")
                    success, msg = process_stock_incremental(symbol, base_data, last_date)
                with loading_state['lock']:
                    loading_state['completed'] += 1
                    if not success:
                        loading_state['errors'].append(msg)
                print(msg)

            with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
                executor.map(_update_item, symbols)

        except Exception as e:
            with loading_state['lock']:
                loading_state['errors'].append(f"Fatal: {str(e)}")
            print(f"Fatal error: {e}")
        finally:
            with loading_state['lock']:
                loading_state['is_loading'] = False
                loading_state['current_symbol'] = ''

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()
    return True, "Update started"

