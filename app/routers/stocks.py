from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func, or_

from app.database import get_db
from app.models import StockDaily, StockMeta, RSHistory, SectorRankings
from app.schemas import (
    StockSearchResponse, StockSearchItem,
    StockDetailResponse, RSHistoryResponse, RSHistoryPoint,
)
from app.data.sector_map import SECTOR_MAP

router = APIRouter()


@router.get("/search", response_model=StockSearchResponse)
def search_stocks(q: str = Query(..., min_length=1), db: Session = Depends(get_db)):
    q_upper = q.upper()
    rows = (
        db.query(StockMeta)
        .filter(
            or_(
                StockMeta.ticker.contains(q_upper),
                StockMeta.name.ilike(f"%{q}%"),
            )
        )
        .limit(15)
        .all()
    )
    return StockSearchResponse(
        results=[
            StockSearchItem(
                ticker=r.ticker,
                name=r.name,
                sector_key=r.sector_key,
                sector_name=SECTOR_MAP.get(r.sector_key, {}).get("name", r.sector_key),
            )
            for r in rows
        ]
    )


@router.get("/{ticker}", response_model=StockDetailResponse)
def get_stock_detail(ticker: str, db: Session = Depends(get_db)):
    ticker = ticker.upper()
    meta = db.query(StockMeta).filter(StockMeta.ticker == ticker).first()
    if not meta:
        raise HTTPException(status_code=404, detail=f"Ticker '{ticker}' not found")

    last_date = db.query(func.max(StockDaily.date)).scalar()
    daily = (
        db.query(StockDaily)
        .filter(StockDaily.date == last_date, StockDaily.ticker == ticker)
        .first()
    )

    # Count total stocks in same sector on same date
    total_in_sector = (
        db.query(func.count(StockDaily.id))
        .filter(StockDaily.date == last_date, StockDaily.sector_key == meta.sector_key)
        .scalar()
        or 0
    )

    sector_name = SECTOR_MAP.get(meta.sector_key, {}).get("name", meta.sector_key)

    return StockDetailResponse(
        ticker=ticker,
        name=meta.name,
        sector_key=meta.sector_key,
        sector_name=sector_name,
        benchmark=meta.benchmark,
        price=daily.price if daily else None,
        change_pct=daily.change_pct if daily else None,
        rs_score=daily.rs_score if daily else None,
        rs_vs_benchmark=daily.rs_vs_benchmark if daily else None,
        sector_rank=daily.sector_rank if daily else None,
        total_in_sector=total_in_sector,
        industry=meta.industry or "",
    )


@router.get("/{ticker}/rs-history", response_model=RSHistoryResponse)
def get_rs_history(ticker: str, db: Session = Depends(get_db)):
    ticker = ticker.upper()
    meta = db.query(StockMeta).filter(StockMeta.ticker == ticker).first()
    if not meta:
        raise HTTPException(status_code=404, detail=f"Ticker '{ticker}' not found")

    rows = (
        db.query(RSHistory)
        .filter(RSHistory.ticker == ticker)
        .order_by(RSHistory.date.asc())
        .limit(252)
        .all()
    )

    return RSHistoryResponse(
        ticker=ticker,
        benchmark=meta.benchmark,
        data=[RSHistoryPoint(date=r.date, rs_ratio=r.rs_ratio) for r in rows],
    )
