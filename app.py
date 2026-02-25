"""
Flask application for Stock RS Analysis.
Serves API endpoints and static frontend for both NSE and US markets.
"""

from flask import Flask, jsonify, request, send_from_directory
import os

import database as db
import data_loader
import data_loader_us
import data_loader_bse

app = Flask(__name__, static_folder='static', static_url_path='')


# ===== Page Routes =====

@app.route('/')
def index():
    return send_from_directory('static', 'index.html')


@app.route('/us')
def us_index():
    return send_from_directory('static', 'us.html')


@app.route('/bse')
def bse_index():
    return send_from_directory('static', 'bse.html')


# ===== NSE (India) API =====

@app.route('/api/symbols')
def api_symbols():
    """List all loaded NSE stock symbols."""
    symbols = db.get_all_symbols(market='IN')
    return jsonify(symbols)


@app.route('/api/stock/<symbol>')
def api_stock(symbol):
    """Get stock data for a specific symbol (shared across markets)."""
    start_date = request.args.get('start')
    end_date = request.args.get('end')
    data = db.get_stock_data(symbol, start_date, end_date)
    return jsonify(data)


@app.route('/api/screener')
def api_screener():
    signal_type = request.args.get('type', None)
    days = request.args.get('days', 5, type=int)
    vol_change = request.args.get('vol_change', None, type=float)
    price_change = request.args.get('price_change', None, type=float)
    interval = request.args.get('interval', None, type=int)
    results = db.get_screener_results(signal_type, days, market='IN', min_vol_change=vol_change, min_price_change=price_change, min_interval=interval)
    return jsonify(results)


@app.route('/api/stats')
def api_stats():
    count = db.get_stock_count(market='IN')
    date_range = db.get_data_date_range(market='IN')
    return jsonify({'stock_count': count, 'date_range': date_range})


@app.route('/api/signal-counts')
def api_signal_counts():
    days = request.args.get('days', 90, type=int)
    results = db.get_signal_counts(market='IN', days=days)
    return jsonify(results)


@app.route('/api/load', methods=['POST'])
def api_load():
    body = request.get_json(silent=True) or {}
    max_stocks = body.get('max_stocks')
    symbols = body.get('symbols')
    if symbols:
        symbol_list = [(s, None) for s in symbols]
        success, msg = data_loader.load_all_stocks(symbols_list=symbol_list)
    else:
        success, msg = data_loader.load_all_stocks(max_stocks=max_stocks)
    return jsonify({'success': success, 'message': msg})


@app.route('/api/loading-status')
def api_loading_status():
    state = data_loader.get_loading_state()
    return jsonify(state)


@app.route('/api/update', methods=['POST'])
def api_update():
    success, msg = data_loader.update_all_stocks()
    return jsonify({'success': success, 'message': msg})


# ===== US Market API =====

@app.route('/api/us/symbols')
def api_us_symbols():
    """List all loaded US stock symbols."""
    symbols = db.get_all_symbols(market='US')
    return jsonify(symbols)


@app.route('/api/us/screener')
def api_us_screener():
    signal_type = request.args.get('type', None)
    days = request.args.get('days', 5, type=int)
    vol_change = request.args.get('vol_change', None, type=float)
    price_change = request.args.get('price_change', None, type=float)
    interval = request.args.get('interval', None, type=int)
    results = db.get_screener_results(signal_type, days, market='US', min_vol_change=vol_change, min_price_change=price_change, min_interval=interval)
    return jsonify(results)


@app.route('/api/us/stats')
def api_us_stats():
    count = db.get_stock_count(market='US')
    date_range = db.get_data_date_range(market='US')
    return jsonify({'stock_count': count, 'date_range': date_range})


@app.route('/api/us/signal-counts')
def api_us_signal_counts():
    days = request.args.get('days', 90, type=int)
    results = db.get_signal_counts(market='US', days=days)
    return jsonify(results)


@app.route('/api/us/load', methods=['POST'])
def api_us_load():
    body = request.get_json(silent=True) or {}
    max_stocks = body.get('max_stocks')
    symbols = body.get('symbols')
    if symbols:
        symbol_list = [(s, None) for s in symbols]
        success, msg = data_loader_us.load_all_stocks(symbols_list=symbol_list)
    else:
        success, msg = data_loader_us.load_all_stocks(max_stocks=max_stocks)
    return jsonify({'success': success, 'message': msg})


@app.route('/api/us/loading-status')
def api_us_loading_status():
    state = data_loader_us.get_loading_state()
    return jsonify(state)


@app.route('/api/us/update', methods=['POST'])
def api_us_update():
    success, msg = data_loader_us.update_all_stocks()
    return jsonify({'success': success, 'message': msg})


# ===== BSE Market API =====

@app.route('/api/bse/symbols')
def api_bse_symbols():
    """List all loaded BSE stock symbols."""
    symbols = db.get_all_symbols(market='BSE')
    return jsonify(symbols)


@app.route('/api/bse/screener')
def api_bse_screener():
    signal_type = request.args.get('type', None)
    days = request.args.get('days', 5, type=int)
    vol_change = request.args.get('vol_change', None, type=float)
    price_change = request.args.get('price_change', None, type=float)
    interval = request.args.get('interval', None, type=int)
    results = db.get_screener_results(signal_type, days, market='BSE', min_vol_change=vol_change, min_price_change=price_change, min_interval=interval)
    return jsonify(results)


@app.route('/api/bse/stats')
def api_bse_stats():
    count = db.get_stock_count(market='BSE')
    date_range = db.get_data_date_range(market='BSE')
    return jsonify({'stock_count': count, 'date_range': date_range})


@app.route('/api/bse/signal-counts')
def api_bse_signal_counts():
    days = request.args.get('days', 90, type=int)
    results = db.get_signal_counts(market='BSE', days=days)
    return jsonify(results)


@app.route('/api/bse/load', methods=['POST'])
def api_bse_load():
    body = request.get_json(silent=True) or {}
    max_stocks = body.get('max_stocks')
    symbols = body.get('symbols')
    if symbols:
        symbol_list = [(s, None) for s in symbols]
        success, msg = data_loader_bse.load_all_stocks(symbols_list=symbol_list)
    else:
        success, msg = data_loader_bse.load_all_stocks(max_stocks=max_stocks)
    return jsonify({'success': success, 'message': msg})


@app.route('/api/bse/loading-status')
def api_bse_loading_status():
    state = data_loader_bse.get_loading_state()
    return jsonify(state)


@app.route('/api/bse/update', methods=['POST'])
def api_bse_update():
    success, msg = data_loader_bse.update_all_stocks()
    return jsonify({'success': success, 'message': msg})


# ===== Data Management API =====

@app.route('/api/delete/date', methods=['POST'])
def api_delete_date():
    """Delete stock data for a specific date (and optional market)."""
    body = request.get_json(silent=True) or {}
    date_str = body.get('date')
    market = body.get('market')
    
    if not date_str:
        return jsonify({'success': False, 'message': 'Date is required'}), 400
        
    try:
        count = db.delete_stock_data_by_date(date_str, market)
        return jsonify({'success': True, 'message': f"Deleted {count} records for {date_str}"})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500


if __name__ == '__main__':
    db.init_db()
    print("Database initialized. Starting server...")
    app.run(debug=True, port=5000)
