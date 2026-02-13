"""
Flask application for Stock RS Analysis.
Serves API endpoints and static frontend.
"""

from flask import Flask, jsonify, request, send_from_directory
import os

import database as db
import data_loader

app = Flask(__name__, static_folder='static', static_url_path='')


@app.route('/')
def index():
    return send_from_directory('static', 'index.html')


@app.route('/api/symbols')
def api_symbols():
    """List all loaded stock symbols."""
    symbols = db.get_all_symbols()
    return jsonify(symbols)


@app.route('/api/stock/<symbol>')
def api_stock(symbol):
    """Get stock data for a specific symbol."""
    start_date = request.args.get('start')
    end_date = request.args.get('end')
    data = db.get_stock_data(symbol, start_date, end_date)
    return jsonify(data)


@app.route('/api/screener')
def api_screener():
    """
    Get screener results.
    Query params:
        type: rs_high | rs_low | price_high (default: rs_high)
        days: number of trading days to look back (default: 5)
    """
    signal_type = request.args.get('type', 'rs_high')
    days = request.args.get('days', 5, type=int)
    results = db.get_screener_results(signal_type, days)
    return jsonify(results)


@app.route('/api/stats')
def api_stats():
    """Get database statistics."""
    count = db.get_stock_count()
    date_range = db.get_data_date_range()
    return jsonify({
        'stock_count': count,
        'date_range': date_range
    })


@app.route('/api/load', methods=['POST'])
def api_load():
    """Trigger data loading."""
    body = request.get_json(silent=True) or {}
    max_stocks = body.get('max_stocks')
    symbols = body.get('symbols')

    if symbols:
        # Convert to list of tuples
        symbol_list = [(s, None) for s in symbols]
        success, msg = data_loader.load_all_stocks(symbols_list=symbol_list)
    else:
        success, msg = data_loader.load_all_stocks(max_stocks=max_stocks)

    return jsonify({'success': success, 'message': msg})


@app.route('/api/loading-status')
def api_loading_status():
    """Get current loading progress."""
    state = data_loader.get_loading_state()
    return jsonify(state)


@app.route('/api/update', methods=['POST'])
def api_update():
    """Trigger incremental data update. Only fetches missing days."""
    success, msg = data_loader.update_all_stocks()
    return jsonify({'success': success, 'message': msg})


if __name__ == '__main__':
    db.init_db()
    print("Database initialized. Starting server...")
    app.run(debug=True, port=5000)
