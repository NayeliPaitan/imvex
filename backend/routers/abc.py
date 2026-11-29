from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

import models
from auth import get_company_id, get_current_user, require_roles
from database import get_db
from services import abc_export
from services.abc_runner import latest_run, run_abc, run_detail, run_summary

R = models.UserRole
router = APIRouter(
    prefix="/api/abc", tags=["abc"],
    dependencies=[Depends(require_roles(R.company_admin))],
)

XLSX_MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _own_run(db: Session, run_id: int, company_id: int) -> models.AbcRun:
    run = db.query(models.AbcRun).filter(
        models.AbcRun.id == run_id, models.AbcRun.company_id == company_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Ejecución no encontrada")
    return run


@router.post("/run", status_code=201)
def run_manual(
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
    current_user: models.User = Depends(get_current_user),
):
    run = run_abc(db, company_id, trigger="manual", user_id=current_user.id)
    return run_detail(db, run)


@router.get("/latest")
def latest(
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    """Última ejecución con su detalle; `null` si la empresa aún no tiene ninguna."""
    run = latest_run(db, company_id)
    return run_detail(db, run) if run else None


@router.get("/runs")
def list_runs(
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    runs = (
        db.query(models.AbcRun).filter(models.AbcRun.company_id == company_id)
        .order_by(models.AbcRun.executed_at.desc(), models.AbcRun.id.desc()).all()
    )
    return [run_summary(r) for r in runs]


@router.get("/runs/{run_id}")
def get_run(
    run_id: int,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    return run_detail(db, _own_run(db, run_id, company_id))


@router.get("/runs/{run_id}/export")
def export_run(
    run_id: int,
    format: str = Query("xlsx", pattern="^(xlsx|pdf)$"),
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    run = _own_run(db, run_id, company_id)
    detail = run_detail(db, run)
    company = db.query(models.Company).filter(models.Company.id == company_id).first()
    company_name = company.name if company else ""
    if format == "xlsx":
        content, media = abc_export.build_xlsx(detail, company_name), XLSX_MEDIA
    else:
        content, media = abc_export.build_pdf(detail, company_name), "application/pdf"
    return Response(content=content, media_type=media, headers={
        "Content-Disposition": f'attachment; filename="clasificacion_abc_{run.id}.{format}"'})
