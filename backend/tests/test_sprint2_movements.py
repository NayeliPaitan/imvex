"""Sprint 2 - HU-008 (entradas) y HU-009 (salidas por venta)."""
from datetime import datetime, timedelta, timezone

import pytest

import models
from conftest import stock_of

M = "/api/inventory/movements"


def _post(client, headers, pid, mtype, qty, reason_code=None, reason=None):
    body = {"product_id": pid, "movement_type": mtype, "quantity": qty}
    if reason_code is not None:
        body["reason_code"] = reason_code
    if reason is not None:
        body["reason"] = reason
    return client.post(M, json=body, headers=headers)


# ─── HU-008 ──────────────────────────────────────────────────────────────────

def test_entrada_suma_stock_y_registra_trazabilidad(client, auth_headers, db, manager_a, product_a):
    r = _post(client, auth_headers(manager_a), product_a.id, "in", 5, "compra", "Guía 001")
    assert r.status_code == 201
    b = r.json()
    assert (b["previous_stock"], b["new_stock"], b["reason_code"], b["reason"]) == (10, 15, "compra", "Guía 001")
    assert b["user_id"] == manager_a.id and b["user_name"] == "manager_a"
    assert stock_of(db, product_a.id) == 15
    m = db.query(models.InventoryMovement).one()
    assert m.user_id == manager_a.id and m.reason_code == "compra" and m.reference_id is None


@pytest.mark.parametrize("code", ["compra", "devolucion_cliente", "stock_inicial", "otro"])
def test_motivos_de_entrada_validos(client, auth_headers, manager_a, product_a, code):
    assert _post(client, auth_headers(manager_a), product_a.id, "in", 1, code).status_code == 201


@pytest.mark.parametrize("code", ["venta", "merma", "xx", "ajuste_conteo", ""])
def test_motivo_de_entrada_invalido_422(client, auth_headers, db, manager_a, product_a, code):
    assert _post(client, auth_headers(manager_a), product_a.id, "in", 1, code).status_code == 422
    assert stock_of(db, product_a.id) == 10


def test_motivo_omitido_usa_otro_y_ajuste_conteo(client, auth_headers, manager_a, product_a):
    h = auth_headers(manager_a)
    assert _post(client, h, product_a.id, "in", 1).json()["reason_code"] == "otro"
    assert _post(client, h, product_a.id, "adjustment", 3).json()["reason_code"] == "ajuste_conteo"


def test_ajuste_solo_admite_ajuste_conteo(client, auth_headers, manager_a, product_a):
    assert _post(client, auth_headers(manager_a), product_a.id, "adjustment", 3, "compra").status_code == 422


def test_stock_inicial_usa_reason_code(client, auth_headers, db, admin_a):
    r = client.post("/api/products", headers=auth_headers(admin_a), json={"name": "p", "code": "SI-1", "stock": 4})
    assert r.status_code == 201
    m = db.query(models.InventoryMovement).filter_by(product_id=r.json()["id"]).one()
    assert m.reason_code == "stock_inicial"


@pytest.fixture
def history(client, auth_headers, db, manager_a, company_a, make_product):
    """Producto P1 con 3 movimientos y P2 con 2, en fechas distintas."""
    h = auth_headers(manager_a)
    p1 = make_product(company_a, "P1", stock=100, code="P1")
    p2 = make_product(company_a, "P2", stock=100, code="P2")
    _post(client, h, p1.id, "in", 5, "compra")
    _post(client, h, p1.id, "out", 2, "merma")
    _post(client, h, p1.id, "out", 1, "venta")
    _post(client, h, p2.id, "in", 7, "compra")
    _post(client, h, p2.id, "adjustment", 50)
    return p1, p2


