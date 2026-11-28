"""Sprint 1 - HU-002: gestión de usuarios por la administradora de la empresa."""
import pytest

import models

URL = "/api/company/users"
LOGIN = "/api/auth/login"


def _new(**kw):
    body = {"username": "nuevo", "email": "nuevo@test.com", "full_name": "Nuevo", "password": "clave-1234",
            "role": "company_user"}
    body.update(kw)
    return body


def test_listar_solo_usuarios_de_mi_empresa(client, auth_headers, admin_a, manager_a, cashier_a, admin_b, superadmin):
    r = client.get(URL, headers=auth_headers(admin_a))
    assert r.status_code == 200
    assert {u["username"] for u in r.json()} == {"admin_a", "manager_a", "cashier_a"}
    assert all("hashed_password" not in u for u in r.json())


def test_crear_usuario_en_mi_empresa(client, auth_headers, admin_a, company_a):
    r = client.post(URL, headers=auth_headers(admin_a), json=_new(role="inventory_manager"))
    assert r.status_code == 201
    assert r.json()["company_id"] == company_a.id and r.json()["role"] == "inventory_manager"
    assert client.post(LOGIN, json={"username": "nuevo", "password": "clave-1234"}).status_code == 200


def test_crear_ignora_company_id_del_cuerpo(client, auth_headers, admin_a, company_a, company_b):
    r = client.post(URL, headers=auth_headers(admin_a), json=_new(company_id=company_b.id))
    assert r.status_code == 201 and r.json()["company_id"] == company_a.id


@pytest.mark.parametrize("role", ["company_admin", "inventory_manager", "company_user"])
def test_roles_asignables(client, auth_headers, admin_a, role):
    r = client.post(URL, headers=auth_headers(admin_a), json=_new(role=role))
    assert r.status_code == 201 and r.json()["role"] == role


def test_asignar_superadmin_al_crear_422(client, auth_headers, admin_a):
    assert client.post(URL, headers=auth_headers(admin_a), json=_new(role="superadmin")).status_code == 422


def test_asignar_superadmin_al_editar_422(client, auth_headers, admin_a, cashier_a):
    r = client.put(f"{URL}/{cashier_a.id}", headers=auth_headers(admin_a), json={"role": "superadmin"})
    assert r.status_code == 422


def test_rol_invalido_422(client, auth_headers, admin_a):
    assert client.post(URL, headers=auth_headers(admin_a), json=_new(role="dios")).status_code == 422


def test_username_duplicado_409(client, auth_headers, admin_a, cashier_a):
    r = client.post(URL, headers=auth_headers(admin_a), json=_new(username="cashier_a"))
    assert r.status_code == 409


def test_username_duplicado_en_otra_empresa_409(client, auth_headers, admin_a, admin_b):
    assert client.post(URL, headers=auth_headers(admin_a), json=_new(username="admin_b")).status_code == 409


def test_correo_duplicado_409(client, auth_headers, admin_a, cashier_a):
    r = client.post(URL, headers=auth_headers(admin_a), json=_new(email="CASHIER_A@test.com"))
    assert r.status_code == 409


def test_editar_a_correo_existente_409(client, auth_headers, admin_a, cashier_a, manager_a):
    r = client.put(f"{URL}/{cashier_a.id}", headers=auth_headers(admin_a), json={"email": "manager_a@test.com"})
    assert r.status_code == 409


@pytest.mark.parametrize("pwd", ["corta", "x" * 73])
def test_password_longitud_invalida_422(client, auth_headers, admin_a, pwd):
    assert client.post(URL, headers=auth_headers(admin_a), json=_new(password=pwd)).status_code == 422


def test_editar_nombre_correo_rol_y_estado(client, auth_headers, admin_a, cashier_a):
    r = client.put(f"{URL}/{cashier_a.id}", headers=auth_headers(admin_a),
                   json={"full_name": "Ana", "email": "ana@test.com", "role": "inventory_manager", "is_active": False})
    assert r.status_code == 200
    b = r.json()
    assert (b["full_name"], b["email"], b["role"], b["is_active"]) == ("Ana", "ana@test.com", "inventory_manager", False)


def test_no_puede_editar_usuario_de_otra_empresa_404(client, auth_headers, db, admin_a, admin_b):
    r = client.put(f"{URL}/{admin_b.id}", headers=auth_headers(admin_a), json={"full_name": "Hack"})
    assert r.status_code == 404
    db.expire_all()
    assert db.get(models.User, admin_b.id).full_name == "admin_b"


def test_no_ve_usuarios_de_otra_empresa(client, auth_headers, admin_a, admin_b):
    assert "admin_b" not in {u["username"] for u in client.get(URL, headers=auth_headers(admin_a)).json()}


def test_crear_usuario_no_afecta_empresa_b(client, auth_headers, admin_a, admin_b):
    client.post(URL, headers=auth_headers(admin_a), json=_new())
    assert "nuevo" not in {u["username"] for u in client.get(URL, headers=auth_headers(admin_b)).json()}


