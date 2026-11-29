"""Recalculo periodico de la clasificacion ABC (HU-012) con APScheduler."""
import logging
import os
from typing import List, Optional

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy.orm import Session

import models
from database import SessionLocal
from services.abc_runner import run_abc

logger = logging.getLogger("imvex.scheduler")

JOB_ID = "abc_monthly"
TIMEZONE = "America/Lima"

_scheduler: Optional[BackgroundScheduler] = None


def scheduler_enabled() -> bool:
    return os.getenv("ENABLE_SCHEDULER", "false").strip().lower() in ("1", "true", "yes", "on")


def run_scheduled_abc(db: Session) -> List[int]:
    """Ejecuta la clasificacion ABC (`scheduled`) para cada empresa activa. Devuelve los ids de las ejecuciones.
    Si una empresa falla, se registra el error y se continua con las demas."""
    company_ids = [c for (c,) in db.query(models.Company.id).filter(
        models.Company.is_active == True).order_by(models.Company.id).all()]  # noqa: E712
    run_ids = []
    for company_id in company_ids:
        try:
            run_ids.append(run_abc(db, company_id, trigger="scheduled", user_id=None).id)
        except Exception:
            logger.exception("Fallo la clasificacion ABC programada de la empresa %s", company_id)
    return run_ids


def _monthly_job() -> None:
    db = SessionLocal()
    try:
        ids = run_scheduled_abc(db)
        logger.info("Clasificacion ABC mensual: %s ejecucion(es)", len(ids))
    finally:
        db.close()


def build_scheduler() -> BackgroundScheduler:
    """Crea el planificador con el job mensual (dia 1, 02:00, America/Lima) sin iniciarlo."""
    scheduler = BackgroundScheduler(timezone=TIMEZONE)
    scheduler.add_job(
        _monthly_job,
        CronTrigger(day=1, hour=2, minute=0, timezone=TIMEZONE),
        id=JOB_ID, name="Clasificación ABC mensual", replace_existing=True,
        coalesce=True, misfire_grace_time=3600,
    )
    return scheduler


def start_scheduler() -> Optional[BackgroundScheduler]:
    global _scheduler
    if _scheduler is None:
        _scheduler = build_scheduler()
        _scheduler.start()
    return _scheduler


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
