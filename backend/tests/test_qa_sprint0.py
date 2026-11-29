"""QA independiente del Sprint 0: huecos de cobertura frente a los criterios de aceptación."""
from datetime import date, datetime, timedelta, timezone

import pytest

import models
import timeutils
from conftest import stock_of, _make_user
from routers import sales as sales_router

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def _mov(client, headers, pid, mtype, qty, reason=None):
    return client.post("/api/inventory/movements",
                       json={"product_id": pid, "movement_type": mtype, "quantity": qty, "reason": reason},
                       headers=headers)


# --- T6: roles, afirmando contenido y no solo status ---------------------------

def test_manager_no_accede_a_ventas_ni_dashboard(client, auth_headers, manager_a, product_a):
    h = auth_headers(manager_a)
    for path in ("/api/sales", "/api/sales/today", "/api/sales/cierre", "/api/inventory/dashboard"):
        assert client.get(path, headers=h).status_code == 403, path
    r = client.post("/api/sales", json={"items": [{"product_id": product_a.id, "quantity": 1}]}, headers=h)
    assert r.status_code == 403


def test_manager_puede_crear_producto_categoria_y_movimiento(client, auth_headers, db, manager_a):
    h = auth_headers(manager_a)
    cat = client.post("/api/inventory/categories", json={"name": "Bebidas"}, headers=h)
    assert cat.status_code == 201
    p = client.post("/api/products", json={"name": "Agua", "code": "AG-1", "category_id": cat.json()["id"], "stock": 2}, headers=h)
    assert p.status_code == 201 and p.json()["category_id"] == cat.json()["id"]
    m = _mov(client, h, p.json()["id"], "in", 3)
    assert m.status_code == 201 and m.json()["new_stock"] == 5
    assert client.get("/api/inventory/movements", headers=h).json()["items"][0]["id"] == m.json()["id"]


def test_cashier_lee_catalogo_pero_no_escribe(client, auth_headers, cashier_a, product_a, category_a):
    h = auth_headers(cashier_a)
    assert [p["id"] for p in client.get("/api/products", headers=h).json()] == [product_a.id]
    assert [c["id"] for c in client.get("/api/inventory/categories", headers=h).json()] == [category_a.id]
    assert client.post("/api/products", json={"name": "x"}, headers=h).status_code == 403
    assert client.put(f"/api/products/{product_a.id}", json={"name": "x"}, headers=h).status_code == 403
    assert client.delete(f"/api/products/{product_a.id}", headers=h).status_code == 403
    assert client.post("/api/inventory/categories", json={"name": "x"}, headers=h).status_code == 403
    assert client.delete(f"/api/inventory/categories/{category_a.id}", headers=h).status_code == 403
    assert client.get("/api/inventory/movements", headers=h).status_code == 403
    assert _mov(client, h, product_a.id, "in", 1).status_code == 403


def test_cashier_sin_cambios_tras_403(client, auth_headers, db, cashier_a, product_a):
    client.put(f"/api/products/{product_a.id}", json={"name": "Hack"}, headers=auth_headers(cashier_a))
    db.expire_all()
    assert db.get(models.Product, product_a.id).name == "Prod A"


def test_superadmin_403_en_endpoints_de_empresa(client, auth_headers, superadmin, product_a):
    h = auth_headers(superadmin)
    for path in ("/api/products", "/api/inventory/categories", "/api/inventory/movements",
                 "/api/sales", "/api/inventory/dashboard", "/api/inventory/company-info"):
        assert client.get(path, headers=h).status_code == 403, path


def test_usuario_empresa_403_en_endpoints_de_superadmin(client, auth_headers, admin_a, manager_a, company_a):
    for u in (admin_a, manager_a):
        assert client.get("/api/admin/companies", headers=auth_headers(u)).status_code == 403


def test_usuario_de_empresa_sin_company_id_403(client, auth_headers, db):
    u = _make_user(db, "huerfano", models.UserRole.company_admin, None)
    assert client.get("/api/products", headers=auth_headers(u)).status_code == 403


# --- Aislamiento multi-tenant (GET / PUT / DELETE) ----------------------------

