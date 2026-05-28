from datetime import date
from typing import Optional
from pydantic import BaseModel


# ── Index ─────────────────────────────────────────────────────────────────────

class IndexEntry(BaseModel):
    key: str
    ticker: str
    price: Optional[float]
    change_pct: Optional[float]
    change_5d: Optional[float]
    change_20d: Optional[float]

class IndexSnapshotResponse(BaseModel):
    date: date
    indices: list[IndexEntry]


# ── Sectors ───────────────────────────────────────────────────────────────────

class SectorItem(BaseModel):
    sector_key: str
    sector_name: str
    benchmark: str
    rs_score: Optional[float]
    rs_rank: Optional[int]
    rs_1d: Optional[float]
    rs_5d: Optional[float]
    rs_20d: Optional[float]
    rs_63d: Optional[float]
    constituent_count: int

class SectorListResponse(BaseModel):
    date: date
    sectors: list[SectorItem]

class StockInSector(BaseModel):
    ticker: str
    name: str
    price: Optional[float]
    change_pct: Optional[float]
    rs_score: Optional[float]
    rs_vs_benchmark: Optional[float]
    sector_rank: Optional[int]
    industry: str

class SectorDetailResponse(BaseModel):
    date: date
    sector_key: str
    sector_name: str
    benchmark: str
    rs_score: Optional[float]
    rs_rank: Optional[int]
    rs_1d: Optional[float]
    rs_5d: Optional[float]
    rs_20d: Optional[float]
    rs_63d: Optional[float]
    constituent_count: int
    stocks: list[StockInSector]

class SectorHistoryPoint(BaseModel):
    date: date
    rs_score: Optional[float]
    rs_1d: Optional[float]

class SectorHistoryResponse(BaseModel):
    sector_key: str
    sector_name: str
    benchmark: str
    data: list[SectorHistoryPoint]


# ── Stocks ────────────────────────────────────────────────────────────────────

class StockSearchItem(BaseModel):
    ticker: str
    name: str
    sector_key: str
    sector_name: str

class StockSearchResponse(BaseModel):
    results: list[StockSearchItem]

class StockDetailResponse(BaseModel):
    ticker: str
    name: str
    sector_key: str
    sector_name: str
    benchmark: str
    price: Optional[float]
    change_pct: Optional[float]
    rs_score: Optional[float]
    rs_vs_benchmark: Optional[float]
    sector_rank: Optional[int]
    total_in_sector: int
    industry: str

class RSHistoryPoint(BaseModel):
    date: date
    rs_ratio: float

class RSHistoryResponse(BaseModel):
    ticker: str
    benchmark: str
    data: list[RSHistoryPoint]


# ── Health ────────────────────────────────────────────────────────────────────

class HealthResponse(BaseModel):
    status: str
    last_refresh: Optional[date]
    sector_count: int
    stock_count: int
