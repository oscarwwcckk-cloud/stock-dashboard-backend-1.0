"""
Daily refresh pipeline.
Fetches all prices, computes RS, ranks sectors and stocks, writes to DB.
"""
import logging
from datetime import date, datetime

import numpy as np
from sqlalchemy.orm import Session
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.data.universe import get_universe
from app.data.sector_map import (
    SECTOR_MAP, BENCHMARK_TICKERS, assign_sector, get_all_sector_keys
)
from app.data.yfinance_fetcher import fetch_closes_batch, fetch_stock_meta_batch
from app.data.index_fetcher import fetch_index_snapshots
from app.compute.rs_engine import (
    weighted_return, rank_scores, sector_rs_metrics, compute_rs_history
)
from app.models import StockMeta, SectorRankings, StockDaily, IndexSnapshot, RSHistory

logger = logging.getLogger(__name__)


def _upsert_stock_meta(db: Session, records: list[dict]) -> None:
    if not records:
        return
    stmt = sqlite_insert(StockMeta).values(records)
    stmt = stmt.on_conflict_do_update(
        index_elements=["ticker"],
        set_={k: stmt.excluded[k] for k in ["name", "sector_key", "industry", "benchmark", "updated_at"]},
    )
    db.execute(stmt)
    db.commit()


def _upsert_sector_rankings(db: Session, records: list[dict]) -> None:
    if not records:
        return
    stmt = sqlite_insert(SectorRankings).values(records)
    stmt = stmt.on_conflict_do_update(
        index_elements=["date", "sector_key"],
        set_={k: stmt.excluded[k] for k in
              ["sector_name", "benchmark", "rs_score", "rs_rank", "constituent_count",
               "rs_1d", "rs_5d", "rs_20d", "rs_63d"]},
    )
    db.execute(stmt)
    db.commit()


def _upsert_stock_daily(db: Session, records: list[dict]) -> None:
    if not records:
        return
    for chunk in [records[i:i+500] for i in range(0, len(records), 500)]:
        stmt = sqlite_insert(StockDaily).values(chunk)
        stmt = stmt.on_conflict_do_update(
            index_elements=["date", "ticker"],
            set_={k: stmt.excluded[k] for k in
                  ["sector_key", "industry", "price", "change_pct",
                   "rs_score", "rs_vs_benchmark", "sector_rank"]},
        )
        db.execute(stmt)
    db.commit()


def _upsert_index_snapshots(db: Session, records: list[dict]) -> None:
    if not records:
        return
    stmt = sqlite_insert(IndexSnapshot).values(records)
    stmt = stmt.on_conflict_do_update(
        index_elements=["date", "index_key"],
        set_={k: stmt.excluded[k] for k in ["price", "change_pct", "change_5d", "change_20d"]},
    )
    db.execute(stmt)
    db.commit()


def _upsert_rs_history(db: Session, records: list[dict]) -> None:
    if not records:
        return
    for chunk in [records[i:i+500] for i in range(0, len(records), 500)]:
        stmt = sqlite_insert(RSHistory).values(chunk)
        stmt = stmt.on_conflict_do_update(
            index_elements=["date", "ticker"],
            set_={"rs_ratio": stmt.excluded.rs_ratio},
        )
        db.execute(stmt)
    db.commit()


