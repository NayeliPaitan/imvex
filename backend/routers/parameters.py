from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload

import models, schemas
from auth import get_company_id, require_roles
from database import get_db
from routers.products import _validate_supplier
from services import reorder_runner as rr
from services.abc_runner import get_settings

R = models.UserRole
router = APIRouter(prefix="/api/parameters", tags=["parameters"])
READ_ROLES = (R.company_admin, R.inventory_manager)
WRITE_ROLES = (R.company_admin,)


def _active_product(db: Session, product_id: int, company_id: int) -> models.Product:
    product = db.query(models.Product).options(joinedload(models.Product.supplier)).filter(
        models.Product.id == product_id, models.Product.company_id == company_id,
        models.Product.is_active == True,  # noqa: E712
    ).first()
    if not product:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    return product


def _param_of(db: Session, product_id: int) -> Optional[models.InventoryParameter]:
    return db.query(models.InventoryParameter).filter(models.InventoryParameter.product_id == product_id).first()


def _detail(db: Session, product: models.Product, company_id: int) -> dict:
    param = _param_of(db, product.id)
    settings = get_settings(db, company_id)
    out = rr.param_row(product, param)
    out["company_service_level"] = float(settings.service_level)
    out["min_history_days"] = settings.min_history_days
    out["demand_window_days"] = settings.demand_window_days
    out["expressions"] = rr.expressions(param) if param else {"safety_stock": None, "reorder_point": None}
    out["message"] = rr.status_message(param, settings.min_history_days) if param else None
    return out


@router.get("", dependencies=[Depends(require_roles(*READ_ROLES))])
def list_parameters(
    status: Optional[str] = None,
    needs_reorder: Optional[bool] = None,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    P, I = models.Product, models.InventoryParameter
    base = (
        db.query(P, I).outerjoin(I, I.product_id == P.id)
        .options(joinedload(P.supplier))
        .filter(P.company_id == company_id, P.is_active == True)  # noqa: E712
    )
    # Productos que aun no tienen calculo (p. ej. creados despues del ultimo recalculo): se calculan ahora.
    missing = [p.id for p, i in base.filter(I.id.is_(None)).all()]
    if missing:
        rr.safe_recalculate(db, company_id, missing)
    q = base
    if status:
        q = q.filter(I.status == status)
    if needs_reorder is not None:
        cond = (I.reorder_point.isnot(None)) & (P.stock <= I.reorder_point)
        q = q.filter(cond) if needs_reorder else q.filter(~cond)
    return [rr.param_row(p, i) for p, i in q.order_by(P.name, P.id).all()]


@router.post("/recalculate", dependencies=[Depends(require_roles(*WRITE_ROLES))])
def recalculate_all(db: Session = Depends(get_db), company_id: int = Depends(get_company_id)):
    try:
        n = rr.recalculate_company(db, company_id)
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(status_code=500, detail="No se pudo recalcular los parámetros")
    return {"recalculated_products": n}


@router.get("/{product_id}", dependencies=[Depends(require_roles(*READ_ROLES))])
def get_parameter(product_id: int, db: Session = Depends(get_db), company_id: int = Depends(get_company_id)):
    product = _active_product(db, product_id, company_id)
    if _param_of(db, product.id) is None:
        rr.safe_recalculate(db, company_id, [product.id])
        db.refresh(product)
    return _detail(db, product, company_id)


@router.put("/{product_id}", dependencies=[Depends(require_roles(*WRITE_ROLES))])
def update_parameter(
    product_id: int,
    payload: schemas.ParameterUpdate,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    product = _active_product(db, product_id, company_id)
    data = payload.model_dump(exclude_unset=True)
    if data.get("supplier_id") is not None:
        _validate_supplier(db, data["supplier_id"], company_id)
    param = rr.get_or_create_param(db, product)
    if "supplier_id" in data:
        product.supplier_id = data["supplier_id"]
        db.flush()
        db.refresh(product)
    if "service_level" in data:
        param.service_level = data["service_level"]
    if "lead_time_override_days" in data:
        param.lead_time_override_days = data["lead_time_override_days"]
    rr.recalculate_product(db, product)
    db.commit()
    db.refresh(product)
    return _detail(db, product, company_id)
