"""Sprint 1 - HU-001: inicio de sesión con token JWT."""
from datetime import timedelta

from jose import jwt

import auth
import models
from auth import create_access_token

LOGIN = "/api/auth/login"


def test_expiracion_por_defecto_480_minutos():
    """Sin variable de entorno, el valor por defecto del código es 480 minutos."""
    import os
    import subprocess
    import sys
    from pathlib import Path
    env = {k: v for k, v in os.environ.items() if k != "ACCESS_TOKEN_EXPIRE_MINUTES"}
    backend = Path(__file__).resolve().parent.parent
    out = subprocess.run(
        [sys.executable, "-c", "import auth; print(auth.ACCESS_TOKEN_EXPIRE_MINUTES)"],
        cwd=backend, env=env, capture_output=True, text=True, check=True,
    )
    assert out.stdout.strip() == "480"


def test_login_valido_devuelve_token_con_rol_y_empresa(client, admin_a, company_a):
    r = client.post(LOGIN, json={"username": "admin_a", "password": "pass1234"})
    assert r.status_code == 200
    body = r.json()
    assert body["role"] == "company_admin" and body["company_id"] == company_a.id
    claims = jwt.decode(body["access_token"], auth.SECRET_KEY, algorithms=[auth.ALGORITHM])
    assert claims["sub"] == "admin_a"
    assert claims["role"] == "company_admin"
    assert claims["company_id"] == company_a.id
    assert "exp" in claims


def test_token_superadmin_sin_empresa(client, superadmin):
    r = client.post(LOGIN, json={"username": "superadmin_t", "password": "pass1234"})
    claims = jwt.decode(r.json()["access_token"], auth.SECRET_KEY, algorithms=[auth.ALGORITHM])
    assert claims["role"] == "superadmin" and claims["company_id"] is None


def test_credenciales_invalidas_401(client, admin_a):
    assert client.post(LOGIN, json={"username": "admin_a", "password": "mala"}).status_code == 401
    assert client.post(LOGIN, json={"username": "nadie", "password": "pass1234"}).status_code == 401


def test_usuario_inactivo_403_exacto(client, db, admin_a):
    admin_a.is_active = False
    db.commit()
    r = client.post(LOGIN, json={"username": "admin_a", "password": "pass1234"})
    assert r.status_code == 403
    assert r.json()["detail"] == "Usuario inactivo"


def test_token_vencido_401(client, admin_a):
    token = create_access_token({"sub": "admin_a"}, expires_delta=timedelta(minutes=-1))
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


def test_token_manipulado_401(client, admin_a, auth_headers):
    token = auth_headers(admin_a)["Authorization"].split()[1]
    tampered = token[:-3] + ("AAA" if not token.endswith("AAA") else "BBB")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {tampered}"}).status_code == 401
    forged = jwt.encode({"sub": "admin_a"}, "otra-clave", algorithm=auth.ALGORITHM)
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_rol_de_la_base_manda_sobre_el_del_token(client, db, cashier_a):
    token = create_access_token({"sub": "cashier_a", "role": "company_admin", "company_id": cashier_a.company_id})
    h = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/auth/me", headers=h).json()["role"] == "company_user"
    assert client.get("/api/company/users", headers=h).status_code == 403


def test_me_devuelve_usuario_actual(client, auth_headers, admin_a):
    r = client.get("/api/auth/me", headers=auth_headers(admin_a))
    assert r.status_code == 200 and r.json()["username"] == "admin_a"


# --- PUT /api/auth/profile ----------------------------------------------------

def test_cambiar_password_con_actual_correcta(client, auth_headers, admin_a):
    r = client.put("/api/auth/profile", headers=auth_headers(admin_a),
                   json={"current_password": "pass1234", "new_password": "nueva-clave-99"})
    assert r.status_code == 200
    assert client.post(LOGIN, json={"username": "admin_a", "password": "nueva-clave-99"}).status_code == 200
    assert client.post(LOGIN, json={"username": "admin_a", "password": "pass1234"}).status_code == 401


def test_cambiar_password_actual_incorrecta_400(client, auth_headers, admin_a):
    r = client.put("/api/auth/profile", headers=auth_headers(admin_a),
                   json={"current_password": "incorrecta", "new_password": "nueva-clave-99"})
    assert r.status_code == 400
    assert client.post(LOGIN, json={"username": "admin_a", "password": "pass1234"}).status_code == 200


def test_cambiar_password_sin_actual_400(client, auth_headers, admin_a):
    r = client.put("/api/auth/profile", headers=auth_headers(admin_a), json={"new_password": "nueva-clave-99"})
    assert r.status_code == 400


def test_password_nueva_corta_422(client, auth_headers, admin_a):
    r = client.put("/api/auth/profile", headers=auth_headers(admin_a),
                   json={"current_password": "pass1234", "new_password": "corta"})
    assert r.status_code == 422


def test_password_nueva_muy_larga_422(client, auth_headers, admin_a):
    r = client.put("/api/auth/profile", headers=auth_headers(admin_a),
                   json={"current_password": "pass1234", "new_password": "x" * 73})
    assert r.status_code == 422


def test_password_72_caracteres_aceptada(client, auth_headers, admin_a):
    r = client.put("/api/auth/profile", headers=auth_headers(admin_a),
                   json={"current_password": "pass1234", "new_password": "x" * 72})
    assert r.status_code == 200


def test_actualizar_nombre_sin_tocar_password(client, auth_headers, admin_a):
    r = client.put("/api/auth/profile", headers=auth_headers(admin_a), json={"full_name": "Nuevo Nombre"})
    assert r.status_code == 200 and r.json()["full_name"] == "Nuevo Nombre"
    assert client.post(LOGIN, json={"username": "admin_a", "password": "pass1234"}).status_code == 200


def test_profile_ignora_campos_privilegiados(client, auth_headers, db, cashier_a):
    r = client.put("/api/auth/profile", headers=auth_headers(cashier_a),
                   json={"role": "superadmin", "is_active": False, "company_id": 999})
    assert r.status_code == 200
    db.expire_all()
    u = db.get(models.User, cashier_a.id)
    assert u.role == models.UserRole.company_user and u.is_active
