"""Sprint 5 - HU-017: alertas de punto de reorden."""
from datetime import timedelta

import pytest

import models
from services import alerts as alerts_service
from timeutils import lima_day_bounds, today_lima

AL = "/api/alerts"
PAR = "/api/parameters"
SERIES = [2, 4, 4, 4, 5, 5, 7, 9]


def add_sale(db, company, product, qty, day):
    sale = models.Sale(company_id=company.id, sale_date=lima_day_bounds(day)[0] + timedelta(hours=12),
                       total_amount=0, status="completed", source="pos")
    db.add(sale)
    db.flush()
    db.add(models.SaleItem(sale_id=sale.id, product_id=product.id, quantity=qty, unit_price=1, subtotal=qty))
    db.commit()


@pytest.fixture
def ready(client, db, auth_headers, admin_a, company_a, make_product):
    """Producto calculable (serie de referencia, proveedor L=4) con stock 100."""
    h = auth_headers(admin_a)
    assert client.put("/api/settings", json={"min_history_days": 7}, headers=h).status_code == 200
    sup = models.Supplier(company_id=company_a.id, name="Prov", lead_time_days=4)
    db.add(sup)
    db.commit()
    p = make_product(company_a, "Brasier Push Up T34", stock=100, code="BRA-001", supplier_id=sup.id)
    today = today_lima()
    for i, q in enumerate(SERIES):
        add_sale(db, company_a, p, q, today - timedelta(days=len(SERIES) - 1 - i))
    assert client.get(f"{PAR}/{p.id}", headers=h).json()["status"] == "ok"
    return p, h


def pos_sale(client, headers, product, qty):
    r = client.post("/api/sales", json={"items": [{"product_id": product.id, "quantity": qty}],
                                         "payment_method": "efectivo", "discount": 0}, headers=headers)
    assert r.status_code == 201, r.text
    return r


def alerts_of(db, product, alert_type="reorder"):
    db.expire_all()
    return db.query(models.Alert).filter_by(product_id=product.id, alert_type=alert_type).order_by(models.Alert.id).all()


def mk_dead_alert(db, company, product, **kw):
    a = models.Alert(company_id=company.id, product_id=product.id, alert_type="dead_stock",
                     message="stock muerto", stock_at_alert=3, days_without_rotation=120, immobilized_value=30, **kw)
    db.add(a)
    db.commit()
    return a


# ─── Generacion y resolucion (T2) ────────────────────────────────────────────

def test_venta_que_deja_el_stock_en_el_rop_genera_una_alerta_y_no_se_duplica(client, db, auth_headers, cashier_a, ready):
    p, h = ready
    assert alerts_of(db, p) == []
    pos_sale(client, auth_headers(cashier_a), p, 75)
    found = alerts_of(db, p)
    assert len(found) == 1
    a = found[0]
    rop = client.get(f"{PAR}/{p.id}", headers=h).json()["reorder_point"]
    assert a.stock_at_alert == 25 <= rop
    assert float(a.reorder_point_at_alert) == pytest.approx(rop)
    assert a.message == f"BRA-001 Brasier Push Up T34: stock 25 ≤ punto de reorden {rop:.2f}"
    assert a.is_read is False and a.resolved_at is None and a.company_id == p.company_id
    pos_sale(client, auth_headers(cashier_a), p, 1)  # segunda venta con la alerta abierta
    assert len(alerts_of(db, p)) == 1


def test_stock_exactamente_en_el_rop_genera_alerta(client, db, auth_headers, ready):
    p, h = ready
    rop = client.get(f"{PAR}/{p.id}", headers=h).json()["reorder_point"]
    # fijar el stock en el entero del ROP o por debajo (el ajuste recalcula con la misma demanda)
    stock = int(rop)
    assert client.post("/api/inventory/movements", json={"product_id": p.id, "movement_type": "adjustment",
                                                         "quantity": stock}, headers=h).status_code == 201
    assert len(alerts_of(db, p)) == 1


