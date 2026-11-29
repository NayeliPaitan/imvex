import hashlib
from collections import OrderedDict
from datetime import datetime
from decimal import Decimal
from typing import Optional

import pytz
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy import func
from sqlalchemy.orm import Session

import models
from auth import get_company_id, get_current_user, require_roles
from database import get_db
from services import sales_import as si
from services.reorder_runner import safe_recalculate
from timeutils import _tz

R = models.UserRole
router = APIRouter(
    prefix="/api/imports/sales", tags=["imports"],
    dependencies=[Depends(require_roles(R.company_admin))],
)

PREVIEW_LIMIT = 50


def _read_upload(file: UploadFile) -> bytes:
    content = file.file.read(si.MAX_BYTES + 1)
    return content


def _parse(db: Session, company_id: int, file: UploadFile):
    content = _read_upload(file)
    try:
        records = si.read_rows(file.filename, content)
    except si.ImportFileError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)
    products = db.query(models.Product).filter(models.Product.company_id == company_id).all()
    by_code = {p.code.lower(): p for p in products if p.code}
    return content, si.validate_rows(records, by_code)


def _batch_out(b: models.SalesImport, sales_count: int = 0) -> dict:
    return {
        "id": b.id,
        "filename": b.filename,
        "rows_total": b.rows_total,
        "rows_imported": b.rows_imported,
        "rows_rejected": b.rows_rejected,
        "status": b.status,
        "created_at": b.created_at.isoformat() if b.created_at else None,
        "user_name": (b.user.full_name or b.user.username) if b.user else None,
        "sales_count": sales_count,
    }


def _group_sales(valid):
    """Agrupa por (fecha, documento); sin documento, cada fila es una venta."""
    groups = OrderedDict()
    for v in valid:
        key = (v.date, v.document) if v.document else (v.date, f"__row{v.row}")
        groups.setdefault(key, []).append(v)
    return groups


