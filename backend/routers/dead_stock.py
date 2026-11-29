from typing import Literal, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

import models
from auth import get_company_id, get_current_user, require_roles
from database import get_db
from services import dead_stock_runner as ds
from services.abc_runner import get_settings

R = models.UserRole
router = APIRouter(
    prefix="/api/dead-stock", tags=["dead-stock"],
    dependencies=[Depends(require_roles(R.company_admin))],
)


class RunRequest(BaseModel):
    threshold_days: Optional[Literal[90, 180, 365]] = None


def _threshold(db: Session, company_id: int, value: Optional[int]) -> int:
    if value is None:
        return get_settings(db, company_id).dead_stock_days
    if value not in ds.THRESHOLDS:
        raise HTTPException(status_code=422, detail="El umbral debe ser 90, 180 o 365 días")
    return value


def _own_run(db: Session, run_id: int, company_id: int) -> models.DeadStockRun:
    run = db.query(models.DeadStockRun).filter(
        models.DeadStockRun.id == run_id, models.DeadStockRun.company_id == company_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Ejecución no encontrada")
    return run


@router.get("")
def live_analysis(
    threshold: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    """Análisis en vivo (no guarda nada). Umbral: 90, 180 o 365; por defecto el de la empresa."""
    result = ds.analyze(db, company_id, _threshold(db, company_id, threshold))
    db.commit()  # get_settings puede crear la fila de ajustes
    return result


@router.post("/run", status_code=201)
def run_manual(
    payload: Optional[RunRequest] = Body(None),
    threshold: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
    current_user: models.User = Depends(get_current_user),
):
    value = threshold if threshold is not None else (payload.threshold_days if payload else None)
    run = ds.run_detection(db, company_id, _threshold(db, company_id, value), trigger="manual",
                           user_id=current_user.id)
    return ds.run_detail(db, run)


@router.get("/runs")
def list_runs(
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    runs = (
        db.query(models.DeadStockRun).filter(models.DeadStockRun.company_id == company_id)
        .order_by(models.DeadStockRun.executed_at.desc(), models.DeadStockRun.id.desc()).all()
    )
    return [ds.run_summary(r) for r in runs]


@router.get("/runs/{run_id}")
def get_run(
    run_id: int,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    return ds.run_detail(db, _own_run(db, run_id, company_id))
