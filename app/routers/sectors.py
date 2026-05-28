from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db
from app.models import SectorRankings, StockDaily, StockMeta
from app.schemas import (
    SectorListResponse, SectorItem, SectorDetailResponse, StockInSector,
    SectorHistoryResponse, SectorHistoryPoint,
)

router = APIRouter()

VALID_SORT = {"rs_score", "rs_1d", "rs_5d", "rs_20d", "rs_63d", "rs_rank"}


@router.get("", response_model=SectorListResponse)
def list_sectors(
    sort_by: str = Query("rs_score", pattern="^(rs_score|rs_1d|rs_5d|rs_20d|rs_63d|rs_rank)$"),
    db: Session = Depends(get_db),
):
    last_date = db.query(func.max(SectorRankings.date)).scalar()
    rows = db.query(SectorRankings).filter(SectorRankings.date == last_date).all()

    def sort_key(r):
        val = getattr(r, sort_by)
        if sort_by == "rs_rank":
            return val if val is not None else 9999
        return -(val if val is not None else -9999)

    rows.sort(key=sort_key)

    return SectorListResponse(
        date=last_date,
        sectors=[
            SectorItem(
                sector_key=r.sector_key,
                sector_name=r.sector_name,
                benchmark=r.benchmark,
                rs_score=r.rs_score,
                rs_rank=r.rs_rank,
                rs_1d=r.rs_1d,
                rs_5d=r.rs_5d,
                rs_20d=r.rs_20d,
                rs_63d=r.rs_63d,
                constituent_count=r.constituent_count or 0,
            )
            for r in rows
        ],
    )


@router.get("/{sector_key}", response_model=SectorDetailResponse)
def get_sector_detail(sector_key: str, db: Session = Depends(get_db)):
    last_date = db.query(func.max(SectorRankings.date)).scalar()
    sector = (
        db.query(SectorRankings)
        .filter(SectorRankings.date == last_date, SectorRankings.sector_key == sector_key)
        .first()
    )
    if not sector:
        raise HTTPException(status_code=404, detail=f"Sector '{sector_key}' not found")

    stocks_q = (
        db.query(StockDaily, StockMeta)
        .join(StockMeta, StockDaily.ticker == StockMeta.ticker)
        .filter(StockDaily.date == last_date, StockDaily.sector_key == sector_key)
        .order_by(StockDaily.rs_score.desc())
        .all()
    )

    stocks = [
        StockInSector(
            ticker=sd.ticker,
            name=sm.name,
            price=sd.price,
            change_pct=sd.change_pct,
            rs_score=sd.rs_score,
            rs_vs_benchmark=sd.rs_vs_benchmark,
            sector_rank=sd.sector_rank,
            industry=sd.industry or "",
        )
        for sd, sm in stocks_q
    ]

    return SectorDetailResponse(
        date=last_date,
        sector_key=sector.sector_key,
        sector_name=sector.sector_name,
        benchmark=sector.benchmark,
        rs_score=sector.rs_score,
        rs_rank=sector.rs_rank,
        rs_1d=sector.rs_1d,
        rs_5d=sector.rs_5d,
        rs_20d=sector.rs_20d,
        rs_63d=sector.rs_63d,
        constituent_count=sector.constituent_count or 0,
        stocks=stocks,
    )


@router.get("/{sector_key}/history", response_model=SectorHistoryResponse)
def get_sector_history(sector_key: str, days: int = Query(90, ge=5, le=365), db: Session = Depends(get_db)):
    rows = (
        db.query(SectorRankings)
        .filter(SectorRankings.sector_key == sector_key)
        .order_by(SectorRankings.date.desc())
        .limit(days)
        .all()
    )
    if not rows:
        raise HTTPException(status_code=404, detail=f"Sector '{sector_key}' not found")

    rows.reverse()
    sector_name = rows[-1].sector_name
    benchmark = rows[-1].benchmark

    return SectorHistoryResponse(
        sector_key=sector_key,
        sector_name=sector_name,
        benchmark=benchmark,
        data=[SectorHistoryPoint(date=r.date, rs_score=r.rs_score, rs_1d=r.rs_1d) for r in rows],
    )
