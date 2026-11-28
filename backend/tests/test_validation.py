"""T8: validaciones de esquemas (422)."""
import pytest

from conftest import stock_of


@pytest.mark.parametrize("payload", [
    {"name": "X", "code": "X-1", "unit_cost": -1},
    {"name": "X", "code": "X-1", "sale_price": -0.01},
    {"name": "X", "code": "X-1", "stock": -1},
    {"name": "X", "code": "X-1", "stock_minimum": -5},
])
def test_producto_valores_negativos_422(client, auth_headers, admin_a, payload):
    r = client.post("/api/products", json=payload, headers=auth_headers(admin_a))
    assert r.status_code == 422


def test_producto_update_negativos_422(client, auth_headers, admin_a, product_a):
    r = client.put(f"/api/products/{product_a.id}", json={"sale_price": -3},
                   headers=auth_headers(admin_a))
    assert r.status_code == 422


@pytest.mark.parametrize("qty", [0, -1])
def test_venta_cantidad_no_positiva_422(client, auth_headers, admin_a, product_a, qty):
    r = client.post("/api/sales", json={"items": [{"product_id": product_a.id, "quantity": qty}]},
                    headers=auth_headers(admin_a))
    assert r.status_code == 422


def test_venta_descuento_negativo_422(client, auth_headers, admin_a, product_a):
    r = client.post("/api/sales", json={"items": [{"product_id": product_a.id, "quantity": 1}],
                                        "discount": -1}, headers=auth_headers(admin_a))
    assert r.status_code == 422


def test_venta_sin_items_422(client, auth_headers, admin_a):
    r = client.post("/api/sales", json={"items": []}, headers=auth_headers(admin_a))
    assert r.status_code == 422


@pytest.mark.parametrize("mtype,qty", [("in", 0), ("in", -2), ("out", 0), ("out", -1), ("adjustment", -1)])
def test_movimiento_cantidad_invalida_422(client, auth_headers, manager_a, product_a, mtype, qty):
    r = client.post("/api/inventory/movements",
                    json={"product_id": product_a.id, "movement_type": mtype, "quantity": qty},
                    headers=auth_headers(manager_a))
    assert r.status_code == 422


def test_ajuste_a_cero_permitido(client, auth_headers, db, manager_a, product_a):
    r = client.post("/api/inventory/movements",
                    json={"product_id": product_a.id, "movement_type": "adjustment", "quantity": 0},
                    headers=auth_headers(manager_a))
    assert r.status_code == 201
    assert stock_of(db, product_a.id) == 0


def test_tipo_movimiento_invalido_400(client, auth_headers, manager_a, product_a):
    r = client.post("/api/inventory/movements",
                    json={"product_id": product_a.id, "movement_type": "xx", "quantity": 1},
                    headers=auth_headers(manager_a))
    assert r.status_code == 400
