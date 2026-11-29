from fastapi import BackgroundTasks, APIRouter, Depends, HTTPException, status, UploadFile, File
from sqlalchemy.orm import Session
from datetime import timedelta
import base64

from database import get_db
import models, schemas
from imageutils import detect_image_type
from services import password_reset
from datetime import datetime, timezone
from auth import verify_password, create_access_token, get_current_user, get_password_hash, ACCESS_TOKEN_EXPIRE_MINUTES

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=schemas.Token)
def login(payload: schemas.LoginRequest, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.username == payload.username).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Usuario o contraseña incorrectos")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Usuario inactivo")
    token = create_access_token(
        {"sub": user.username, "role": user.role.value, "company_id": user.company_id},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    return schemas.Token(
        access_token=token, token_type="bearer",
        role=user.role.value, company_id=user.company_id,
        full_name=user.full_name or user.username,
        avatar_url=user.avatar_url,
    )


@router.get("/me", response_model=schemas.UserOut)
def me(current_user: models.User = Depends(get_current_user)):
    return current_user


@router.put("/profile", response_model=schemas.UserOut)
def update_profile(
    payload: schemas.ProfileUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    fields = payload.model_fields_set
    if payload.new_password:
        if not payload.current_password or not verify_password(payload.current_password, current_user.hashed_password):
            raise HTTPException(status_code=400, detail="La contraseña actual es incorrecta")
        current_user.hashed_password = get_password_hash(payload.new_password)
    if "full_name" in fields:
        current_user.full_name = payload.full_name
    if "avatar_url" in fields:
        current_user.avatar_url = payload.avatar_url
    db.commit()
    db.refresh(current_user)
    return current_user


@router.post("/avatar", response_model=schemas.UserOut)
async def upload_avatar(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    # Max 2MB
    contents = await file.read()
    if len(contents) > 2 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="La imagen no puede superar 2MB")

    # Detect type
    img_type = detect_image_type(contents)
    if img_type not in ("jpeg", "png", "gif", "webp"):
        raise HTTPException(status_code=400, detail="Formato no válido. Usa JPG, PNG o WEBP")

    # Store as base64 data URL
    b64 = base64.b64encode(contents).decode("utf-8")
    mime = "image/jpeg" if img_type == "jpeg" else f"image/{img_type}"
    data_url = f"data:{mime};base64,{b64}"

    current_user.avatar_url = data_url
    db.commit()
    db.refresh(current_user)
    return current_user


@router.post("/forgot-password")
def forgot_password(payload: schemas.ForgotPasswordRequest, background: BackgroundTasks, db: Session = Depends(get_db)):
    """HU-003: la respuesta es siempre la misma, exista o no la cuenta (D-26)."""
    pending = password_reset.request_reset(db, payload.identifier)
    if pending:  # el correo sale en segundo plano: la respuesta no espera al SMTP (no revela si hubo envio)
        background.add_task(password_reset.deliver_email, *pending)
    return {"message": password_reset.GENERIC_MESSAGE}


@router.post("/reset-password")
def reset_password(payload: schemas.ResetPasswordRequest, db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    T = models.PasswordResetToken
    row = db.query(T).filter(T.token_hash == password_reset.hash_token(payload.token)).first()
    if row is None or row.used_at is not None or row.expires_at <= now or not row.user or not row.user.is_active:
        raise HTTPException(status_code=400, detail=password_reset.INVALID_MESSAGE)
    # Uso unico, tambien ante solicitudes simultaneas: solo una gana el UPDATE condicionado
    claimed = db.query(T).filter(T.id == row.id, T.used_at.is_(None)).update(
        {T.used_at: now}, synchronize_session=False)
    if not claimed:
        db.rollback()
        raise HTTPException(status_code=400, detail=password_reset.INVALID_MESSAGE)
    row.user.hashed_password = get_password_hash(payload.new_password)
    # Invalida los demas tokens del usuario
    db.query(T).filter(T.user_id == row.user_id, T.used_at.is_(None)).update({T.used_at: now}, synchronize_session=False)
    db.commit()
    return {"message": "Contraseña actualizada. Ya puedes iniciar sesión"}
