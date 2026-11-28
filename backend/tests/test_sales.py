"""T9: integridad de ventas."""
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

import models
from conftest import stock_of
from main import app


def _sale(client, headers, items, **extra):
    return client.post("/api/sales", json={"items": items, **extra}, headers=headers)


def test_venta_ok_descuenta_stock_y_registra_movimiento(client, auth_headers, db, cashier_a, product_a):
    r = _sale(client, auth_headers(cashier_a), [{"product_id": product_a.id, "quantity": 3}])
    assert r.status_code == 201, r.text
    body = r.json()
    assert float(body["total_amount"]) == 75.0
    assert stock_of(db, product_a.id) == 7
    mov = db.query(models.InventoryMovement).filter_by(product_id=product_a.id).one()
    assert mov.movement_type == "out" and mov.previous_stock == 10 and mov.new_stock == 7


def test_precio_lo_fija_el_servidor(client, auth_headers, cashier_a, product_a):
    r = _sale(client, auth_headers(cashier_a),
              [{"product_id": product_a.id, "quantity": 2, "unit_price": 0.01}])
    assert r.status_code == 201
    item = r.json()["items"][0]
    assert float(item["unit_price"]) == 25.0
    assert float(r.json()["total_amount"]) == 50.0


def test_sobreventa_rechazada(client, auth_headers, db, cashier_a, product_a):
    r = _sale(client, auth_headers(cashier_a), [{"product_id": product_a.id, "quantity": 11}])
    assert r.status_code == 400
    assert stock_of(db, product_a.id) == 10
    assert db.query(models.Sale).count() == 0


def test_lineas_duplicadas_se_agrupan(client, auth_headers, db, cashier_a, product_a):
    # 6 + 6 = 12 > 10: cada línea por separado cabría, pero agrupadas no
    r = _sale(client, auth_headers(cashier_a), [
        {"product_id": product_a.id, "quantity": 6},
        {"product_id": product_a.id, "quantity": 6},
    ])
    assert r.status_code == 400
    assert stock_of(db, product_a.id) == 10


def test_lineas_duplicadas_validas_generan_una_linea(client, auth_headers, db, cashier_a, product_a):
    r = _sale(client, auth_headers(cashier_a), [
        {"product_id": product_a.id, "quantity": 2},
        {"product_id": product_a.id, "quantity": 3},
    ])
    assert r.status_code == 201
    items = r.json()["items"]
    assert len(items) == 1 and items[0]["quantity"] == 5
    assert stock_of(db, product_a.id) == 5


def test_descuento_excesivo_rechazado(client, auth_headers, db, cashier_a, product_a):
    r = _sale(client, auth_headers(cashier_a),
              [{"product_id": product_a.id, "quantity": 1}], discount=25.01)
    assert r.status_code == 400
    assert stock_of(db, product_a.id) == 10
    assert db.query(models.Sale).count() == 0


def test_descuento_igual_al_subtotal_permitido(client, auth_headers, cashier_a, product_a):
    r = _sale(client, auth_headers(cashier_a),
              [{"product_id": product_a.id, "quantity": 1}], discount=25)
    assert r.status_code == 201
    assert float(r.json()["total_amount"]) == 0.0


def test_producto_de_otra_empresa_rechazado(client, auth_headers, db, cashier_a, make_product, company_b):
    pb = make_product(company_b, "Prod B", stock=10)
    r = _sale(client, auth_headers(cashier_a), [{"product_id": pb.id, "quantity": 1}])
    assert r.status_code == 404
    assert stock_of(db, pb.id) == 10


def test_producto_inactivo_rechazado(client, auth_headers, db, cashier_a, product_a):
    product_a.is_active = False
    db.commit()
    r = _sale(client, auth_headers(cashier_a), [{"product_id": product_a.id, "quantity": 1}])
    assert r.status_code == 404
    assert stock_of(db, product_a.id) == 10


def test_ventas_concurrentes_no_dejan_stock_negativo(auth_headers, db, cashier_a, product_a):
    product_a.stock = 5
    db.commit()
    headers = auth_headers(cashier_a)

    def buy(_):
        with TestClient(app) as c:
            return c.post("/api/sales", json={"items": [{"product_id": product_a.id, "quantity": 3}]},
                          headers=headers).status_code

    with ThreadPoolExecutor(max_workers=2) as ex:
        codes = sorted(ex.map(buy, range(2)))
    assert codes == [201, 400]
    assert stock_of(db, product_a.id) == 2
