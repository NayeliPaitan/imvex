"""Jobs periodicos con APScheduler: clasificacion ABC mensual (HU-012) y, cada noche, deteccion de stock muerto
(HU-018) y recalculo de SS/ROP/alertas (pendiente del Sprint 4)."""
import logging
import os
from typing import List, Optional

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy.orm import Session

import models
from database import SessionLocal
from services.abc_runner import get_settings, run_abc
from services.dead_stock_runner import run_detection
from services.reorder_runner import safe_recalculate_company

logger = logging.getLogger("imvex.scheduler")

JOB_ID = "abc_monthly"
DAILY_JOB_ID = "daily_dead_stock"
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


def run_scheduled_daily(db: Session) -> dict:
    """Para cada empresa activa: deteccion de stock muerto (`scheduled`, con su `dead_stock_days`) y luego el
    recalculo de SS, ROP y alertas. Una falla en una empresa (o en uno de los dos pasos) no detiene lo demas."""
    company_ids = [c for (c,) in db.query(models.Company.id).filter(
        models.Company.is_active == True).order_by(models.Company.id).all()]  # noqa: E712
    result = {"dead_stock_runs": [], "recalculated": {}, "failed": []}
    for company_id in company_ids:
        try:
            threshold = get_settings(db, company_id).dead_stock_days
            db.commit()
            result["dead_stock_runs"].append(
                run_detection(db, company_id, threshold, trigger="scheduled", user_id=None).id)
        except Exception:
            db.rollback()
            result["failed"].append(company_id)
            logger.exception("Fallo la deteccion de stock muerto programada de la empresa %s", company_id)
        n = safe_recalculate_company(db, company_id)  # registra su propio error y no lo propaga
        if n is None:
            result["failed"].append(company_id)
        else:
            result["recalculated"][company_id] = n
    return result


def _daily_job() -> None:
    db = SessionLocal()
    try:
        result = run_scheduled_daily(db)
        logger.info("Job diario: %s deteccion(es), %s empresa(s) recalculadas, %s falla(s)",
                    len(result["dead_stock_runs"]), len(result["recalculated"]), len(result["failed"]))
    finally:
        db.close()


def _monthly_job() -> None:
    db = SessionLocal()
    try:
        ids = run_scheduled_abc(db)
        logger.info("Clasificacion ABC mensual: %s ejecucion(es)", len(ids))
    finally:
        db.close()


def build_scheduler() -> BackgroundScheduler:
    """Crea el planificador con el job mensual (dia 1, 02:00) y el diario (02:30), America/Lima, sin iniciarlo."""
    scheduler = BackgroundScheduler(timezone=TIMEZONE)
    scheduler.add_job(
        _monthly_job,
        CronTrigger(day=1, hour=2, minute=0, timezone=TIMEZONE),
        id=JOB_ID, name="Clasificación ABC mensual", replace_existing=True,
        coalesce=True, misfire_grace_time=3600,
    )
    scheduler.add_job(
        _daily_job,
        CronTrigger(hour=2, minute=30, timezone=TIMEZONE),
        id=DAILY_JOB_ID, name="Stock muerto y recálculo diario", replace_existing=True,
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