def test_reset_password_otra_empresa_404(client, auth_headers, admin_a, admin_b):
    r = client.post(f"{URL}/{admin_b.id}/reset-password", headers=auth_headers(admin_a),
                    json={"new_password": "otra-clave-1"})
    assert r.status_code == 404


def test_no_puede_gestionar_superadmin(client, auth_headers, admin_a, superadmin):
    assert client.put(f"{URL}/{superadmin.id}", headers=auth_headers(admin_a), json={"full_name": "x"}).status_code == 404


def test_desactivarse_a_si_misma_400(client, auth_headers, db, admin_a):
    r = client.put(f"{URL}/{admin_a.id}", headers=auth_headers(admin_a), json={"is_active": False})
    assert r.status_code == 400
    db.expire_all()
    assert db.get(models.User, admin_a.id).is_active


def test_quitarse_el_rol_de_administradora_400(client, auth_headers, db, admin_a):
    r = client.put(f"{URL}/{admin_a.id}", headers=auth_headers(admin_a), json={"role": "company_user"})
    assert r.status_code == 400
    db.expire_all()
    assert db.get(models.User, admin_a.id).role == models.UserRole.company_admin


def test_puede_editar_su_propio_nombre(client, auth_headers, admin_a):
    r = client.put(f"{URL}/{admin_a.id}", headers=auth_headers(admin_a),
                   json={"full_name": "Otra", "role": "company_admin", "is_active": True})
    assert r.status_code == 200 and r.json()["full_name"] == "Otra"


def test_usuario_desactivado_no_inicia_sesion_403(client, auth_headers, admin_a, cashier_a):
    assert client.put(f"{URL}/{cashier_a.id}", headers=auth_headers(admin_a),
                      json={"is_active": False}).status_code == 200
    r = client.post(LOGIN, json={"username": "cashier_a", "password": "pass1234"})
    assert r.status_code == 403


def test_usuario_desactivado_conserva_historial_y_puede_reactivarse(client, auth_headers, db, admin_a, cashier_a):
    h = auth_headers(admin_a)
    client.put(f"{URL}/{cashier_a.id}", headers=h, json={"is_active": False})
    assert db.get(models.User, cashier_a.id) is not None  # sin borrado físico
    client.put(f"{URL}/{cashier_a.id}", headers=h, json={"is_active": True})
    assert client.post(LOGIN, json={"username": "cashier_a", "password": "pass1234"}).status_code == 200


def test_no_hay_borrado_fisico(client, auth_headers, admin_a, cashier_a):
    assert client.delete(f"{URL}/{cashier_a.id}", headers=auth_headers(admin_a)).status_code == 405


def test_reset_password(client, auth_headers, admin_a, cashier_a):
    r = client.post(f"{URL}/{cashier_a.id}/reset-password", headers=auth_headers(admin_a),
                    json={"new_password": "reseteada-77"})
    assert r.status_code == 204
    assert client.post(LOGIN, json={"username": "cashier_a", "password": "reseteada-77"}).status_code == 200
    assert client.post(LOGIN, json={"username": "cashier_a", "password": "pass1234"}).status_code == 401


def test_reset_password_corta_422(client, auth_headers, admin_a, cashier_a):
    r = client.post(f"{URL}/{cashier_a.id}/reset-password", headers=auth_headers(admin_a),
                    json={"new_password": "corta"})
    assert r.status_code == 422


@pytest.mark.parametrize("who", ["manager_a", "cashier_a"])
def test_otros_roles_reciben_403(request, client, auth_headers, admin_a, who):
    h = auth_headers(request.getfixturevalue(who))
    assert client.get(URL, headers=h).status_code == 403
    assert client.post(URL, headers=h, json=_new()).status_code == 403
    assert client.put(f"{URL}/{admin_a.id}", headers=h, json={"full_name": "x"}).status_code == 403
    assert client.post(f"{URL}/{admin_a.id}/reset-password", headers=h,
                       json={"new_password": "otra-clave-1"}).status_code == 403


def test_superadmin_recibe_403(client, auth_headers, superadmin):
    assert client.get(URL, headers=auth_headers(superadmin)).status_code == 403


def test_sin_token_401(client):
    assert client.get(URL).status_code == 401


def test_username_duplicado_sin_distinguir_mayusculas_409(client, auth_headers, admin_a, cashier_a):
    r = client.post(URL, headers=auth_headers(admin_a), json=_new(username="CASHIER_A"))
    assert r.status_code == 409


def test_superadmin_crear_usuario_username_mayusculas_409(client, auth_headers, superadmin, company_a, cashier_a):
    r = client.post(f"/api/admin/companies/{company_a.id}/users", headers=auth_headers(superadmin),
                    json={"username": "Cashier_A", "email": "otro@test.com", "password": "clave-1234",
                          "role": "company_user"})
    assert r.status_code == 409


def test_login_sigue_exacto(client, cashier_a):
    assert client.post(LOGIN, json={"username": "cashier_a", "password": "pass1234"}).status_code == 200
