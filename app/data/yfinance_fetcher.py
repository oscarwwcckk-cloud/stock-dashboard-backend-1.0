"""
Batch yfinance data fetcher.
Uses yf.download() to fetch all tickers in a single HTTP session.
"""
import logging
import time
from typing import Optional

import pandas as pd
import yfinance as yf

logger = logging.getLogger(__name__)


def fetch_closes_batch(
    tickers: list[str],
    period: str = "14mo",
) -> dict[str, pd.Series]:
    """
    Fetch adjusted close prices for all tickers in one yf.download() call.
    Returns dict: ticker -> pd.Series of daily closes (ascending date, no NaN).
    Only includes series with >= 63 bars (minimum for RS calculation).
    """
    if not tickers:
        return {}

    logger.info(f"Batch-fetching {len(tickers)} tickers ({period})...")
    try:
        data = yf.download(
            tickers,
            period=period,
            interval="1d",
            auto_adjust=True,
            progress=False,
            threads=True,
        )
    except Exception as e:
        logger.error(f"yf.download failed: {e}")
        return {}

    result: dict[str, pd.Series] = {}

    if isinstance(data.columns, pd.MultiIndex):
        # Multi-ticker: columns are (field, ticker)
        if "Close" not in data.columns.get_level_values(0):
            logger.warning("No 'Close' field in multi-ticker download")
            return {}
        close_df = data["Close"]
        for ticker in tickers:
            if ticker in close_df.columns:
                s = close_df[ticker].dropna().sort_index()
                if len(s) >= 63:
                    result[ticker] = s
    else:
        # Single ticker
        if "Close" in data.columns and tickers:
            s = data["Close"].dropna().sort_index()
            if len(s) >= 63:
                result[tickers[0]] = s

    logger.info(f"Got usable close series for {len(result)}/{len(tickers)} tickers")
    return result


def fetch_stock_meta(ticker: str) -> Optional[dict]:
    """
    Fetch name, sector, industry for a single ticker via yfinance.
    Returns None on failure. Caller is responsible for rate-limiting.
    """
    try:
        info = yf.Ticker(ticker).info
        return {
            "name": info.get("longName") or info.get("shortName") or ticker,
            "sector": info.get("sector", ""),
            "industry": info.get("industry", ""),
        }
    except Exception as e:
        logger.debug(f"fetch_stock_meta({ticker}) failed: {e}")
        return None


def fetch_stock_meta_batch(tickers: list[str], sleep_s: float = 0.1) -> dict[str, dict]:
    """
    Fetch name/sector/industry for multiple tickers sequentially.
    Returns dict: ticker -> {name, sector, industry}.
    """
    result = {}
    for i, ticker in enumerate(tickers):
        meta = fetch_stock_meta(ticker)
        if meta:
            result[ticker] = meta
        if i % 50 == 0 and i > 0:
            logger.info(f"  Meta fetched {i}/{len(tickers)}")
        time.sleep(sleep_s)
    return result