def test_aislamiento_completo_productos_categorias_movimientos(
        client, auth_headers, db, admin_b, manager_a, product_a, category_a):
    hb = auth_headers(admin_b)
    mv = _mov(client, auth_headers(manager_a), product_a.id, "in", 1)
    assert mv.status_code == 201
    assert client.get("/api/products", headers=hb).json() == []
    assert client.get("/api/inventory/categories", headers=hb).json() == []
    assert client.get("/api/inventory/movements", headers=hb).json() == {"total": 0, "items": []}
    assert client.get("/api/inventory/movements", params={"product_id": product_a.id}, headers=hb).json() == {"total": 0, "items": []}
    assert client.get(f"/api/products/{product_a.id}", headers=hb).status_code == 404
    assert client.put(f"/api/products/{product_a.id}", json={"name": "x"}, headers=hb).status_code == 404
    assert client.delete(f"/api/products/{product_a.id}", headers=hb).status_code == 404
    assert client.delete(f"/api/inventory/categories/{category_a.id}", headers=hb).status_code == 404
    assert _mov(client, hb, product_a.id, "out", 1).status_code == 404
    assert client.get("/api/sales/1", headers=hb).status_code == 404
    db.expire_all()
    p = db.get(models.Product, product_a.id)
    assert p.name == "Prod A" and p.is_active is True and p.stock == 11
    assert db.get(models.Category, category_a.id) is not None


def test_venta_de_a_no_visible_para_b(client, auth_headers, cashier_a, admin_b, product_a):
    r = client.post("/api/sales", json={"items": [{"product_id": product_a.id, "quantity": 1}]},
                    headers=auth_headers(cashier_a))
    sid = r.json()["id"]
    hb = auth_headers(admin_b)
    assert client.get(f"/api/sales/{sid}", headers=hb).status_code == 404
    assert client.get("/api/sales", headers=hb).json() == []
    assert client.get("/api/sales/today", headers=hb).json() == []
    assert client.get("/api/inventory/dashboard", headers=hb).json()["total_sales_month"] == 0.0


def test_company_info_devuelve_la_propia_empresa(client, auth_headers, manager_a, company_a, admin_b, company_b):
    assert client.get("/api/inventory/company-info", headers=auth_headers(manager_a)).json()["id"] == company_a.id
    assert client.get("/api/inventory/company-info", headers=auth_headers(admin_b)).json()["id"] == company_b.id


# --- T8/T10: semantica de movimientos -------------------------------------------

def test_ajuste_registra_stock_previo_y_nuevo(client, auth_headers, db, manager_a, product_a):
    r = _mov(client, auth_headers(manager_a), product_a.id, "adjustment", 4, "conteo")
    assert r.status_code == 201
    body = r.json()
    assert body["previous_stock"] == 10 and body["new_stock"] == 4 and body["quantity"] == 4
    assert body["reason"] == "conteo"
    assert stock_of(db, product_a.id) == 4


def test_ajuste_a_valor_mayor_y_stock_final_nunca_negativo(client, auth_headers, db, manager_a, product_a):
    h = auth_headers(manager_a)
    assert _mov(client, h, product_a.id, "adjustment", 50).json()["new_stock"] == 50
    assert _mov(client, h, product_a.id, "adjustment", -1).status_code == 422
    assert _mov(client, h, product_a.id, "out", 51).status_code == 400
    assert stock_of(db, product_a.id) == 50


def test_entrada_salida_registran_previo_y_nuevo(client, auth_headers, manager_a, product_a):
    h = auth_headers(manager_a)
    a = _mov(client, h, product_a.id, "in", 5).json()
    b = _mov(client, h, product_a.id, "out", 3).json()
    assert (a["previous_stock"], a["new_stock"]) == (10, 15)
    assert (b["previous_stock"], b["new_stock"]) == (15, 12)


def test_movimiento_producto_inexistente_404(client, auth_headers, manager_a):
    assert _mov(client, auth_headers(manager_a), 99999, "in", 1).status_code == 404


def test_movimiento_campos_faltantes_422(client, auth_headers, manager_a, product_a):
    h = auth_headers(manager_a)
    assert client.post("/api/inventory/movements", json={"product_id": product_a.id}, headers=h).status_code == 422


