"""
RS calculation engine.
weighted_return() ported verbatim from stock-scanner/criteria/rs_rating.py.
Sector composite RS extends it to group-level excess-return scoring.
"""
import logging
from typing import Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Identical weights to existing scanner (config.RS_WEIGHTS)
RS_WEIGHTS = {"3mo": 0.40, "6mo": 0.20, "9mo": 0.20, "12mo": 0.20}
PERIODS = {"3mo": 63, "6mo": 126, "9mo": 189, "12mo": 252}


# ── Stock-level RS (verbatim port from rs_rating.py) ─────────────────────────

def weighted_return(close: pd.Series) -> float:
    """
    Weighted composite return for a price series (most recent last).
    40% 3mo + 20% 6mo + 20% 9mo + 20% 12mo. Returns nan if < 63 bars.
    """
    n = len(close)
    if n < 63:
        return float("nan")

    def pct(days: int) -> float:
        if n < days:
            return float("nan")
        start = float(close.iloc[-days])
        end = float(close.iloc[-1])
        if start <= 0:
            return float("nan")
        return (end - start) / start * 100

    parts = [
        RS_WEIGHTS["3mo"]  * pct(63),
        RS_WEIGHTS["6mo"]  * pct(126),
        RS_WEIGHTS["9mo"]  * pct(189),
        RS_WEIGHTS["12mo"] * pct(252),
    ]
    if any(np.isnan(p) for p in parts):
        return float("nan")
    return sum(parts)


def rank_scores(scores: dict[str, float]) -> dict[str, int]:
    """Convert raw weighted returns → percentile rank 1-99."""
    if not scores:
        return {}
    series = pd.Series(scores)
    ranks = series.rank(pct=True) * 99
    return {k: max(1, min(99, int(round(v)))) for k, v in ranks.items()}


# ── Sector composite RS ───────────────────────────────────────────────────────

def _period_return(close: pd.Series, days: int) -> float:
    """% return over `days` bars. Returns nan if insufficient data."""
    n = len(close)
    if n < days:
        return float("nan")
    start = float(close.iloc[-days])
    end = float(close.iloc[-1])
    if start <= 0:
        return float("nan")
    return (end - start) / start * 100


def sector_composite_returns(
    constituent_closes: dict[str, pd.Series],
) -> dict[str, float]:
    """
    Equal-weighted average % return for each lookback period across constituents.
    Returns dict: period_key -> avg_return (nan if no constituents qualify).
    """
    results = {}
    for key, days in PERIODS.items():
        rets = [
            _period_return(s, days)
            for s in constituent_closes.values()
            if not np.isnan(_period_return(s, days))
        ]
        results[key] = float(np.mean(rets)) if rets else float("nan")
    return results


def sector_rs_metrics(
    constituent_closes: dict[str, pd.Series],
    benchmark_close: pd.Series,
) -> dict:
    """
    Compute sector RS vs benchmark.
    rs_score = same 40/20/20/20 weighted formula applied to excess returns.
    rs_Nd = sector return minus benchmark return for that period (excess return %).
    Returns dict with: rs_score, rs_1d, rs_5d, rs_20d, rs_63d.
    """
    sect = sector_composite_returns(constituent_closes)
    bench = {k: _period_return(benchmark_close, d) for k, d in PERIODS.items()}

    # Excess returns per period
    excess: dict[str, float] = {}
    for key in PERIODS:
        s, b = sect[key], bench[key]
        excess[key] = s - b if not (np.isnan(s) or np.isnan(b)) else float("nan")

    parts = [
        RS_WEIGHTS["3mo"]  * excess["3mo"],
        RS_WEIGHTS["6mo"]  * excess["6mo"],
        RS_WEIGHTS["9mo"]  * excess["9mo"],
        RS_WEIGHTS["12mo"] * excess["12mo"],
    ]
    rs_score = sum(parts) if not any(np.isnan(p) for p in parts) else float("nan")

    # Short-term excess (1d, 5d, 20d) — separate from the main score
    def excess_n(days: int) -> Optional[float]:
        s = _period_return(next(iter(constituent_closes.values()), benchmark_close), days)
        b = _period_return(benchmark_close, days)
        # Use sector composite for short periods
        rets = [_period_return(c, days) for c in constituent_closes.values()
                if not np.isnan(_period_return(c, days))]
        s_avg = float(np.mean(rets)) if rets else float("nan")
        return round(s_avg - b, 2) if not (np.isnan(s_avg) or np.isnan(b)) else None

    return {
        "rs_score":  round(rs_score, 2) if not np.isnan(rs_score) else None,
        "rs_63d":    round(excess["3mo"], 2) if not np.isnan(excess["3mo"]) else None,
        "rs_1d":     excess_n(1),
        "rs_5d":     excess_n(5),
        "rs_20d":    excess_n(20),
    }


# ── RS history ratios ─────────────────────────────────────────────────────────

def compute_rs_history(
    stock_close: pd.Series,
    benchmark_close: pd.Series,
    lookback: int = 252,
) -> pd.Series:
    """
    Compute rolling RS ratio = stock_close / benchmark_close, aligned on common dates.
    Returned series has DatetimeIndex and float values (raw ratio, not normalized).
    Frontend normalizes to 100 at start of window.
    """
    aligned = pd.concat(
        [stock_close.rename("stock"), benchmark_close.rename("bench")], axis=1
    ).dropna()

    if len(aligned) < 10:
        return pd.Series(dtype=float)

    aligned = aligned.tail(lookback)
    ratio = aligned["stock"] / aligned["bench"]
    return ratio
