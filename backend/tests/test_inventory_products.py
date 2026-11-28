"""T10 (movimientos) y T11 (productos)."""
import models
from conftest import stock_of


# ─── T10 ──────────────────────────────────────────────────────────────────────

def _mov(client, headers, pid, mtype, qty):
    return client.post("/api/inventory/movements",
                       json={"product_id": pid, "movement_type": mtype, "quantity": qty},
                       headers=headers)


def test_salida_mayor_que_stock_400(client, auth_headers, db, manager_a, product_a):
    r = _mov(client, auth_headers(manager_a), product_a.id, "out", 11)
    assert r.status_code == 400
    assert stock_of(db, product_a.id) == 10
    assert db.query(models.InventoryMovement).count() == 0


def test_salida_exacta_deja_cero(client, auth_headers, db, manager_a, product_a):
    r = _mov(client, auth_headers(manager_a), product_a.id, "out", 10)
    assert r.status_code == 201
    assert r.json()["previous_stock"] == 10 and r.json()["new_stock"] == 0
    assert stock_of(db, product_a.id) == 0


def test_entrada_y_ajuste(client, auth_headers, db, manager_a, product_a):
    h = auth_headers(manager_a)
    assert _mov(client, h, product_a.id, "in", 5).status_code == 201
    assert stock_of(db, product_a.id) == 15
    r = _mov(client, h, product_a.id, "adjustment", 7)
    assert r.status_code == 201 and r.json()["new_stock"] == 7
    assert stock_of(db, product_a.id) == 7


def test_movimiento_producto_de_otra_empresa_404(client, auth_headers, db, manager_a, make_product, company_b):
    pb = make_product(company_b, "Prod B", stock=10)
    r = _mov(client, auth_headers(manager_a), pb.id, "in", 1)
    assert r.status_code == 404
    assert stock_of(db, pb.id) == 10


# ─── T11 ──────────────────────────────────────────────────────────────────────

def test_crear_producto_con_categoria_de_otra_empresa_rechazado(
        client, auth_headers, admin_a, make_category, company_b):
    cat_b = make_category(company_b, "Cat B")
    r = client.post("/api/products", json={"name": "P", "code": "P-1", "category_id": cat_b.id},
                    headers=auth_headers(admin_a))
    assert r.status_code in (400, 404)


def test_editar_producto_con_categoria_de_otra_empresa_rechazado(
        client, auth_headers, db, admin_a, product_a, make_category, company_b):
    cat_b = make_category(company_b, "Cat B")
    r = client.put(f"/api/products/{product_a.id}", json={"category_id": cat_b.id},
                   headers=auth_headers(admin_a))
    assert r.status_code in (400, 404)
    db.expire_all()
    assert db.get(models.Product, product_a.id).category_id is None


def test_producto_con_categoria_propia_ok(client, auth_headers, admin_a, category_a):
    r = client.post("/api/products", json={"name": "P", "code": "P-1", "category_id": category_a.id},
                    headers=auth_headers(admin_a))
    assert r.status_code == 201
    assert r.json()["category_id"] == category_a.id


def test_get_producto_inactivo_404(client, auth_headers, admin_a, product_a):
    h = auth_headers(admin_a)
    assert client.get(f"/api/products/{product_a.id}", headers=h).status_code == 200
    assert client.delete(f"/api/products/{product_a.id}", headers=h).status_code == 204
    assert client.get(f"/api/products/{product_a.id}", headers=h).status_code == 404


def test_aislamiento_entre_empresas(client, auth_headers, admin_b, product_a):
    h = auth_headers(admin_b)
    assert client.get("/api/products", headers=h).json() == []
    assert client.get(f"/api/products/{product_a.id}", headers=h).status_code == 404
    assert client.put(f"/api/products/{product_a.id}", json={"name": "x"}, headers=h).status_code == 404
