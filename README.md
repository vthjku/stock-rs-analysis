# Stock RS Analysis

Interactive Relative Strength (RS) analysis dashboard for NSE stocks vs NIFTY 50.

## Features

- **Screener** — Filter stocks by RS New High, Price New High, or RS New Low
- **Charts** — Price + RS Line charts with signal markers (Chart.js)
- **Data Table** — Paginated historical data with sorting
- **Incremental Update** — Only fetches data for missing days
- **2000+ NSE stocks** supported via yfinance

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Database | SQLite |
| Backend | Flask (Python) |
| Frontend | Vanilla HTML/CSS/JS + Chart.js |
| Data Source | yfinance + NSE Archives |

## Quick Start

```bash
pip install -r requirements.txt
python app.py
# Open http://127.0.0.1:5000
```

1. Click **Load Data** to download stock data (first time)
2. Click **Update Data** to fetch only missing days (daily use)
3. Use the **Screener** or **Search** to explore stocks

## API

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/symbols` | All loaded symbols |
| GET | `/api/stock/<symbol>` | OHLCV + RS data |
| GET | `/api/screener?type=rs_high&days=5` | Screener results |
| POST | `/api/load` | Full data load |
| POST | `/api/update` | Incremental update |
