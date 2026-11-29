from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

import models
from auth import get_company_id, require_roles
from database import get_db

R = models.UserRole
router = APIRouter(
    prefix="/api/alerts", tags=["alerts"],
    dependencies=[Depends(require_roles(R.company_admin, R.inventory_manager))],
)

AlertType = Literal["reorder", "dead_stock"]


def _scope(db: Session, company_id: int, user: models.User):
    """Alertas visibles: de la empresa; el encargado solo ve las de reposición."""
    q = db.query(models.Alert).filter(models.Alert.company_id == company_id)
    if user.role != R.company_admin:
        q = q.filter(models.Alert.alert_type == "reorder")
    return q


def _out(a: models.Alert) -> dict:
    p = a.product
    return {
        "id": a.id,
        "alert_type": a.alert_type,
        "product_id": a.product_id,
        "product_code": p.code if p else None,
        "product_name": p.name if p else None,
        "message": a.message,
        "stock_at_alert": a.stock_at_alert,
        "reorder_point_at_alert": float(a.reorder_point_at_alert) if a.reorder_point_at_alert is not None else None,
        "days_without_rotation": a.days_without_rotation,
        "immobilized_value": float(a.immobilized_value) if a.immobilized_value is not None else None,
        "created_at": a.created_at.isoformat() if a.created_at else None,
        "is_read": bool(a.is_read),
        "read_at": a.read_at.isoformat() if a.read_at else None,
        "read_by": a.read_by,
        "read_by_name": (a.reader.full_name or a.reader.username) if a.reader else None,
        "resolved_at": a.resolved_at.isoformat() if a.resolved_at else None,
        "is_resolved": a.resolved_at is not None,
    }


@router.get("")
def list_alerts(
    type: Optional[AlertType] = None,
    status: Literal["unread", "read", "all"] = "all",
    include_resolved: bool = False,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
    current_user: models.User = Depends(require_roles(R.company_admin, R.inventory_manager)),
):
    A = models.Alert
    q = _scope(db, company_id, current_user)
    if type:
        q = q.filter(A.alert_type == type)
    if status == "unread":
        q = q.filter(A.is_read == False)  # noqa: E712
    elif status == "read":
        q = q.filter(A.is_read == True)  # noqa: E712
    if not include_resolved:
        q = q.filter(A.resolved_at.is_(None))
    total = q.count()
    rows = q.order_by(A.created_at.desc(), A.id.desc()).offset(offset).limit(limit).all()
    return {"total": total, "limit": limit, "offset": offset, "items": [_out(a) for a in rows]}


@router.get("/summary")
def summary(
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
    current_user: models.User = Depends(require_roles(R.company_admin, R.inventory_manager)),
):
    """Solo cuenta las alertas no leídas y no resueltas."""
    A = models.Alert
    rows = (
        _scope(db, company_id, current_user)
        .filter(A.is_read == False, A.resolved_at.is_(None))  # noqa: E712
        .with_entities(A.alert_type, func.count(A.id)).group_by(A.alert_type).all()
    )
    counts = dict(rows)
    reorder, dead = counts.get("reorder", 0), counts.get("dead_stock", 0)
    return {"unread_total": reorder + dead, "unread_reorder": reorder, "unread_dead_stock": dead}


@router.put("/{alert_id}/read")
def mark_read(
    alert_id: int,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
    current_user: models.User = Depends(require_roles(R.company_admin, R.inventory_manager)),
):
    alert = _scope(db, company_id, current_user).filter(models.Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alerta no encontrada")
    if not alert.is_read:
        alert.is_read = True
        alert.read_at = datetime.now(timezone.utc)
        alert.read_by = current_user.id
        db.commit()
        db.refresh(alert)
    return _out(alert)


@router.post("/read-all")
def read_all(
    type: Optional[AlertType] = None,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
    current_user: models.User = Depends(require_roles(R.company_admin, R.inventory_manager)),
):
    A = models.Alert
    q = _scope(db, company_id, current_user).filter(A.is_read == False)  # noqa: E712
    if type:
        q = q.filter(A.alert_type == type)
    ids = [i for (i,) in q.with_entities(A.id).all()]
    if ids:
        db.query(A).filter(A.id.in_(ids)).update(
            {"is_read": True, "read_at": datetime.now(timezone.utc), "read_by": current_user.id},
            synchronize_session=False)
        db.commit()
    return {"marked": len(ids)}
