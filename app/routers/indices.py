from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db
from app.models import IndexSnapshot
from app.schemas import IndexSnapshotResponse, IndexEntry

router = APIRouter()


@router.get("/snapshot", response_model=IndexSnapshotResponse)
def get_index_snapshot(db: Session = Depends(get_db)):
    last_date = db.query(func.max(IndexSnapshot.date)).scalar()
    rows = db.query(IndexSnapshot).filter(IndexSnapshot.date == last_date).all()
    return IndexSnapshotResponse(
        date=last_date,
        indices=[
            IndexEntry(
                key=r.index_key,
                ticker=r.ticker,
                price=r.price,
                change_pct=r.change_pct,
                change_5d=r.change_5d,
                change_20d=r.change_20d,
            )
            for r in rows
        ],
    )
