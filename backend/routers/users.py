"""Gestión de usuarios de la propia empresa por su Administradora (HU-002)."""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db
import models, schemas
from auth import require_roles, get_current_user, get_password_hash

router = APIRouter(
    prefix="/api/company/users",
    tags=["company-users"],
    dependencies=[Depends(require_roles(models.UserRole.company_admin))],
)


def _get_user(db: Session, user_id: int, company_id: int) -> models.User:
    """Usuario de la empresa del token; si es de otra empresa responde 404 (no revela su existencia)."""
    user = db.query(models.User).filter(
        models.User.id == user_id,
        models.User.company_id == company_id,
    ).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    return user


def _email_taken(db: Session, email: str, exclude_id: Optional[int] = None) -> bool:
    q = db.query(models.User.id).filter(func.lower(models.User.email) == email.lower())
    if exclude_id is not None:
        q = q.filter(models.User.id != exclude_id)
    return q.first() is not None


@router.get("", response_model=List[schemas.UserOut])
def list_users(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    return db.query(models.User).filter(
        models.User.company_id == current_user.company_id
    ).order_by(models.User.full_name, models.User.username).all()


@router.post("", response_model=schemas.UserOut, status_code=201)
def create_user(
    payload: schemas.CompanyUserCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if db.query(models.User.id).filter(func.lower(models.User.username) == payload.username.lower()).first():
        raise HTTPException(status_code=409, detail="El nombre de usuario ya existe")
    if _email_taken(db, payload.email):
        raise HTTPException(status_code=409, detail="El correo electrónico ya está registrado")
    user = models.User(
        company_id=current_user.company_id,  # siempre la empresa del token
        username=payload.username,
        email=payload.email,
        full_name=payload.full_name,
        hashed_password=get_password_hash(payload.password),
        role=payload.role,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="El usuario o el correo ya existen")
    db.refresh(user)
    return user


@router.put("/{user_id}", response_model=schemas.UserOut)
def update_user(
    user_id: int,
    payload: schemas.CompanyUserUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    user = _get_user(db, user_id, current_user.company_id)
    data = payload.model_dump(exclude_unset=True)
    # Un null explícito en campos obligatorios se ignora
    for key in ("role", "is_active", "email"):
        if key in data and data[key] is None:
            data.pop(key)
    is_self = user.id == current_user.id
    if is_self and data.get("is_active") is False:
        raise HTTPException(status_code=400, detail="No puedes desactivar tu propia cuenta")
    if is_self and "role" in data and data["role"] != models.UserRole.company_admin:
        raise HTTPException(status_code=400, detail="No puedes quitarte tu propio rol de administradora")
    if "email" in data and _email_taken(db, data["email"], exclude_id=user.id):
        raise HTTPException(status_code=409, detail="El correo electrónico ya está registrado")
    for key, value in data.items():
        setattr(user, key, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="El correo electrónico ya está registrado")
    db.refresh(user)
    return user


@router.post("/{user_id}/reset-password", status_code=204)
def reset_password(
    user_id: int,
    payload: schemas.PasswordReset,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    user = _get_user(db, user_id, current_user.company_id)
    user.hashed_password = get_password_hash(payload.new_password)
    db.commit()
