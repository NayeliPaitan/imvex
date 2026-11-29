from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import models, schemas
from auth import get_company_id, require_roles
from database import get_db
from services.abc_runner import get_settings
from services.reorder_runner import safe_recalculate_company

router = APIRouter(
    prefix="/api/settings", tags=["settings"],
    dependencies=[Depends(require_roles(models.UserRole.company_admin))],
)

# Cambiar alguno de estos ajustes obliga a recalcular SS/ROP de todos los productos activos.
RECALC_FIELDS = ("service_level", "demand_window_days", "min_history_days")


def _out(settings: models.CompanySettings, recalculated=None) -> schemas.SettingsOut:
    out = schemas.SettingsOut.model_validate(settings)
    out.recalculated_products = recalculated
    return out


@router.get("", response_model=schemas.SettingsOut)
def read_settings(db: Session = Depends(get_db), company_id: int = Depends(get_company_id)):
    settings = get_settings(db, company_id)
    db.commit()
    return _out(settings)


@router.put("", response_model=schemas.SettingsOut)
def update_settings(
    payload: schemas.SettingsUpdate,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    settings = get_settings(db, company_id)
    data = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None}
    window = data.get("demand_window_days", settings.demand_window_days)
    min_history = data.get("min_history_days", settings.min_history_days)
    if min_history > window:
        raise HTTPException(
            status_code=422,
            detail="El mínimo de días de historial no puede ser mayor que la ventana de demanda",
        )
    changed_recalc = False
    for key, value in data.items():
        if getattr(settings, key) != value:
            if key in RECALC_FIELDS:
                changed_recalc = True
            setattr(settings, key, value)
    db.commit()
    recalculated = safe_recalculate_company(db, company_id) if changed_recalc else None
    db.refresh(settings)
    return _out(settings, recalculated)
