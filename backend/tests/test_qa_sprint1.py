"""QA Sprint 1: pruebas independientes de brechas en HU-001, HU-002, HU-004 y HU-005."""
import models
from conftest import stock_of

U = "/api/company/users"
LOGIN = "/api/auth/login"
P = "/api/products"
C = "/api/inventory/categories"


def _new(**kw):
    body = {"username": "qa_nuevo", "email": "qa_nuevo@test.com", "full_name": "QA", "password": "clave-1234",
            "role": "company_user"}
    body.update(kw)
    return body


# --- HU-001 / HU-002: sesión y roles ---------------------------------------------

def test_token_de_usuario_desactivado_se_rechaza_en_la_siguiente_peticion(client, auth_headers, admin_a, cashier_a):
    h = auth_headers(cashier_a)
    assert client.get("/api/auth/me", headers=h).status_code == 200
    assert client.put(f"{U}/{cashier_a.id}", headers=auth_headers(admin_a), json={"is_active": False}).status_code == 200
    assert client.get("/api/auth/me", headers=h).status_code == 401
    assert client.get(P, headers=h).status_code == 401


def test_cambio_de_rol_aplica_con_el_mismo_token(client, auth_headers, admin_a, cashier_a):
    h = auth_headers(cashier_a)
    assert client.get(U, headers=h).status_code == 403
    assert client.post(P, headers=h, json={"name": "x", "code": "X"}).status_code == 403
    client.put(f"{U}/{cashier_a.id}", headers=auth_headers(admin_a), json={"role": "company_admin"})
    assert client.get(U, headers=h).status_code == 200
    client.put(f"{U}/{cashier_a.id}", headers=auth_headers(admin_a), json={"role": "inventory_manager"})
    assert client.get(U, headers=h).status_code == 403
    assert client.post(P, headers=h, json={"name": "x", "code": "X"}).status_code == 201


def test_admin_a_no_puede_resetear_ni_editar_b_y_b_no_cambia(client, auth_headers, db, admin_a, admin_b):
    h = auth_headers(admin_a)
    assert client.post(f"{U}/{admin_b.id}/reset-password", headers=h, json={"new_password": "hackeada-123"}).status_code == 404
    assert client.put(f"{U}/{admin_b.id}", headers=h, json={"is_active": False, "role": "company_user"}).status_code == 404
    assert client.post(LOGIN, json={"username": "admin_b", "password": "pass1234"}).status_code == 200
    assert client.post(LOGIN, json={"username": "admin_b", "password": "hackeada-123"}).status_code == 401
    db.expire_all()
    assert db.get(models.User, admin_b.id).role == models.UserRole.company_admin


def test_reset_password_nuevo_entra_y_viejo_falla(client, auth_headers, admin_a, cashier_a):
    client.post(f"{U}/{cashier_a.id}/reset-password", headers=auth_headers(admin_a), json={"new_password": "reseteada-77"})
    assert client.post(LOGIN, json={"username": "cashier_a", "password": "reseteada-77"}).status_code == 200
    assert client.post(LOGIN, json={"username": "cashier_a", "password": "pass1234"}).status_code == 401


def test_reset_password_limites_72_73_y_bytes(client, auth_headers, admin_a, cashier_a):
    h = auth_headers(admin_a)
    url = f"{U}/{cashier_a.id}/reset-password"
    assert client.post(url, headers=h, json={"new_password": "x" * 72}).status_code == 204
    assert client.post(url, headers=h, json={"new_password": "x" * 73}).status_code == 422
    assert client.post(url, headers=h, json={"new_password": "ñ" * 40}).status_code == 422  # 80 bytes
    assert client.post(url, headers=h, json={"new_password": "x" * 8}).status_code == 204
    assert client.post(url, headers=h, json={"new_password": "x" * 7}).status_code == 422


