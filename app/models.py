from datetime import date, datetime
from sqlalchemy import Column, String, Float, Integer, Date, DateTime, UniqueConstraint, Index
from app.database import Base


class StockMeta(Base):
    __tablename__ = "stock_meta"

    ticker     = Column(String, primary_key=True)
    name       = Column(String, nullable=False)
    sector_key = Column(String, nullable=False, index=True)
    industry   = Column(String, default="")
    benchmark  = Column(String, nullable=False, default="SPY")
    updated_at = Column(DateTime, default=datetime.utcnow)


class SectorRankings(Base):
    __tablename__ = "sector_rankings"
    __table_args__ = (
        UniqueConstraint("date", "sector_key", name="uq_sector_date"),
        Index("ix_sector_date", "date", "sector_key"),
    )

    id              = Column(Integer, primary_key=True, autoincrement=True)
    date            = Column(Date, nullable=False)
    sector_key      = Column(String, nullable=False)
    sector_name     = Column(String, nullable=False)
    benchmark       = Column(String, nullable=False)
    rs_score        = Column(Float)
    rs_rank         = Column(Integer)
    constituent_count = Column(Integer, default=0)
    rs_1d           = Column(Float)
    rs_5d           = Column(Float)
    rs_20d          = Column(Float)
    rs_63d          = Column(Float)


class StockDaily(Base):
    __tablename__ = "stock_daily"
    __table_args__ = (
        UniqueConstraint("date", "ticker", name="uq_stock_date"),
        Index("ix_stock_date_sector", "date", "sector_key"),
    )

    id              = Column(Integer, primary_key=True, autoincrement=True)
    date            = Column(Date, nullable=False)
    ticker          = Column(String, nullable=False)
    sector_key      = Column(String, nullable=False)
    industry        = Column(String, default="")
    price           = Column(Float)
    change_pct      = Column(Float)
    rs_score        = Column(Float)
    rs_vs_benchmark = Column(Float)
    sector_rank     = Column(Integer)


class IndexSnapshot(Base):
    __tablename__ = "index_snapshot"
    __table_args__ = (
        UniqueConstraint("date", "index_key", name="uq_index_date"),
    )

    id          = Column(Integer, primary_key=True, autoincrement=True)
    date        = Column(Date, nullable=False)
    index_key   = Column(String, nullable=False)
    ticker      = Column(String, nullable=False)
    price       = Column(Float)
    change_pct  = Column(Float)
    change_5d   = Column(Float)
    change_20d  = Column(Float)


class RSHistory(Base):
    __tablename__ = "rs_history"
    __table_args__ = (
        UniqueConstraint("date", "ticker", name="uq_rs_date"),
        Index("ix_rs_ticker_date", "ticker", "date"),
    )

    id        = Column(Integer, primary_key=True, autoincrement=True)
    date      = Column(Date, nullable=False)
    ticker    = Column(String, nullable=False)
    benchmark = Column(String, nullable=False)
    rs_ratio  = Column(Float, nullable=False)
