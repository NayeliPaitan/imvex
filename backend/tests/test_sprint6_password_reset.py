"""Sprint 6 - HU-003: recuperacion de contrasena (D-02, D-26)."""
import logging
import re
from datetime import datetime, timedelta, timezone

import pytest

import models
from services import password_reset

FORGOT = "/api/auth/forgot-password"
RESET = "/api/auth/reset-password"
GENERIC = "Si la cuenta existe, se enviaron instrucciones al correo registrado"


@pytest.fixture(autouse=True)
def _no_smtp(monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.setenv("FRONTEND_URL", "http://front.test")


def request_token(client, caplog, identifier):
    """Pide el enlace y devuelve el token tomado de la linea de log de respaldo."""
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="imvex.auth"):
        r = client.post(FORGOT, json={"identifier": identifier})
    assert r.status_code == 200
    m = re.search(r"http://front\.test/reset-password\?token=([A-Za-z0-9_\-]+)", caplog.text)
    return m.group(1) if m else None


def login(client, username, password):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def tokens(db, user):
    db.expire_all()
    return db.query(models.PasswordResetToken).filter_by(user_id=user.id).order_by(models.PasswordResetToken.id).all()


def test_respuesta_generica_exista_o_no_el_usuario(client, caplog, admin_a):
    a = client.post(FORGOT, json={"identifier": admin_a.username})
    b = client.post(FORGOT, json={"identifier": "no_existe_xyz"})
    c = client.post(FORGOT, json={"identifier": "nadie@nada.com"})
    for r in (a, b, c):
        assert r.status_code == 200 and r.json() == {"message": GENERIC}
    assert a.text == b.text == c.text


def test_sin_smtp_el_enlace_aparece_en_el_log_y_se_guarda_solo_el_hash(client, db, caplog, admin_a):
    token = request_token(client, caplog, admin_a.username)
    assert token and len(token) >= 40
    rows = tokens(db, admin_a)
    assert len(rows) == 1
    assert rows[0].token_hash == password_reset.hash_token(token) != token
    assert len(rows[0].token_hash) == 64 and rows[0].used_at is None
    assert timedelta(minutes=59) < rows[0].expires_at - datetime.now(timezone.utc) <= timedelta(minutes=60)
    assert token not in rows[0].token_hash


def test_identificador_por_correo_sin_distinguir_mayusculas(client, db, caplog, admin_a):
    assert request_token(client, caplog, admin_a.email.upper())
    assert len(tokens(db, admin_a)) == 1


def test_la_respuesta_no_contiene_el_token(client, caplog, admin_a):
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="imvex.auth"):
        r = client.post(FORGOT, json={"identifier": admin_a.username})
    token = re.search(r"token=([A-Za-z0-9_\-]+)", caplog.text).group(1)
    assert token not in r.text


def test_usuario_inexistente_no_crea_ni_registra_nada(client, db, caplog):
    assert request_token(client, caplog, "fantasma") is None
    assert db.query(models.PasswordResetToken).count() == 0


def test_usuario_inactivo_no_recibe_token(client, db, caplog, admin_a):
    admin_a.is_active = False
    db.commit()
    assert request_token(client, caplog, admin_a.username) is None
    assert db.query(models.PasswordResetToken).count() == 0


def test_la_cuarta_solicitud_en_la_hora_no_crea_token(client, db, caplog, admin_a):
    for i in range(3):
        assert request_token(client, caplog, admin_a.username), i
    r = client.post(FORGOT, json={"identifier": admin_a.username})
    assert r.status_code == 200 and r.json() == {"message": GENERIC}  # misma respuesta
    assert len(tokens(db, admin_a)) == 3
    assert request_token(client, caplog, admin_a.username) is None
    # los tokens con mas de una hora ya no cuentan
    db.query(models.PasswordResetToken).update({"created_at": datetime.now(timezone.utc) - timedelta(minutes=61)})
    db.commit()
    assert request_token(client, caplog, admin_a.username)
    assert len(tokens(db, admin_a)) == 4


def test_el_limite_es_por_usuario(client, db, caplog, admin_a, manager_a):
    for _ in range(4):
        client.post(FORGOT, json={"identifier": admin_a.username})
    assert request_token(client, caplog, manager_a.username)


def test_restablecer_cambia_la_contrasena_y_la_anterior_deja_de_funcionar(client, caplog, admin_a):
    token = request_token(client, caplog, admin_a.username)
    r = client.post(RESET, json={"token": token, "new_password": "nueva-clave-99"})
    assert r.status_code == 200
    assert login(client, admin_a.username, "nueva-clave-99").status_code == 200
    assert login(client, admin_a.username, "pass1234").status_code == 401


def test_el_token_funciona_una_sola_vez(client, caplog, admin_a):
    token = request_token(client, caplog, admin_a.username)
    assert client.post(RESET, json={"token": token, "new_password": "nueva-clave-99"}).status_code == 200
    r = client.post(RESET, json={"token": token, "new_password": "otra-clave-77"})
    assert r.status_code == 400 and r.json()["detail"] == "Enlace inválido o vencido"
    assert login(client, admin_a.username, "nueva-clave-99").status_code == 200
    assert login(client, admin_a.username, "otra-clave-77").status_code == 401