@router.get("/template")
def template(format: str = Query("csv", pattern="^(csv|xlsx)$")):
    data = si.build_template(format)
    media = ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
             if format == "xlsx" else "text/csv; charset=utf-8")
    return Response(content=data, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="plantilla_historial_ventas.{format}"'})


@router.post("/preview")
def preview(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    content, res = _parse(db, company_id, file)
    file_hash = hashlib.sha256(content).hexdigest()
    already = db.query(models.SalesImport.id).filter(
        models.SalesImport.company_id == company_id,
        models.SalesImport.file_hash == file_hash,
        models.SalesImport.status == "completed",
    ).first() is not None
    return {
        "filename": file.filename,
        "rows_total": res.rows_total,
        "rows_valid": len(res.valid),
        "rows_rejected": len(res.rejected),
        "sales_count": len(_group_sales(res.valid)),
        "already_imported": already,
        "valid_preview": [
            {"row": v.row, "fecha": v.date.isoformat(), "codigo": v.code, "producto": v.product_name,
             "cantidad": v.quantity, "precio_unitario": float(v.unit_price), "documento": v.document}
            for v in res.valid[:PREVIEW_LIMIT]
        ],
        "rejected": res.rejected,
    }


def import_sales_file(db: Session, company_id: int, user_id: int, filename: str, content: bytes) -> dict:
    """Crea un lote importado a partir del contenido del archivo (mecanismo común del endpoint y del script de demo)."""
    try:
        records = si.read_rows(filename, content)
    except si.ImportFileError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)
    products = db.query(models.Product).filter(models.Product.company_id == company_id).all()
    by_code = {p.code.lower(): p for p in products if p.code}
    res = si.validate_rows(records, by_code)
    file_hash = hashlib.sha256(content).hexdigest()
    if db.query(models.SalesImport.id).filter(
        models.SalesImport.company_id == company_id,
        models.SalesImport.file_hash == file_hash,
        models.SalesImport.status == "completed",
    ).first():
        raise HTTPException(status_code=409, detail="Este archivo ya fue importado. Revierte el lote anterior para volver a cargarlo.")
    if not res.valid:
        raise HTTPException(status_code=400, detail="El archivo no tiene filas válidas para importar")

    batch = models.SalesImport(
        company_id=company_id, user_id=user_id,
        filename=(filename or "archivo")[:255], file_hash=file_hash,
        rows_total=res.rows_total, rows_imported=len(res.valid), rows_rejected=len(res.rejected),
        status="completed",
    )
    db.add(batch)
    db.flush()

    groups = _group_sales(res.valid)
    tz = _tz()
    for (d, doc), rows in groups.items():
        # 12:00 hora de Lima del día de la venta
        sale_date = tz.localize(datetime(d.year, d.month, d.day, 12, 0)).astimezone(pytz.utc)
        items = [(v.product_id, v.quantity, v.unit_price, v.unit_price * v.quantity) for v in rows]
        note = f"Historial importado ({batch.filename})"
        if rows[0].document:
            note += f" - Documento {rows[0].document}"
        sale = models.Sale(
            company_id=company_id, user_id=user_id, sale_date=sale_date,
            total_amount=sum((i[3] for i in items), Decimal("0")), discount=Decimal("0"),
            payment_method="efectivo", notes=note, status="completed",
            source="import", import_id=batch.id,
        )
        db.add(sale)
        db.flush()
        for product_id, qty, price, subtotal in items:
            db.add(models.SaleItem(sale_id=sale.id, product_id=product_id, quantity=qty,
                                   unit_price=price, subtotal=subtotal))
    db.commit()
    safe_recalculate(db, company_id, {v.product_id for v in res.valid})  # T6
    db.refresh(batch)
    out = _batch_out(batch, sales_count=len(groups))
    out["rejected"] = res.rejected
    return out


@router.post("", status_code=201)
def confirm_import(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
    current_user: models.User = Depends(get_current_user),
):
    content = _read_upload(file)
    return import_sales_file(db, company_id, current_user.id, file.filename, content)


@router.get("")
def list_batches(
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    batches = (
        db.query(models.SalesImport)
        .filter(models.SalesImport.company_id == company_id)
        .order_by(models.SalesImport.created_at.desc(), models.SalesImport.id.desc())
        .all()
    )
    counts = dict(
        db.query(models.Sale.import_id, func.count(models.Sale.id))
        .filter(models.Sale.company_id == company_id, models.Sale.import_id.isnot(None))
        .group_by(models.Sale.import_id).all()
    )
    return [_batch_out(b, counts.get(b.id, 0)) for b in batches]


@router.delete("/{batch_id}")
def revert_batch(
    batch_id: int,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    batch = db.query(models.SalesImport).filter(
        models.SalesImport.id == batch_id, models.SalesImport.company_id == company_id,
    ).with_for_update().first()
    if not batch:
        raise HTTPException(status_code=404, detail="Lote no encontrado")
    if batch.status == "reverted":
        raise HTTPException(status_code=409, detail="El lote ya fue revertido")
    sale_ids = [s for (s,) in db.query(models.Sale.id).filter(
        models.Sale.company_id == company_id, models.Sale.import_id == batch.id,
        models.Sale.source == "import",
    ).all()]
    product_ids = set()
    if sale_ids:
        product_ids = {pid for (pid,) in db.query(models.SaleItem.product_id).filter(
            models.SaleItem.sale_id.in_(sale_ids)).distinct().all()}
        db.query(models.SaleItem).filter(models.SaleItem.sale_id.in_(sale_ids)).delete(synchronize_session=False)
        db.query(models.Sale).filter(models.Sale.id.in_(sale_ids)).delete(synchronize_session=False)
    batch.status = "reverted"
    db.commit()
    safe_recalculate(db, company_id, product_ids)  # T6
    db.refresh(batch)
    return _batch_out(batch, 0)
