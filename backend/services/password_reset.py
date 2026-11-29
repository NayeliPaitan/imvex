"""Recuperacion de contrasena (HU-003, decisiones D-02 y D-26).

El token es aleatorio y de un solo uso; en la base solo se guarda su hash SHA-256. El token en claro solo existe
en el enlace del correo o, sin SMTP configurado, en la linea de log de respaldo (D-02).
"""
import hashlib
import logging
import os
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

import models

logger = logging.getLogger("imvex.auth")

TOKEN_TTL_MINUTES = 60
MAX_REQUESTS_PER_HOUR = 3
GENERIC_MESSAGE = "Si la cuenta existe, se enviaron instrucciones al correo registrado"
INVALID_MESSAGE = "Enlace inválido o vencido"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def find_user(db: Session, identifier: str) -> Optional[models.User]:
    ident = identifier.strip()
    return db.query(models.User).filter(
        or_(models.User.username == ident, func.lower(models.User.email) == ident.lower())
    ).first()


def _reset_link(token: str) -> str:
    base = (os.getenv("FRONTEND_URL") or "http://localhost:5173").rstrip("/")
    return f"{base}/reset-password?token={token}"


def _send_email(to: str, name: str, link: str) -> None:
    msg = EmailMessage()
    msg["Subject"] = "Recuperación de contraseña - IMVEX"
    msg["From"] = os.getenv("SMTP_FROM") or os.getenv("SMTP_USER") or "no-reply@imvex.local"
    msg["To"] = to
    msg.set_content(
        f"Hola {name},\n\n"
        "Recibimos una solicitud para restablecer tu contraseña. Abre el siguiente enlace "
        f"(vale {TOKEN_TTL_MINUTES} minutos y solo se puede usar una vez):\n\n{link}\n\n"
        "Si no fuiste tú, ignora este mensaje.\n"
    )
    port = int(os.getenv("SMTP_PORT") or 587)
    host = os.environ["SMTP_HOST"]
    smtp_user, smtp_password = os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD")
    if port == 465:
        server = smtplib.SMTP_SSL(host, port, timeout=15)
    else:
        server = smtplib.SMTP(host, port, timeout=15)
    with server:
        if port != 465:
            try:
                server.starttls()
            except smtplib.SMTPNotSupportedError:
                pass
        if smtp_user:
            server.login(smtp_user, smtp_password or "")
        server.send_message(msg)


def deliver_email(to: str, name: str, username: str, link: str) -> None:
    """Envio del correo (se ejecuta en segundo plano). Un fallo no revela nada ni filtra el token en el log."""
    try:
        _send_email(to, name, link)
    except Exception as exc:
        logger.error("No se pudo enviar el correo de recuperación a %s (%s)", username, type(exc).__name__)


def request_reset(db: Session, identifier: str) -> Optional[tuple]:
    """Crea el token (sincrono). Devuelve los datos del correo por enviar `(to, name, username, link)` solo si hay
    SMTP configurado; sin SMTP escribe el enlace en el log (D-02) y devuelve None. La respuesta de la API es siempre
    la misma."""
    user = find_user(db, identifier)
    if user is None or not user.is_active or not (user.email or "").strip():
        return None
    since = _now() - timedelta(hours=1)
    recent = db.query(func.count(models.PasswordResetToken.id)).filter(
        models.PasswordResetToken.user_id == user.id, models.PasswordResetToken.created_at > since).scalar()
    if recent >= MAX_REQUESTS_PER_HOUR:
        return None
    token = secrets.token_urlsafe(32)
    db.add(models.PasswordResetToken(
        user_id=user.id, token_hash=hash_token(token), expires_at=_now() + timedelta(minutes=TOKEN_TTL_MINUTES)))
    db.commit()
    link = _reset_link(token)
    if not os.getenv("SMTP_HOST"):
        logger.warning("Recuperación de contraseña (sin SMTP) para %s: %s", user.username, link)
        return None
    return user.email, user.full_name or user.username, user.username, link
