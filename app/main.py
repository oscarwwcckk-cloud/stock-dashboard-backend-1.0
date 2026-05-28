from contextlib import asynccontextmanager
from datetime import date

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func

from app.config import settings
from app.database import engine, Base, SessionLocal
from app.models import SectorRankings, StockDaily
from app.routers import indices, sectors, stocks
from app.scheduler import start_scheduler, stop_scheduler, startup_refresh_if_stale
from app.schemas import HealthResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        startup_refresh_if_stale(db)
    finally:
        db.close()
    start_scheduler()
    yield
    # Shutdown
    stop_scheduler()


app = FastAPI(
    title="Stock Sector Dashboard API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins_list,
    allow_methods=["GET"],
    allow_headers=["*"],
)

app.include_router(indices.router, prefix="/api/indices", tags=["indices"])
app.include_router(sectors.router, prefix="/api/sectors", tags=["sectors"])
app.include_router(stocks.router,  prefix="/api/stocks",  tags=["stocks"])


@app.get("/api/health", response_model=HealthResponse, tags=["health"])
def health(db=None):
    from app.database import SessionLocal
    db = SessionLocal()
    try:
        last_refresh = db.query(func.max(SectorRankings.date)).scalar()
        sector_count = db.query(func.count(SectorRankings.id)).filter(
            SectorRankings.date == last_refresh
        ).scalar() if last_refresh else 0
        stock_count = db.query(func.count(StockDaily.id)).filter(
            StockDaily.date == last_refresh
        ).scalar() if last_refresh else 0
        return HealthResponse(
            status="ok",
            last_refresh=last_refresh,
            sector_count=sector_count or 0,
            stock_count=stock_count or 0,
        )
    finally:
        db.close()