def test_entrada_sobre_el_rop_resuelve_la_alerta_abierta(client, db, auth_headers, cashier_a, ready):
    p, h = ready
    pos_sale(client, auth_headers(cashier_a), p, 75)
    assert len(alerts_of(db, p)) == 1
    assert client.get(f"{AL}/summary", headers=h).json()["unread_reorder"] == 1
    r = client.post("/api/inventory/movements", json={"product_id": p.id, "movement_type": "in", "quantity": 500},
                    headers=h)
    assert r.status_code == 201
    a = alerts_of(db, p)[0]
    assert a.resolved_at is not None
    assert client.get(f"{AL}/summary", headers=h).json()["unread_total"] == 0
    # por defecto no se listan las resueltas; con include_resolved si
    assert client.get(AL, headers=h).json()["items"] == []
    items = client.get(AL, params={"include_resolved": True}, headers=h).json()["items"]
    assert [i["id"] for i in items] == [a.id] and items[0]["is_resolved"] is True


def test_entrada_que_no_supera_el_rop_mantiene_la_alerta(client, db, auth_headers, cashier_a, ready):
    p, h = ready
    pos_sale(client, auth_headers(cashier_a), p, 75)
    assert client.post("/api/inventory/movements", json={"product_id": p.id, "movement_type": "in", "quantity": 1},
                       headers=h).status_code == 201
    found = alerts_of(db, p)
    assert len(found) == 1 and found[0].resolved_at is None


def test_nueva_alerta_tras_resolverse_la_anterior(client, db, auth_headers, cashier_a, ready):
    p, h = ready
    pos_sale(client, auth_headers(cashier_a), p, 75)
    client.post("/api/inventory/movements", json={"product_id": p.id, "movement_type": "in", "quantity": 500}, headers=h)
    pos_sale(client, auth_headers(cashier_a), p, 500)  # vuelve a quedar bajo el ROP
    found = alerts_of(db, p)
    assert len(found) == 2
    assert found[0].resolved_at is not None and found[1].resolved_at is None


def test_productos_no_calculables_no_generan_alertas(client, db, auth_headers, admin_a, company_a, make_product):
    h = auth_headers(admin_a)
    p = make_product(company_a, "Sin historial", stock=5, code="SH")
    assert client.post("/api/inventory/movements", json={"product_id": p.id, "movement_type": "adjustment",
                                                         "quantity": 0}, headers=h).status_code == 201
    assert client.get(f"{PAR}/{p.id}", headers=h).json()["status"] != "ok"
    assert db.query(models.Alert).count() == 0
    # sin tiempo de entrega tampoco
    q = make_product(company_a, "Sin proveedor", stock=1, code="SP")
    today = today_lima()
    for i, qty in enumerate(SERIES):
        add_sale(db, company_a, q, qty, today - timedelta(days=len(SERIES) - 1 - i))
    client.get(f"{PAR}/{q.id}", headers=h)
    client.post("/api/inventory/movements", json={"product_id": q.id, "movement_type": "adjustment", "quantity": 0}, headers=h)
    assert db.query(models.Alert).count() == 0


def test_recalculo_de_la_empresa_genera_alertas(client, db, auth_headers, ready):
    p, h = ready
    db.query(models.Product).filter_by(id=p.id).update({"stock": 3})  # cambio directo, sin disparar nada
    db.commit()
    assert alerts_of(db, p) == []
    assert client.post(f"{PAR}/recalculate", headers=h).status_code == 200
    assert len(alerts_of(db, p)) == 1


def test_alertas_aisladas_por_empresa(client, db, auth_headers, cashier_a, admin_b, ready):
    p, h = ready
    pos_sale(client, auth_headers(cashier_a), p, 75)
    assert client.get(AL, headers=auth_headers(admin_b)).json() == {"total": 0, "limit": 50, "offset": 0, "items": []}
    alert_id = alerts_of(db, p)[0].id
    assert client.put(f"{AL}/{alert_id}/read", headers=auth_headers(admin_b)).status_code == 404
    assert client.get(f"{AL}/summary", headers=auth_headers(admin_b)).json()["unread_total"] == 0


