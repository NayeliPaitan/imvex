from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import models, schemas
from auth import get_company_id, require_roles
from database import get_db
from services.reorder_runner import safe_recalculate

router = APIRouter(prefix="/api/suppliers", tags=["suppliers"])

R = models.UserRole
READ_ROLES = (R.company_admin, R.inventory_manager)
WRITE_ROLES = (R.company_admin,)


def _with_counts(db: Session, suppliers, company_id: int):
    """Adjunta active_products (productos activos del proveedor) a cada proveedor."""
    counts = dict(
        db.query(models.Product.supplier_id, func.count(models.Product.id))
        .filter(models.Product.company_id == company_id, models.Product.is_active == True,  # noqa: E712
                models.Product.supplier_id.isnot(None))
        .group_by(models.Product.supplier_id).all()
    )
    for s in suppliers:
        s.active_products = counts.get(s.id, 0)
    return suppliers


def _check_name_unique(db: Session, company_id: int, name: str, exclude_id: int = None):
    q = db.query(models.Supplier.id).filter(
        models.Supplier.company_id == company_id,
        func.lower(models.Supplier.name) == name.strip().lower(),
    )
    if exclude_id is not None:
        q = q.filter(models.Supplier.id != exclude_id)
    if q.first():
        raise HTTPException(status_code=409, detail=f"Ya existe un proveedor llamado «{name}» en tu empresa")


def _get_own(db: Session, supplier_id: int, company_id: int) -> models.Supplier:
    supplier = db.query(models.Supplier).filter(
        models.Supplier.id == supplier_id, models.Supplier.company_id == company_id,
    ).first()
    if not supplier:
        raise HTTPException(status_code=404, detail="Proveedor no encontrado")
    return supplier


@router.get("", response_model=List[schemas.SupplierOut], dependencies=[Depends(require_roles(*READ_ROLES))])
def list_suppliers(
    active_only: bool = False,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    q = db.query(models.Supplier).filter(models.Supplier.company_id == company_id)
    if active_only:
        q = q.filter(models.Supplier.is_active == True)  # noqa: E712
    return _with_counts(db, q.order_by(models.Supplier.name).all(), company_id)


@router.get("/{supplier_id}", response_model=schemas.SupplierOut,
            dependencies=[Depends(require_roles(*READ_ROLES))])
def get_supplier(
    supplier_id: int,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    return _with_counts(db, [_get_own(db, supplier_id, company_id)], company_id)[0]


@router.post("", response_model=schemas.SupplierOut, status_code=201,
             dependencies=[Depends(require_roles(*WRITE_ROLES))])
def create_supplier(
    payload: schemas.SupplierCreate,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    _check_name_unique(db, company_id, payload.name)
    supplier = models.Supplier(company_id=company_id, **payload.model_dump())
    db.add(supplier)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=f"Ya existe un proveedor llamado «{payload.name}» en tu empresa")
    db.refresh(supplier)
    return _with_counts(db, [supplier], company_id)[0]


@router.put("/{supplier_id}", response_model=schemas.SupplierOut,
            dependencies=[Depends(require_roles(*WRITE_ROLES))])
def update_supplier(
    supplier_id: int,
    payload: schemas.SupplierUpdate,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    supplier = _get_own(db, supplier_id, company_id)
    data = payload.model_dump(exclude_unset=True)
    for key in ("name", "lead_time_days", "is_active"):  # obligatorios: un null explícito se ignora
        if key in data and data[key] is None:
            data.pop(key)
    if "name" in data:
        _check_name_unique(db, company_id, data["name"], exclude_id=supplier.id)
    lead_changed = "lead_time_days" in data and data["lead_time_days"] != supplier.lead_time_days
    for key, value in data.items():
        setattr(supplier, key, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Ya existe un proveedor con ese nombre en tu empresa")
    if lead_changed:  # los productos del proveedor usan su nuevo tiempo de entrega
        safe_recalculate(db, company_id, [pid for (pid,) in db.query(models.Product.id).filter(
            models.Product.supplier_id == supplier.id, models.Product.company_id == company_id).all()])
    db.refresh(supplier)
    return _with_counts(db, [supplier], company_id)[0]


@router.delete("/{supplier_id}", dependencies=[Depends(require_roles(*WRITE_ROLES))])
def delete_supplier(
    supplier_id: int,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    """Elimina el proveedor solo si ningún producto lo referencia; si no, lo desactiva."""
    supplier = _get_own(db, supplier_id, company_id)
    referenced = db.query(models.Product.id).filter(models.Product.supplier_id == supplier.id).first()
    if referenced:
        supplier.is_active = False
        db.commit()
        db.refresh(supplier)
        return {"deleted": False, "supplier": schemas.SupplierOut.model_validate(
            _with_counts(db, [supplier], company_id)[0])}
    db.delete(supplier)
    db.commit()
    return {"deleted": True, "supplier": None}
