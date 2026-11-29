from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

import models
from auth import get_company_id, require_roles
from database import get_db
from services import report_export, reports
from timeutils import today_lima

R = models.UserRole
router = APIRouter(
    prefix="/api/reports", tags=["reports"],
    dependencies=[Depends(require_roles(R.company_admin))],
)

XLSX_MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/{report}")
def download_report(
    report: str,
    format: str = Query("xlsx", pattern="^(xlsx|pdf)$"),
    threshold: Optional[int] = Query(None, description="dead-stock: 90, 180 o 365"),
    month: Optional[str] = Query(None, description="indicators: AAAA-MM"),
    date_from: Optional[date] = Query(None, description="movements"),
    date_to: Optional[date] = Query(None, description="movements"),
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    builder = reports.BUILDERS.get(report)
    if builder is None:
        raise HTTPException(status_code=404, detail="Reporte no encontrado")
    try:
        data = builder(db, company_id, threshold=threshold, month=month, date_from=date_from, date_to=date_to)
    except reports.ReportParamError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    company = db.query(models.Company).filter(models.Company.id == company_id).first()
    company_name = company.name if company else ""
    if format == "xlsx":
        content, media = report_export.build_xlsx(data, company_name), XLSX_MEDIA
    else:
        content, media = report_export.build_pdf(data, company_name), "application/pdf"
    filename = f"reporte_{report}_{today_lima().strftime('%Y%m%d')}.{format}"
    return Response(content=content, media_type=media, headers={
        "Content-Disposition": f'attachment; filename="{filename}"'})