def run_daily_refresh(db: Session) -> None:
    """
    Full daily refresh. Steps:
    1. Fetch universe + ensure stock_meta is populated
    2. Batch-fetch all closes (tickers + benchmarks + indices)
    3. Compute stock RS scores
    4. Compute sector composite RS + rank sectors
    5. Rank stocks within each sector
    6. Compute rs_history ratios
    7. Write index snapshots
    """
    today = date.today()
    logger.info(f"=== Daily refresh started: {today} ===")

    # ── Step 1: Universe & stock_meta ────────────────────────────────────────
    universe = get_universe()
    logger.info(f"Universe: {len(universe)} tickers")

    # Check which tickers need meta (missing from stock_meta or stale >7 days)
    existing_meta = {
        row.ticker: row for row in db.query(StockMeta).all()
    }
    tickers_needing_meta = [t for t in universe if t not in existing_meta]

    if tickers_needing_meta:
        logger.info(f"Fetching meta for {len(tickers_needing_meta)} new tickers...")
        meta_data = fetch_stock_meta_batch(tickers_needing_meta[:200])  # cap at 200/run
        meta_records = []
        for ticker, info in meta_data.items():
            sector_key, benchmark = assign_sector(
                ticker, info.get("sector", ""), info.get("industry", "")
            )
            meta_records.append({
                "ticker": ticker,
                "name": info["name"],
                "sector_key": sector_key,
                "industry": info.get("industry", ""),
                "benchmark": benchmark,
                "updated_at": datetime.utcnow(),
            })
        _upsert_stock_meta(db, meta_records)
        # Refresh existing_meta
        existing_meta = {row.ticker: row for row in db.query(StockMeta).all()}

    # Classify universe using existing meta + fallback
    ticker_to_meta: dict[str, dict] = {}
    for ticker in universe:
        if ticker in existing_meta:
            m = existing_meta[ticker]
            ticker_to_meta[ticker] = {
                "sector_key": m.sector_key,
                "benchmark": m.benchmark,
                "name": m.name,
                "industry": m.industry,
            }
        else:
            sector_key, benchmark = assign_sector(ticker)
            ticker_to_meta[ticker] = {
                "sector_key": sector_key,
                "benchmark": benchmark,
                "name": ticker,
                "industry": "",
            }

    # ── Step 2: Batch-fetch closes ────────────────────────────────────────────
    all_fetch = list(set(universe + BENCHMARK_TICKERS))
    closes = fetch_closes_batch(all_fetch, period="14mo")

    spy_close = closes.get("SPY")
    qqq_close = closes.get("QQQ")
    benchmarks = {"SPY": spy_close, "QQQ": qqq_close}

    # ── Step 3: Stock RS scores ───────────────────────────────────────────────
    raw_scores: dict[str, float] = {}
    for ticker in universe:
        if ticker not in closes:
            continue
        val = weighted_return(closes[ticker])
        if not np.isnan(val):
            raw_scores[ticker] = val

    all_rs_ratings = rank_scores(raw_scores)  # 1-99 across full universe

    # ── Step 4: Sector RS metrics ─────────────────────────────────────────────
    sector_rs_data: dict[str, dict] = {}
    for sector_key, info in SECTOR_MAP.items():
        benchmark_name = info["benchmark"]
        bench_close = benchmarks.get(benchmark_name)
        if bench_close is None:
            continue

        # Gather closes for all constituents in this sector
        constituent_closes = {
            t: closes[t]
            for t in universe
            if ticker_to_meta.get(t, {}).get("sector_key") == sector_key
            and t in closes
        }

        if not constituent_closes:
            continue

        metrics = sector_rs_metrics(constituent_closes, bench_close)
        sector_rs_data[sector_key] = {
            **metrics,
            "constituent_count": len(constituent_closes),
        }

    # Rank sectors by rs_score
    valid_scores = {
        k: v["rs_score"]
        for k, v in sector_rs_data.items()
        if v.get("rs_score") is not None
    }
    sorted_sectors = sorted(valid_scores.items(), key=lambda x: x[1], reverse=True)
    sector_rank_map = {k: i + 1 for i, (k, _) in enumerate(sorted_sectors)}

    sector_records = []
    for sector_key, metrics in sector_rs_data.items():
        info = SECTOR_MAP[sector_key]
        sector_records.append({
            "date": today,
            "sector_key": sector_key,
            "sector_name": info["name"],
            "benchmark": info["benchmark"],
            "rs_score": metrics.get("rs_score"),
            "rs_rank": sector_rank_map.get(sector_key),
            "constituent_count": metrics.get("constituent_count", 0),
            "rs_1d": metrics.get("rs_1d"),
            "rs_5d": metrics.get("rs_5d"),
            "rs_20d": metrics.get("rs_20d"),
            "rs_63d": metrics.get("rs_63d"),
        })

    _upsert_sector_rankings(db, sector_records)
    logger.info(f"Sector rankings written: {len(sector_records)} sectors")

    # ── Step 5: Stock daily + sector rank ─────────────────────────────────────
    # Group stocks by sector, sort by rs_score, assign sector_rank
    by_sector: dict[str, list] = {}
    for ticker, meta in ticker_to_meta.items():
        if ticker not in closes:
            continue
        sk = meta["sector_key"]
        bench_name = meta["benchmark"]
        bench_close = benchmarks.get(bench_name)

        rs_rating = all_rs_ratings.get(ticker, 0)
        bench_rs = weighted_return(bench_close) if bench_close is not None else 0.0
        rs_vs_bench = round(raw_scores.get(ticker, 0.0) - bench_rs, 2)

        s = closes[ticker]
        price = float(s.iloc[-1]) if len(s) >= 1 else None
        change_pct = (
            round((float(s.iloc[-1]) / float(s.iloc[-2]) - 1) * 100, 2)
            if len(s) >= 2 else None
        )

        entry = {
            "date": today,
            "ticker": ticker,
            "sector_key": sk,
            "industry": meta.get("industry", ""),
            "price": price,
            "change_pct": change_pct,
            "rs_score": float(rs_rating),
            "rs_vs_benchmark": rs_vs_bench,
            "sector_rank": None,  # filled below
        }
        by_sector.setdefault(sk, []).append(entry)

    stock_records = []
    for sk, entries in by_sector.items():
        entries.sort(key=lambda x: x["rs_score"] or 0, reverse=True)
        for rank, entry in enumerate(entries, 1):
            entry["sector_rank"] = rank
            stock_records.append(entry)

    _upsert_stock_daily(db, stock_records)
    logger.info(f"Stock daily written: {len(stock_records)} rows")

    # ── Step 6: RS history ratios ─────────────────────────────────────────────
    rs_history_records = []
    for ticker, meta in ticker_to_meta.items():
        if ticker not in closes:
            continue
        bench_name = meta["benchmark"]
        bench_close = benchmarks.get(bench_name)
        if bench_close is None:
            continue

        ratio_series = compute_rs_history(closes[ticker], bench_close, lookback=252)
        for ts, ratio in ratio_series.items():
            if np.isnan(ratio):
                continue
            rs_history_records.append({
                "date": ts.date() if hasattr(ts, "date") else ts,
                "ticker": ticker,
                "benchmark": bench_name,
                "rs_ratio": round(float(ratio), 6),
            })

    _upsert_rs_history(db, rs_history_records)
    logger.info(f"RS history written: {len(rs_history_records)} rows")

    # ── Step 7: Index snapshots ───────────────────────────────────────────────
    index_records = fetch_index_snapshots()
    _upsert_index_snapshots(db, index_records)
    logger.info(f"Index snapshots written: {len(index_records)}")

    logger.info(f"=== Daily refresh complete: {date.today()} ===")