def test_filtros_por_producto_tipo_y_motivo(client, auth_headers, manager_a, history):
    p1, p2 = history
    h = auth_headers(manager_a)
    r = client.get(M, params={"product_id": p1.id}, headers=h).json()
    assert r["total"] == 3 and {i["product_id"] for i in r["items"]} == {p1.id}
    r = client.get(M, params={"movement_type": "in"}, headers=h).json()
    assert r["total"] == 2 and all(i["movement_type"] == "in" for i in r["items"])
    r = client.get(M, params={"reason_code": "merma"}, headers=h).json()
    assert r["total"] == 1 and r["items"][0]["reason_code"] == "merma"
    r = client.get(M, params={"product_id": p1.id, "movement_type": "out", "reason_code": "venta"}, headers=h).json()
    assert r["total"] == 1
    item = r["items"][0]
    assert item["product_code"] == "P1" and item["product_name"] == "P1" and item["user_name"] == "manager_a"


def test_filtro_por_fechas_dias_de_lima(client, auth_headers, db, manager_a, history):
    h = auth_headers(manager_a)
    ids = [m.id for m in db.query(models.InventoryMovement).order_by(models.InventoryMovement.id).all()]
    # Mueve el primer movimiento a 2026-01-10 23:30 hora de Lima (= 11/01 04:30 UTC) y el segundo a 11/01 00:30 Lima.
    lima = timezone(timedelta(hours=-5))
    db.query(models.InventoryMovement).filter_by(id=ids[0]).update(
        {"created_at": datetime(2026, 1, 10, 23, 30, tzinfo=lima)})
    db.query(models.InventoryMovement).filter_by(id=ids[1]).update(
        {"created_at": datetime(2026, 1, 11, 0, 30, tzinfo=lima)})
    db.commit()
    r = client.get(M, params={"date_from": "2026-01-10", "date_to": "2026-01-10"}, headers=h).json()
    assert [i["id"] for i in r["items"]] == [ids[0]]
    r = client.get(M, params={"date_from": "2026-01-11", "date_to": "2026-01-11"}, headers=h).json()
    assert [i["id"] for i in r["items"]] == [ids[1]]
    r = client.get(M, params={"date_from": "2026-01-10", "date_to": "2026-01-11"}, headers=h).json()
    assert r["total"] == 2
    r = client.get(M, params={"date_to": "2026-01-10"}, headers=h).json()
    assert r["total"] == 1


def test_paginacion(client, auth_headers, manager_a, history):
    h = auth_headers(manager_a)
    p1 = client.get(M, params={"limit": 2}, headers=h).json()
    assert p1["total"] == 5 and len(p1["items"]) == 2
    p2 = client.get(M, params={"limit": 2, "offset": 2}, headers=h).json()
    p3 = client.get(M, params={"limit": 2, "offset": 4}, headers=h).json()
    ids = [i["id"] for i in p1["items"] + p2["items"] + p3["items"]]
    assert len(ids) == 5 and len(set(ids)) == 5 and ids == sorted(ids, reverse=True)
    assert len(client.get(M, headers=h).json()["items"]) == 5
    assert client.get(M, params={"limit": 201}, headers=h).status_code == 422
    assert client.get(M, params={"limit": 0}, headers=h).status_code == 422
    assert client.get(M, params={"offset": -1}, headers=h).status_code == 422


def test_listado_aislado_por_empresa(client, auth_headers, admin_b, history):
    r = client.get(M, headers=auth_headers(admin_b)).json()
    assert r == {"total": 0, "items": []}


# ─── HU-009 ──────────────────────────────────────────────────────────────────

def test_salida_por_venta_crea_venta_ligada_y_demanda(client, auth_headers, db, manager_a, product_a):
    r = _post(client, auth_headers(manager_a), product_a.id, "out", 3, "venta")
    assert r.status_code == 201
    b = r.json()
    assert (b["previous_stock"], b["new_stock"], b["reason_code"]) == (10, 7, "venta")
    assert stock_of(db, product_a.id) == 7
    sale = db.query(models.Sale).one()
    assert b["reference_id"] == sale.id
    assert sale.source == "inventory" and sale.payment_method == "efectivo" and sale.status == "completed"
    assert sale.notes == "Salida por venta registrada en Inventario"
    assert sale.import_id is None and sale.user_id == manager_a.id
    item = db.query(models.SaleItem).one()
    assert (item.sale_id, item.product_id, item.quantity) == (sale.id, product_a.id, 3)
    assert float(item.unit_price) == 25.0 and float(item.subtotal) == 75.0 and float(sale.total_amount) == 75.0
    mv = db.query(models.InventoryMovement).one()
    assert mv.reference_id == sale.id and mv.movement_type == "out"