# --- T9: ventas -----------------------------------------------------------------

def test_venta_genera_movimientos_out_con_referencia_a_la_venta(
        client, auth_headers, db, cashier_a, make_product, company_a):
    p1 = make_product(company_a, "P1", stock=10, sale_price="10.00")
    p2 = make_product(company_a, "P2", stock=4, sale_price="3.50")
    r = client.post("/api/sales", json={"items": [
        {"product_id": p1.id, "quantity": 4}, {"product_id": p2.id, "quantity": 4}]},
        headers=auth_headers(cashier_a))
    assert r.status_code == 201
    sid = r.json()["id"]
    assert float(r.json()["total_amount"]) == 54.0
    movs = db.query(models.InventoryMovement).order_by(models.InventoryMovement.product_id).all()
    assert len(movs) == 2
    for m, (prev, new, qty) in zip(movs, [(10, 6, 4), (4, 0, 4)]):
        assert m.movement_type == "out" and m.reference_id == sid
        assert (m.previous_stock, m.new_stock, m.quantity) == (prev, new, qty)
        assert m.company_id == company_a.id and m.user_id == cashier_a.id
    assert stock_of(db, p2.id) == 0


def test_venta_rechazada_no_deja_movimientos_ni_stock_parcial(
        client, auth_headers, db, cashier_a, make_product, company_a):
    ok = make_product(company_a, "OK", stock=10)
    bad = make_product(company_a, "Bad", stock=1)
    r = client.post("/api/sales", json={"items": [
        {"product_id": ok.id, "quantity": 2}, {"product_id": bad.id, "quantity": 5}]},
        headers=auth_headers(cashier_a))
    assert r.status_code == 400
    assert stock_of(db, ok.id) == 10 and stock_of(db, bad.id) == 1
    assert db.query(models.InventoryMovement).count() == 0
    assert db.query(models.Sale).count() == 0 and db.query(models.SaleItem).count() == 0


def test_descuento_igual_subtotal_total_cero_y_mayor_rechazado(client, auth_headers, db, cashier_a, product_a):
    h = auth_headers(cashier_a)
    items = [{"product_id": product_a.id, "quantity": 2}]  # subtotal 50.00
    ok = client.post("/api/sales", json={"items": items, "discount": 50}, headers=h)
    assert ok.status_code == 201 and float(ok.json()["total_amount"]) == 0.0
    assert float(ok.json()["discount"]) == 50.0
    bad = client.post("/api/sales", json={"items": items, "discount": 50.01}, headers=h)
    assert bad.status_code == 400
    assert db.query(models.Sale).count() == 1
    assert stock_of(db, product_a.id) == 8


def test_precio_servidor_ignora_precio_cliente_en_subtotal(client, auth_headers, db, cashier_a, product_a):
    r = client.post("/api/sales", json={"items": [{"product_id": product_a.id, "quantity": 2, "unit_price": 9999}]},
                    headers=auth_headers(cashier_a))
    assert float(r.json()["total_amount"]) == 50.0
    assert float(r.json()["items"][0]["subtotal"]) == 50.0
    assert float(db.query(models.SaleItem).one().unit_price) == 25.0


def test_venta_producto_inexistente_404(client, auth_headers, cashier_a):
    r = client.post("/api/sales", json={"items": [{"product_id": 99999, "quantity": 1}]},
                    headers=auth_headers(cashier_a))
    assert r.status_code == 404


# --- T11 ------------------------------------------------------------------------

def test_actualizar_producto_a_categoria_null_permitido(client, auth_headers, admin_a, make_product, company_a, category_a):
    p = make_product(company_a, "Con cat", category_id=category_a.id)
    r = client.put(f"/api/products/{p.id}", json={"category_id": None}, headers=auth_headers(admin_a))
    assert r.status_code == 200 and r.json()["category_id"] is None


def test_categoria_inexistente_rechazada(client, auth_headers, admin_a):
    r = client.post("/api/products", json={"name": "P", "code": "P-1", "category_id": 424242}, headers=auth_headers(admin_a))
    assert r.status_code in (400, 404)