def test_una_falla_al_evaluar_alertas_no_rompe_ninguna_operacion(client, db, monkeypatch, auth_headers, cashier_a, ready):
    p, h = ready

    def boom(*a, **k):
        raise RuntimeError("fallo simulado")

    monkeypatch.setattr(alerts_service, "evaluate_reorder_product", boom)
    r = pos_sale(client, auth_headers(cashier_a), p, 75)
    assert db.query(models.Sale).filter(models.Sale.id == r.json()["id"]).count() == 1
    assert client.get(f"{PAR}/{p.id}", headers=h).json()["reorder_point"] is not None  # el recalculo se conservo
    assert client.post("/api/inventory/movements", json={"product_id": p.id, "movement_type": "in", "quantity": 5},
                       headers=h).status_code == 201
    assert client.post("/api/inventory/movements", json={"product_id": p.id, "movement_type": "out", "quantity": 1,
                                                         "reason_code": "merma"}, headers=h).status_code == 201
    assert client.post(f"{PAR}/recalculate", headers=h).status_code == 200
    assert db.query(models.Alert).count() == 0


# ─── Endpoints (T3) ──────────────────────────────────────────────────────────

def test_marcar_como_leida_registra_usuario_y_fecha(client, db, auth_headers, cashier_a, manager_a, ready):
    p, h = ready
    pos_sale(client, auth_headers(cashier_a), p, 75)
    a = alerts_of(db, p)[0]
    r = client.put(f"{AL}/{a.id}/read", headers=auth_headers(manager_a))
    assert r.status_code == 200
    body = r.json()
    assert body["is_read"] is True and body["read_by"] == manager_a.id and body["read_at"]
    db.expire_all()
    a = db.get(models.Alert, a.id)
    assert a.is_read and a.read_by == manager_a.id and a.read_at is not None
    first = a.read_at
    # repetir no cambia quien ni cuando
    client.put(f"{AL}/{a.id}/read", headers=h)
    db.expire_all()
    assert db.get(models.Alert, a.id).read_by == manager_a.id and db.get(models.Alert, a.id).read_at == first
    assert client.put(f"{AL}/99999/read", headers=h).status_code == 404


def test_el_encargado_no_ve_las_alertas_de_stock_muerto(client, db, auth_headers, manager_a, ready, company_a):
    p, h = ready
    dead = mk_dead_alert(db, company_a, p)
    hm = auth_headers(manager_a)
    assert client.get(AL, headers=hm).json()["items"] == []
    assert client.get(AL, params={"type": "dead_stock"}, headers=hm).json()["items"] == []
    assert client.put(f"{AL}/{dead.id}/read", headers=hm).status_code == 404
    assert client.get(f"{AL}/summary", headers=hm).json() == {"unread_total": 0, "unread_reorder": 0, "unread_dead_stock": 0}
    assert client.post(f"{AL}/read-all", params={"type": "dead_stock"}, headers=hm).json() == {"marked": 0}
    assert client.post(f"{AL}/read-all", headers=hm).json() == {"marked": 0}
    db.expire_all()
    assert db.get(models.Alert, dead.id).is_read is False
    # la administradora si
    assert [i["id"] for i in client.get(AL, headers=h).json()["items"]] == [dead.id]
    assert client.get(f"{AL}/summary", headers=h).json() == {"unread_total": 1, "unread_reorder": 0, "unread_dead_stock": 1}


@pytest.mark.parametrize("method,path", [("get", AL), ("get", f"{AL}/summary"), ("put", f"{AL}/1/read"),
                                         ("post", f"{AL}/read-all")])
def test_cajero_recibe_403_y_anonimo_401(client, auth_headers, cashier_a, method, path):
    assert getattr(client, method)(path, headers=auth_headers(cashier_a)).status_code == 403
    assert getattr(client, method)(path).status_code == 401