@pytest.mark.parametrize("code", ["merma", "uso_interno", "devolucion_proveedor", "otro"])
def test_salidas_sin_venta_no_crean_venta(client, auth_headers, db, manager_a, product_a, code):
    r = _post(client, auth_headers(manager_a), product_a.id, "out", 4, code)
    assert r.status_code == 201 and r.json()["reference_id"] is None
    assert stock_of(db, product_a.id) == 6
    assert db.query(models.Sale).count() == 0 and db.query(models.SaleItem).count() == 0


@pytest.mark.parametrize("code", ["venta", "merma"])
def test_salida_mayor_que_stock_400_sin_efectos(client, auth_headers, db, manager_a, product_a, code):
    r = _post(client, auth_headers(manager_a), product_a.id, "out", 11, code)
    assert r.status_code == 400
    assert stock_of(db, product_a.id) == 10
    assert db.query(models.Sale).count() == 0 and db.query(models.SaleItem).count() == 0
    assert db.query(models.InventoryMovement).count() == 0


@pytest.mark.parametrize("code", ["compra", "devolucion_cliente", "xx", "ajuste_conteo"])
def test_motivo_de_salida_invalido_422(client, auth_headers, db, manager_a, product_a, code):
    assert _post(client, auth_headers(manager_a), product_a.id, "out", 1, code).status_code == 422
    assert stock_of(db, product_a.id) == 10 and db.query(models.Sale).count() == 0


def test_pos_sigue_funcionando_con_reason_code_venta(client, auth_headers, db, cashier_a, product_a):
    r = client.post("/api/sales", json={"items": [{"product_id": product_a.id, "quantity": 2}]},
                    headers=auth_headers(cashier_a))
    assert r.status_code == 201 and r.json()["source"] == "pos"
    mv = db.query(models.InventoryMovement).one()
    assert mv.reason_code == "venta" and mv.reference_id == r.json()["id"]
    assert stock_of(db, product_a.id) == 8


def test_salida_por_venta_cuenta_en_cierre_y_dashboard(client, auth_headers, admin_a, manager_a, product_a):
    _post(client, auth_headers(manager_a), product_a.id, "out", 2, "venta")
    c = client.get("/api/sales/cierre", headers=auth_headers(admin_a)).json()
    assert c["total_ventas"] == 1 and c["total_general"] == 50.0
    d = client.get("/api/inventory/dashboard", headers=auth_headers(admin_a)).json()
    assert d["total_sales_today"] == 50.0


def test_salida_venta_exige_producto_activo_404(client, auth_headers, db, manager_a, product_a):
    db.query(models.Product).filter_by(id=product_a.id).update({"is_active": False})
    db.commit()
    h = auth_headers(manager_a)
    assert _post(client, h, product_a.id, "out", 1, "venta").status_code == 404
    assert stock_of(db, product_a.id) == 10
    assert db.query(models.Sale).count() == 0 and db.query(models.InventoryMovement).count() == 0
    # otros motivos y entradas siguen permitidos con producto inactivo
    assert _post(client, h, product_a.id, "out", 1, "merma").status_code == 201
    assert _post(client, h, product_a.id, "in", 1, "compra").status_code == 201


def test_listado_de_ventas_excluye_importadas_por_defecto(client, auth_headers, db, admin_a, company_a, product_a):
    from decimal import Decimal
    for src in ("pos", "inventory", "import"):
        db.add(models.Sale(company_id=company_a.id, total_amount=Decimal("1"), source=src))
    db.commit()
    h = auth_headers(admin_a)
    default = client.get("/api/sales", headers=h).json()
    assert sorted(s["source"] for s in default) == ["inventory", "pos"]
    incl = client.get("/api/sales", params={"include_imported": "true"}, headers=h).json()
    assert sorted(s["source"] for s in incl) == ["import", "inventory", "pos"]
    assert len(client.get("/api/sales", params={"include_imported": "false"}, headers=h).json()) == 2