def test_borrar_categoria_con_productos_no_da_500(client, auth_headers, admin_a, make_product, company_a, category_a):
    make_product(company_a, "Con cat", category_id=category_a.id)
    r = client.delete(f"/api/inventory/categories/{category_a.id}", headers=auth_headers(admin_a))
    assert r.status_code < 500, r.text


# --- T12: frontera 23:59 / 00:00 Lima -------------------------------------------

def test_frontera_medianoche_lima_en_endpoints(client, auth_headers, db, monkeypatch, admin_a, company_a):
    def ins(dt, total):
        db.add(models.Sale(company_id=company_a.id, user_id=admin_a.id, sale_date=dt,
                           total_amount=total, discount=0, status="completed"))
        db.commit()
    # 23:59 Lima del 9/3 = 04:59 UTC del 10/3 ; 00:00 Lima del 10/3 = 05:00 UTC del 10/3
    ins(datetime(2026, 3, 10, 4, 59, tzinfo=timezone.utc), 10)
    ins(datetime(2026, 3, 10, 5, 0, tzinfo=timezone.utc), 20)
    h = auth_headers(admin_a)

    def freeze(d):
        monkeypatch.setattr(timeutils, "today_lima", lambda: d)
        monkeypatch.setattr(sales_router, "today_lima", lambda: d)

    freeze(date(2026, 3, 9))
    assert [s["total_amount"] for s in client.get("/api/sales/today", headers=h).json()] == ["10.00"]
    assert client.get("/api/sales/cierre", headers=h).json()["total_general"] == 10.0
    assert client.get("/api/inventory/dashboard", headers=h).json()["total_sales_today"] == 10.0
    freeze(date(2026, 3, 10))
    assert [s["total_amount"] for s in client.get("/api/sales/today", headers=h).json()] == ["20.00"]
    assert client.get("/api/sales/cierre", headers=h).json()["total_general"] == 20.0
    assert client.get("/api/inventory/dashboard", headers=h).json()["total_sales_today"] == 20.0


def test_limites_exactos_dia_lima():
    s, e = timeutils.lima_day_bounds(date(2026, 3, 9))
    assert not (s <= datetime(2026, 3, 10, 5, 0, tzinfo=timezone.utc) < e)      # 00:00 Lima siguiente
    assert s <= datetime(2026, 3, 10, 4, 59, 59, tzinfo=timezone.utc) < e        # 23:59:59 Lima
    assert not (s <= datetime(2026, 3, 9, 4, 59, 59, tzinfo=timezone.utc) < e)   # 23:59:59 Lima del dia previo


def test_hoy_real_endpoint_sin_congelar_cuenta_venta_ahora(client, auth_headers, db, admin_a, company_a):
    db.add(models.Sale(company_id=company_a.id, user_id=admin_a.id,
                       sale_date=datetime.now(timezone.utc), total_amount=7, discount=0, status="completed"))
    db.commit()
    assert len(client.get("/api/sales/today", headers=auth_headers(admin_a)).json()) == 1


# --- T13: avatar / logo / roles --------------------------------------------------

@pytest.mark.parametrize("fname", ["a.png", "a.jpg", "a.gif", "a.webp"])
def test_avatar_extension_falsa_con_bytes_no_imagen_rechazado(client, auth_headers, db, admin_a, fname):
    r = client.post("/api/auth/avatar", files={"file": (fname, b"<html>no soy imagen</html>", "image/png")},
                    headers=auth_headers(admin_a))
    assert r.status_code == 400
    db.expire_all()
    assert db.get(models.User, admin_a.id).avatar_url is None


