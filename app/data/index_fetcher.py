"""
Fetch daily performance for major indices: SPX, NDX, DJI.
Uses ETF proxies (^GSPC, ^NDX, ^DJI) via yfinance.
"""
import logging
from datetime import date

import pandas as pd
import yfinance as yf

from app.data.sector_map import INDEX_TICKERS

logger = logging.getLogger(__name__)


def fetch_index_snapshots() -> list[dict]:
    """
    Fetch today's price and % changes (1d, 5d, 20d) for all major indices.
    Returns list of dicts ready for insertion into index_snapshot table.
    """
    tickers = list(INDEX_TICKERS.keys())
    today = date.today()
    results = []

    try:
        data = yf.download(
            tickers,
            period="2mo",
            interval="1d",
            auto_adjust=True,
            progress=False,
            threads=True,
        )
    except Exception as e:
        logger.error(f"Index fetch failed: {e}")
        return []

    if isinstance(data.columns, pd.MultiIndex):
        close_df = data["Close"]
    else:
        close_df = data[["Close"]].rename(columns={"Close": tickers[0]})

    for ticker, index_key in INDEX_TICKERS.items():
        if ticker not in close_df.columns:
            continue
        s = close_df[ticker].dropna().sort_index()
        if len(s) < 2:
            continue

        price = float(s.iloc[-1])
        prev_close = float(s.iloc[-2])
        change_pct = (price / prev_close - 1) * 100 if prev_close else 0

        change_5d = ((price / float(s.iloc[-6]) - 1) * 100) if len(s) >= 6 else None
        change_20d = ((price / float(s.iloc[-21]) - 1) * 100) if len(s) >= 21 else None

        results.append({
            "date": today,
            "index_key": index_key,
            "ticker": ticker,
            "price": round(price, 2),
            "change_pct": round(change_pct, 2),
            "change_5d": round(change_5d, 2) if change_5d is not None else None,
            "change_20d": round(change_20d, 2) if change_20d is not None else None,
        })

    return results