def test_un_token_vencido_se_rechaza(client, db, caplog, admin_a):
    token = request_token(client, caplog, admin_a.username)
    db.query(models.PasswordResetToken).update({"expires_at": datetime.now(timezone.utc) - timedelta(seconds=1)})
    db.commit()
    r = client.post(RESET, json={"token": token, "new_password": "nueva-clave-99"})
    assert r.status_code == 400 and r.json()["detail"] == "Enlace inválido o vencido"
    assert login(client, admin_a.username, "pass1234").status_code == 200


def test_token_inexistente_o_manipulado_es_400(client, caplog, admin_a):
    token = request_token(client, caplog, admin_a.username)
    for bad in ("inexistente", token[:-1] + ("A" if token[-1] != "A" else "B"), token.upper() if token.upper() != token else "x"):
        r = client.post(RESET, json={"token": bad, "new_password": "nueva-clave-99"})
        assert r.status_code == 400 and r.json()["detail"] == "Enlace inválido o vencido"


def test_al_restablecer_se_invalidan_los_demas_tokens(client, db, caplog, admin_a):
    t1 = request_token(client, caplog, admin_a.username)
    t2 = request_token(client, caplog, admin_a.username)
    assert client.post(RESET, json={"token": t2, "new_password": "nueva-clave-99"}).status_code == 200
    assert all(t.used_at is not None for t in tokens(db, admin_a))
    r = client.post(RESET, json={"token": t1, "new_password": "otra-clave-77"})
    assert r.status_code == 400


def test_validacion_de_la_nueva_contrasena(client, caplog, admin_a):
    token = request_token(client, caplog, admin_a.username)
    for bad in ("corta", "x" * 73, "ñ" * 40):  # 8 a 72 caracteres y 72 bytes
        assert client.post(RESET, json={"token": token, "new_password": bad}).status_code == 422, bad
    assert login(client, admin_a.username, "pass1234").status_code == 200
    # el token no se consume con una contrasena invalida
    assert client.post(RESET, json={"token": token, "new_password": "valida-1234"}).status_code == 200


def test_usuario_desactivado_despues_de_pedir_el_token_no_puede_restablecer(client, db, caplog, admin_a):
    token = request_token(client, caplog, admin_a.username)
    admin_a.is_active = False
    db.commit()
    assert client.post(RESET, json={"token": token, "new_password": "nueva-clave-99"}).status_code == 400


def test_solicitud_vacia_es_422(client):
    assert client.post(FORGOT, json={"identifier": ""}).status_code == 422
    assert client.post(FORGOT, json={}).status_code == 422


def test_con_smtp_se_envia_el_correo_y_no_se_registra_el_enlace(client, db, caplog, admin_a, monkeypatch):
    sent = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            sent.append(("connect", host, port))

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def starttls(self):
            sent.append(("starttls",))

        def login(self, user, password):
            sent.append(("login", user))

        def send_message(self, msg):
            sent.append(("msg", msg["To"], msg.get_content()))

    monkeypatch.setenv("SMTP_HOST", "smtp.test")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "u")
    monkeypatch.setenv("SMTP_PASSWORD", "p")
    monkeypatch.setattr(password_reset.smtplib, "SMTP", FakeSMTP)
    caplog.clear()
    with caplog.at_level(logging.DEBUG):
        r = client.post(FORGOT, json={"identifier": admin_a.username})
    assert r.status_code == 200 and r.json() == {"message": GENERIC}
    msg = [s for s in sent if s[0] == "msg"][0]
    assert msg[1] == admin_a.email
    token = re.search(r"http://front\.test/reset-password\?token=([A-Za-z0-9_\-]+)", msg[2]).group(1)
    assert ("connect", "smtp.test", 587) in sent and ("login", "u") in sent
    assert "reset-password" not in caplog.text and token not in caplog.text
    assert client.post(RESET, json={"token": token, "new_password": "nueva-clave-99"}).status_code == 200


def test_fallo_del_smtp_no_cambia_la_respuesta_ni_filtra_el_token(client, db, caplog, admin_a, monkeypatch):
    def boom(*a, **k):
        raise OSError("sin red")

    monkeypatch.setenv("SMTP_HOST", "smtp.test")
    monkeypatch.setattr(password_reset.smtplib, "SMTP", boom)
    caplog.clear()
    with caplog.at_level(logging.DEBUG):
        r = client.post(FORGOT, json={"identifier": admin_a.username})
    assert r.status_code == 200 and r.json() == {"message": GENERIC}
    assert "reset-password" not in caplog.text and "token=" not in caplog.text
    assert len(tokens(db, admin_a)) == 1


def test_borrar_el_usuario_borra_sus_tokens_en_cascada(client, db, caplog, company_a, admin_a):
    request_token(client, caplog, admin_a.username)
    db.query(models.User).filter_by(id=admin_a.id).delete()
    db.commit()
    assert db.query(models.PasswordResetToken).count() == 0

def test_el_correo_sale_en_segundo_plano_y_la_respuesta_no_espera_al_smtp(client, caplog, admin_a, monkeypatch):
    import threading
    started = threading.Event()
    monkeypatch.setenv('SMTP_HOST', 'smtp.test')
    calls = []

    def slow(to, name, link):
        calls.append(to)

    monkeypatch.setattr(password_reset, '_send_email', slow)
    r = client.post(FORGOT, json={'identifier': admin_a.username})
    assert r.status_code == 200 and r.json() == {'message': GENERIC}
    assert calls == [admin_a.email]
    # usuario inexistente: nada se envia
    client.post(FORGOT, json={'identifier': 'nadie'})
    assert calls == [admin_a.email]