def test_avatar_riff_no_webp_y_firma_truncada_rechazados(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    assert client.post("/api/auth/avatar", files={"file": ("a.webp", b"RIFF\x00\x00\x00\x00WAVEfmt ")}, headers=h).status_code == 400
    assert client.post("/api/auth/avatar", files={"file": ("a.png", b"\x89PNG")}, headers=h).status_code == 400
    assert client.post("/api/auth/avatar", files={"file": ("a.png", b"")}, headers=h).status_code == 400


def test_avatar_mayor_a_2mb_rechazado(client, auth_headers, admin_a):
    big = PNG + b"\x00" * (2 * 1024 * 1024)
    assert client.post("/api/auth/avatar", files={"file": ("a.png", big)}, headers=auth_headers(admin_a)).status_code == 400


def test_logo_extension_falsa_rechazado_y_guarda_data_url_valida(client, auth_headers, db, superadmin, company_a):
    h = auth_headers(superadmin)
    assert client.post(f"/api/admin/companies/{company_a.id}/logo",
                       files={"file": ("l.png", b"no soy imagen", "image/png")}, headers=h).status_code == 400
    ok = client.post(f"/api/admin/companies/{company_a.id}/logo", files={"file": ("l.txt", PNG)}, headers=h)
    assert ok.status_code == 200
    db.expire_all()
    assert db.get(models.Company, company_a.id).logo_url.startswith("data:image/png;base64,")


@pytest.mark.parametrize("bad", [
    "admin", "superadmin", "", None, 5, "COMPANY_USER",
    ["company_user"], {"a": 1},
])
def test_actualizar_rol_invalido_422_y_no_cambia(client, auth_headers, db, superadmin, admin_a, company_a, bad):
    r = client.put(f"/api/admin/companies/{company_a.id}/users/{admin_a.id}", json={"role": bad},
                   headers=auth_headers(superadmin))
    assert r.status_code == 422, r.text
    db.expire_all()
    assert db.get(models.User, admin_a.id).role == models.UserRole.company_admin


def test_crear_usuario_con_rol_superadmin_o_invalido_rechazado(client, auth_headers, superadmin, company_a):
    h = auth_headers(superadmin)
    for role in ("superadmin", "otro"):
        r = client.post(f"/api/admin/companies/{company_a.id}/users",
                        json={"username": "u" + role, "email": f"{role}@x.com", "password": "abc12345", "role": role},
                        headers=h)
        assert r.status_code == 422, (role, r.text)


# --- Login ------------------------------------------------------------------------

def test_login_ok_devuelve_rol_y_empresa(client, manager_a, company_a):
    r = client.post("/api/auth/login", json={"username": "manager_a", "password": "pass1234"})
    assert r.status_code == 200
    assert r.json()["role"] == "inventory_manager" and r.json()["company_id"] == company_a.id


def test_login_usuario_inexistente_401(client):
    assert client.post("/api/auth/login", json={"username": "nadie", "password": "x"}).status_code == 401


def test_login_usuario_inactivo_no_obtiene_token(client, db, admin_a):
    admin_a.is_active = False
    db.commit()
    r = client.post("/api/auth/login", json={"username": "admin_a", "password": "pass1234"})
    assert r.status_code == 403 and "access_token" not in r.json()


def test_token_de_usuario_desactivado_deja_de_funcionar(client, auth_headers, db, admin_a):
    h = auth_headers(admin_a)
    assert client.get("/api/products", headers=h).status_code == 200
    admin_a.is_active = False
    db.commit()
    assert client.get("/api/products", headers=h).status_code == 401


def test_token_invalido_o_expirado_401(client):
    from auth import create_access_token
    assert client.get("/api/products", headers={"Authorization": "Bearer basura"}).status_code == 401
    t = create_access_token({"sub": "admin_a"}, timedelta(minutes=-1))
    assert client.get("/api/products", headers={"Authorization": f"Bearer {t}"}).status_code == 401


# --- Salud / migraciones ------------------------------------------------------------

def test_health(client):
    assert client.get("/health").status_code == 200


def test_enum_user_role_en_bd_incluye_inventory_manager(db):
    from sqlalchemy import text
    vals = {r[0] for r in db.execute(text("SELECT unnest(enum_range(NULL::user_role))::text"))}
    assert vals == {"superadmin", "company_admin", "company_user", "inventory_manager"}


def test_esquema_de_bd_coincide_con_modelos(db):
    """Equivalente a `alembic check`: el esquema migrado no difiere de models.Base.metadata."""
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    ctx = MigrationContext.configure(db.connection())
    diff = compare_metadata(ctx, models.Base.metadata)
    assert diff == [], diff
