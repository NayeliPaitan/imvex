from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload
from typing import List, Optional

from database import get_db
import models, schemas
from auth import require_roles, get_company_id

router = APIRouter(prefix="/api/products", tags=["products"])

R = models.UserRole
# Lectura: el POS también necesita el catálogo. Escritura: administración de inventario.
READ_ROLES = (R.company_admin, R.inventory_manager, R.company_user)
WRITE_ROLES = (R.company_admin, R.inventory_manager)


def _validate_category(db: Session, category_id: Optional[int], company_id: int):
    """La categoría debe pertenecer a la empresa del usuario."""
    if category_id is None:
        return
    exists = db.query(models.Category.id).filter(
        models.Category.id == category_id,
        models.Category.company_id == company_id,
    ).first()
    if not exists:
        raise HTTPException(status_code=400, detail="La categoría no existe en tu empresa")


@router.get("", response_model=List[schemas.ProductOut], dependencies=[Depends(require_roles(*READ_ROLES))])
def list_products(
    category_id: Optional[int] = None,
    search: Optional[str] = None,
    low_stock: Optional[bool] = None,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    q = db.query(models.Product).options(joinedload(models.Product.category)).filter(
        models.Product.company_id == company_id,
        models.Product.is_active == True,
    )
    if category_id:
        q = q.filter(models.Product.category_id == category_id)
    if search:
        q = q.filter(models.Product.name.ilike(f"%{search}%"))
    if low_stock:
        q = q.filter(models.Product.stock <= models.Product.stock_minimum)
    return q.order_by(models.Product.name).all()


@router.post("", response_model=schemas.ProductOut, status_code=201,
             dependencies=[Depends(require_roles(*WRITE_ROLES))])
def create_product(
    payload: schemas.ProductCreate,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    _validate_category(db, payload.category_id, company_id)
    product = models.Product(company_id=company_id, **payload.model_dump())
    db.add(product)
    db.commit()
    db.refresh(product)
    return product


@router.get("/{product_id}", response_model=schemas.ProductOut,
            dependencies=[Depends(require_roles(*READ_ROLES))])
def get_product(
    product_id: int,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    product = db.query(models.Product).options(joinedload(models.Product.category)).filter(
        models.Product.id == product_id,
        models.Product.company_id == company_id,
        models.Product.is_active == True,
    ).first()
    if not product:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    return product


@router.put("/{product_id}", response_model=schemas.ProductOut,
            dependencies=[Depends(require_roles(*WRITE_ROLES))])
def update_product(
    product_id: int,
    payload: schemas.ProductUpdate,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    product = db.query(models.Product).filter(
        models.Product.id == product_id,
        models.Product.company_id == company_id,
    ).first()
    if not product:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    data = payload.model_dump(exclude_unset=True)
    if data.get("category_id") is not None:
        _validate_category(db, data["category_id"], company_id)
    for key, value in data.items():
        setattr(product, key, value)
    db.commit()
    db.refresh(product)
    return product


@router.delete("/{product_id}", status_code=204,
               dependencies=[Depends(require_roles(*WRITE_ROLES))])
def delete_product(
    product_id: int,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    product = db.query(models.Product).filter(
        models.Product.id == product_id,
        models.Product.company_id == company_id,
    ).first()
    if not product:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    product.is_active = False
    db.commit()
