import logging
from datetime import datetime, timedelta

import pytz
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config import settings
from app.database import SessionLocal
from app.compute.pipeline import run_daily_refresh

logger = logging.getLogger(__name__)

_scheduler = BackgroundScheduler(timezone=pytz.timezone(settings.tz))


def _refresh_job() -> None:
    db = SessionLocal()
    try:
        run_daily_refresh(db)
    except Exception as e:
        logger.error(f"Scheduled refresh failed: {e}", exc_info=True)
    finally:
        db.close()


def start_scheduler() -> None:
    _scheduler.add_job(
        _refresh_job,
        CronTrigger(
            day_of_week="mon-fri",
            hour=settings.refresh_hour,
            minute=settings.refresh_minute,
            timezone=pytz.timezone(settings.tz),
        ),
        id="daily_refresh",
        replace_existing=True,
    )
    _scheduler.start()
    logger.info(f"Scheduler started — daily refresh at {settings.refresh_hour}:{settings.refresh_minute:02d} ET")


def stop_scheduler() -> None:
    _scheduler.shutdown(wait=False)


def startup_refresh_if_stale(db) -> None:
    """Trigger refresh at startup if last data is older than stale_hours."""
    from app.models import SectorRankings
    from sqlalchemy import func

    last_date = db.query(func.max(SectorRankings.date)).scalar()
    if last_date is None:
        logger.info("No data found — running initial refresh...")
        run_daily_refresh(db)
        return

    last_dt = datetime(last_date.year, last_date.month, last_date.day)
    age_hours = (datetime.utcnow() - last_dt).total_seconds() / 3600
    if age_hours > settings.stale_hours:
        logger.info(f"Data is {age_hours:.1f}h old — refreshing...")
        run_daily_refresh(db)
    else:
        logger.info(f"Data is fresh ({age_hours:.1f}h old) — skipping startup refresh")