def test_admin_puede_degradar_y_desactivar_a_otra_admin_pero_no_a_si_misma(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    otra = client.post(U, headers=h, json=_new(role="company_admin")).json()
    assert client.put(f"{U}/{otra['id']}", headers=h, json={"role": "company_user"}).json()["role"] == "company_user"
    assert client.put(f"{U}/{otra['id']}", headers=h, json={"is_active": False}).json()["is_active"] is False
    assert client.put(f"{U}/{admin_a.id}", headers=h, json={"role": "inventory_manager"}).status_code == 400
    assert client.put(f"{U}/{admin_a.id}", headers=h, json={"is_active": False}).status_code == 400
    assert client.put(f"{U}/{admin_a.id}", headers=h, json={"is_active": None, "role": None}).status_code == 200


def test_correo_unico_global_al_editar_con_usuario_de_otra_empresa_409(client, auth_headers, admin_a, cashier_a, admin_b):
    r = client.put(f"{U}/{cashier_a.id}", headers=auth_headers(admin_a), json={"email": "ADMIN_B@test.com"})
    assert r.status_code == 409


def test_crear_con_correo_de_otra_empresa_409(client, auth_headers, admin_a, admin_b):
    assert client.post(U, headers=auth_headers(admin_a), json=_new(email="admin_b@test.com")).status_code == 409


def test_username_invalido_422(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    assert client.post(U, headers=h, json=_new(username="con espacio")).status_code == 422
    assert client.post(U, headers=h, json=_new(username="ab")).status_code == 422


def test_correo_invalido_422(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    for bad in ("sinarroba", "@x.com", "a b@x.com", "x@"):
        assert client.post(U, headers=h, json=_new(email=bad)).status_code == 422, bad


def test_usuario_inexistente_404(client, auth_headers, admin_a):
    assert client.put(f"{U}/99999", headers=auth_headers(admin_a), json={"full_name": "x"}).status_code == 404
    assert client.post(f"{U}/99999/reset-password", headers=auth_headers(admin_a),
                       json={"new_password": "clave-12345"}).status_code == 404


# --- HU-004 ---------------------------------------------------------------------

def test_stock_inicial_movimiento_completo_y_visible_en_inventario(client, auth_headers, db, admin_a):
    r = client.post(P, headers=auth_headers(admin_a), json={"name": "p", "code": "S1", "stock": 10})
    m = db.query(models.InventoryMovement).filter_by(product_id=r.json()["id"]).one()
    assert (m.movement_type, m.quantity, m.previous_stock, m.new_stock, m.reason, m.user_id) == \
        ("in", 10, 0, 10, "Stock inicial", admin_a.id)
    inv = client.get("/api/inventory/movements", headers=auth_headers(admin_a))
    assert inv.status_code == 200 and any(x["reason"] == "Stock inicial" for x in inv.json()["items"])


def test_put_sin_stock_conserva_stock_y_rechaza_cualquier_stock(client, auth_headers, db, admin_a):
    h = auth_headers(admin_a)
    p = client.post(P, headers=h, json={"name": "p", "code": "S2", "stock": 10}).json()
    assert client.put(f"{P}/{p['id']}", headers=h, json={"name": "q"}).json()["stock"] == 10
    for body in ({"stock": 0}, {"stock": None}, {"stock": 5, "name": "z"}):
        assert client.put(f"{P}/{p['id']}", headers=h, json=body).status_code == 422
    assert stock_of(db, p["id"]) == 10


def test_codigo_variaciones_espacios_y_mayusculas_duplican(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    assert client.post(P, headers=h, json={"name": "a", "code": "ABC-1"}).status_code == 201
    assert client.post(P, headers=h, json={"name": "b", "code": " ABC-1 "}).status_code == 409
    # La unicidad no distingue mayúsculas dentro de la empresa.
    assert client.post(P, headers=h, json={"name": "c", "code": "abc-1"}).status_code == 409


def test_codigo_de_producto_eliminado_sigue_reservado(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    p = client.post(P, headers=h, json={"name": "a", "code": "DEL-1"}).json()
    client.delete(f"{P}/{p['id']}", headers=h)
    assert client.post(P, headers=h, json={"name": "a2", "code": "DEL-1"}).status_code == 409


def test_manual_abc_minuscula_se_rechaza_y_se_conserva_al_editar_otro_campo(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    assert client.post(P, headers=h, json={"name": "a", "code": "M1", "manual_abc": "a"}).status_code == 422
    assert client.post(P, headers=h, json={"name": "a", "code": "M2", "manual_abc": " A"}).status_code == 422
    p = client.post(P, headers=h, json={"name": "a", "code": "M3", "manual_abc": "A"}).json()
    assert client.put(f"{P}/{p['id']}", headers=h, json={"name": "b"}).json()["manual_abc"] == "A"


def test_editar_producto_ajeno_404_y_categoria_ajena_400(client, auth_headers, admin_a, admin_b, product_a,
                                                         make_category, company_b):
    assert client.put(f"{P}/{product_a.id}", headers=auth_headers(admin_b), json={"name": "x"}).status_code == 404
    cat_b = make_category(company_b, "CB")
    assert client.put(f"{P}/{product_a.id}", headers=auth_headers(admin_a), json={"category_id": cat_b.id}).status_code == 400


def test_busqueda_por_codigo_exacto_y_nombre_parcial(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    client.post(P, headers=h, json={"name": "Brasier encaje", "code": "ZZ-77"})
    assert [p["code"] for p in client.get(P, headers=h, params={"search": "ZZ-77"}).json()] == ["ZZ-77"]
    assert len(client.get(P, headers=h, params={"search": "encaje"}).json()) == 1
    assert client.get(P, headers=h, params={"search": "   "}).status_code == 200


# --- HU-005 ---------------------------------------------------------------------

def test_conteo_solo_activos_y_aislado_por_empresa(client, auth_headers, admin_a, admin_b, category_a, make_product,
                                                   company_a):
    make_product(company_a, "p1", category_id=category_a.id)
    make_product(company_a, "p2", category_id=category_a.id, is_active=False)
    assert [c["product_count"] for c in client.get(C, headers=auth_headers(admin_a)).json()] == [1]
    assert client.get(C, headers=auth_headers(admin_b)).json() == []


def test_put_categoria_ajena_no_modifica(client, auth_headers, db, admin_b, category_a):
    r = client.put(f"{C}/{category_a.id}", headers=auth_headers(admin_b), json={"name": "H", "line": "H"})
    assert r.status_code == 404
    db.expire_all()
    c = db.get(models.Category, category_a.id)
    assert c.name == "Cat A" and c.line is None


def test_linea_vacia_se_normaliza_a_null_y_name_null_se_ignora(client, auth_headers, admin_a, category_a):
    h = auth_headers(admin_a)
    assert client.put(f"{C}/{category_a.id}", headers=h, json={"line": "L1"}).json()["line"] == "L1"
    assert client.put(f"{C}/{category_a.id}", headers=h, json={"line": "  "}).json()["line"] is None
    assert client.put(f"{C}/{category_a.id}", headers=h, json={"name": None}).json()["name"] == "Cat A"


def test_eliminar_categoria_con_activos_409_y_solo_inactivos_ok(client, auth_headers, db, admin_a, category_a,
                                                                make_product, company_a):
    h = auth_headers(admin_a)
    p1 = make_product(company_a, "a", category_id=category_a.id)
    p2 = make_product(company_a, "b", category_id=category_a.id, is_active=False)
    assert client.delete(f"{C}/{category_a.id}", headers=h).status_code == 409
    client.delete(f"{P}/{p1.id}", headers=h)
    assert client.delete(f"{C}/{category_a.id}", headers=h).status_code == 204
    db.expire_all()
    assert db.get(models.Product, p1.id).category_id is None and db.get(models.Product, p2.id).category_id is None


def test_linea_con_comodines_se_trata_como_texto(client, auth_headers, db, admin_a, make_category, make_product,
                                                 company_a):
    c = make_category(company_a, "c")
    c.line = "L%1"
    db.commit()
    make_product(company_a, "p", code="W1", category_id=c.id)
    h = auth_headers(admin_a)
    assert len(client.get(P, headers=h, params={"line": "L%1"}).json()) == 1
    assert client.get(P, headers=h, params={"line": "L%"}).json() == []