def test_resumen_cuenta_solo_no_leidas_y_no_resueltas(client, db, auth_headers, cashier_a, ready, company_a, make_product):
    p, h = ready
    pos_sale(client, auth_headers(cashier_a), p, 75)  # reorder abierta
    d1 = mk_dead_alert(db, company_a, p)
    d2 = mk_dead_alert(db, company_a, p, is_read=True)
    d3 = mk_dead_alert(db, company_a, p, resolved_at=models.func.now())
    assert client.get(f"{AL}/summary", headers=h).json() == {"unread_total": 2, "unread_reorder": 1, "unread_dead_stock": 1}
    client.put(f"{AL}/{alerts_of(db, p)[0].id}/read", headers=h)
    assert client.get(f"{AL}/summary", headers=h).json() == {"unread_total": 1, "unread_reorder": 0, "unread_dead_stock": 1}
    assert d2.id and d3.id and d1.id


def test_filtros_status_type_y_paginacion(client, db, auth_headers, cashier_a, ready, company_a):
    p, h = ready
    pos_sale(client, auth_headers(cashier_a), p, 75)
    reorder_id = alerts_of(db, p)[0].id
    d_read = mk_dead_alert(db, company_a, p, is_read=True)
    d_unread = mk_dead_alert(db, company_a, p)
    ids = lambda **q: sorted(i["id"] for i in client.get(AL, params=q, headers=h).json()["items"])  # noqa: E731
    assert ids() == sorted([reorder_id, d_read.id, d_unread.id])
    assert ids(status="unread") == sorted([reorder_id, d_unread.id])
    assert ids(status="read") == [d_read.id]
    assert ids(type="reorder") == [reorder_id]
    assert ids(type="dead_stock", status="unread") == [d_unread.id]
    assert client.get(AL, params={"type": "otro"}, headers=h).status_code == 422
    assert client.get(AL, params={"status": "x"}, headers=h).status_code == 422
    page = client.get(AL, params={"limit": 2, "offset": 0}, headers=h).json()
    assert page["total"] == 3 and len(page["items"]) == 2
    assert len(client.get(AL, params={"limit": 2, "offset": 2}, headers=h).json()["items"]) == 1
    first = client.get(AL, headers=h).json()["items"][0]
    assert {"product_code", "product_name", "message", "stock_at_alert", "created_at", "is_resolved"} <= set(first)


def test_marcar_todas_con_tipo_opcional(client, db, auth_headers, cashier_a, admin_a, ready, company_a):
    p, h = ready
    pos_sale(client, auth_headers(cashier_a), p, 75)
    mk_dead_alert(db, company_a, p)
    assert client.post(f"{AL}/read-all", params={"type": "dead_stock"}, headers=h).json() == {"marked": 1}
    assert client.get(f"{AL}/summary", headers=h).json() == {"unread_total": 1, "unread_reorder": 1, "unread_dead_stock": 0}
    assert client.post(f"{AL}/read-all", headers=h).json() == {"marked": 1}
    assert client.get(f"{AL}/summary", headers=h).json()["unread_total"] == 0
    db.expire_all()
    assert all(a.read_by == admin_a.id for a in db.query(models.Alert).all())


def test_alerta_de_stock_muerto_se_resuelve_con_stock_cero_o_nueva_venta(client, db, auth_headers, cashier_a, ready, company_a,
                                                                       make_product):
    p, h = ready
    d = mk_dead_alert(db, company_a, p)
    # una venta posterior a la alerta la resuelve (la evaluacion corre tras la venta)
    pos_sale(client, auth_headers(cashier_a), p, 1)
    db.expire_all()
    assert db.get(models.Alert, d.id).resolved_at is not None
    q = make_product(company_a, "Otro", stock=4, code="OT")
    d2 = mk_dead_alert(db, company_a, q)
    assert client.post("/api/inventory/movements", json={"product_id": q.id, "movement_type": "adjustment",
                                                         "quantity": 0}, headers=h).status_code == 201
    db.expire_all()
    assert db.get(models.Alert, d2.id).resolved_at is not None
