from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

import models
from auth import get_company_id, require_roles
from database import get_db
from services import indicators
from services.reorder_runner import reorder_items

R = models.UserRole
router = APIRouter(
    prefix="/api/dashboard", tags=["dashboard"],
    dependencies=[Depends(require_roles(R.company_admin))],
)


def _month(value: Optional[str]):
    try:
        return indicators.parse_month(value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("/indicators")
def get_indicators(
    month: Optional[str] = Query(None, description="AAAA-MM; por defecto el mes en curso"),
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    first = _month(month)
    live = indicators.live_indicators(db, company_id)
    out = indicators.compute_indicators(db, company_id, first.year, first.month, live)
    out["abc_distribution"] = indicators.abc_distribution(live["abc"])
    out["reorder_alerts"] = reorder_items(db, company_id)
    return out


@router.get("/indicators/history")
def get_history(
    months: int = Query(6, ge=1, le=12),
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    return indicators.history(db, company_id, months)
