"""QA Sprint 5: verificacion independiente de HU-017, HU-018 y HU-019 (calculos a mano, ciclo de vida de alertas)."""
from datetime import timedelta

import pytest

import models
from services import scheduler
from timeutils import lima_day_bounds, today_lima

DS = "/api/dead-stock"
AL = "/api/alerts"
PAR = "/api/parameters"
SERIES = [2, 4, 4, 4, 5, 5, 7, 9]


def at(days_ago, hour=12, minute=0):
    return lima_day_bounds(today_lima() - timedelta(days=days_ago))[0] + timedelta(hours=hour, minutes=minute)


def entry(db, company, product, days_ago, qty=10, **kw):
    db.add(models.InventoryMovement(company_id=company.id, product_id=product.id, movement_type="in", quantity=qty,
                                    previous_stock=0, new_stock=qty, created_at=at(days_ago, **kw)))
    db.commit()


def sale(db, company, product, days_ago, qty=1, status="completed", source="pos", **kw):
    s = models.Sale(company_id=company.id, sale_date=at(days_ago, **kw), total_amount=0, status=status, source=source)
    db.add(s)
    db.flush()
    db.add(models.SaleItem(sale_id=s.id, product_id=product.id, quantity=qty, unit_price=1, subtotal=qty))
    db.commit()


def prod(db, make_product, company, code, stock, cost, **kw):
    p = make_product(company, code, stock=stock, code=code, **kw)
    db.query(models.Product).filter_by(id=p.id).update({"unit_cost": cost})
    db.commit()
    return p


@pytest.fixture
def hand(db, company_a, make_product):
    """Escenario calculado a mano (hoy = T). Costos en soles.
    A stock 15 x 12.50, entrada T-200, ventas T-150 y T-120      -> 120 d, 187.50
    B stock 4 x 20, SIN entradas, ventas T-200 y T-130 (D-09)    -> 130 d, 80.00
    C stock 10 x 5, entrada T-90 exacto, sin ventas              -> 90 d (borde de antiguedad), 50.00
    D stock 10 x 5, entrada T-89, sin ventas                      -> omitido (antiguedad < 90)
    E stock 6 x 10, entrada T-300, ultima venta T-89              -> 89 d: no entra
    F stock 3 x 100, entrada T-400, ultima venta T-90 (23:30 Lima) -> 90 d, 300.00 (borde de umbral y de zona horaria)
    G stock 7 x 10, sin movimientos                               -> incidencia (cuenta en el inventario: 70)
    H stock 0, entrada T-400                                      -> excluido
    J stock 2 x 10, entrada T-400, sin ventas                     -> 400 d, 20.00
    Inventario = 187.5+80+50+50+60+300+70+20 = 817.50
    Umbral 90: A,B,C,F,J = 637.50 -> 77.98 % (637.5/817.5), max 400
    Umbral 180: J = 20.00 -> 2.45 %, max 400   Umbral 365: igual que 180
    """
    c = company_a
    P = {
        "A": prod(db, make_product, c, "A", 15, "12.50"), "B": prod(db, make_product, c, "B", 4, "20.00"),
        "C": prod(db, make_product, c, "C", 10, "5.00"), "D": prod(db, make_product, c, "D", 10, "5.00"),
        "E": prod(db, make_product, c, "E", 6, "10.00"), "F": prod(db, make_product, c, "F", 3, "100.00"),
        "G": prod(db, make_product, c, "G", 7, "10.00"), "H": prod(db, make_product, c, "H", 0, "10.00"),
        "J": prod(db, make_product, c, "J", 2, "10.00"),
    }
    entry(db, c, P["A"], 200)
    sale(db, c, P["A"], 150)
    sale(db, c, P["A"], 120)
    sale(db, c, P["B"], 200)
    sale(db, c, P["B"], 130)
    entry(db, c, P["C"], 90)
    entry(db, c, P["D"], 89)
    entry(db, c, P["E"], 300)
    sale(db, c, P["E"], 89)
    entry(db, c, P["F"], 400)
    sale(db, c, P["F"], 90, hour=23, minute=30)
    entry(db, c, P["H"], 400)
    entry(db, c, P["J"], 400)
    return P


def test_calculo_a_mano_umbral_90(client, auth_headers, admin_a, hand):
    b = client.get(DS, params={"threshold": 90}, headers=auth_headers(admin_a)).json()
    rows = {i["code"]: i for i in b["items"]}
    assert set(rows) == {"A", "B", "C", "F", "J"}
    assert (rows["A"]["days_without_rotation"], rows["A"]["immobilized_value"]) == (120, 187.50)
    assert (rows["B"]["days_without_rotation"], rows["B"]["immobilized_value"]) == (130, 80.0)
    assert (rows["C"]["days_without_rotation"], rows["C"]["last_sale_date"]) == (90, None)
    assert (rows["F"]["days_without_rotation"], rows["F"]["immobilized_value"]) == (90, 300.0)
    assert (rows["J"]["days_without_rotation"], rows["J"]["immobilized_value"]) == (400, 20.0)
    assert b["total_immobilized_value"] == 637.50 and b["inventory_total_value"] == 817.50
    assert b["immobilized_percentage"] == 77.98 and b["max_days_without_rotation"] == 400
    assert b["products_count"] == 5
    assert [i["code"] for i in b["incidents"]] == ["G"]


@pytest.mark.parametrize("threshold", [180, 365])
def test_calculo_a_mano_umbral_180_y_365(client, auth_headers, admin_a, hand, threshold):
    b = client.get(DS, params={"threshold": threshold}, headers=auth_headers(admin_a)).json()
    assert [i["code"] for i in b["items"]] == ["J"]
    assert b["total_immobilized_value"] == 20.0 and b["inventory_total_value"] == 817.50
    assert b["immobilized_percentage"] == 2.45 and b["max_days_without_rotation"] == 400


def test_ejecucion_guardada_coincide_con_el_analisis_y_umbral_180_en_cuerpo(client, db, auth_headers, admin_a, hand):
    h = auth_headers(admin_a)
    live = client.get(DS, params={"threshold": 180}, headers=h).json()
    r = client.post(f"{DS}/run", json={"threshold_days": 180}, headers=h)
    assert r.status_code == 201, r.text
    d = r.json()
    for k in ("threshold_days", "products_count", "total_immobilized_value", "inventory_total_value",
              "immobilized_percentage", "max_days_without_rotation", "items"):
        assert d[k] == live[k], k
    run = db.get(models.DeadStockRun, d["run"]["id"])
    assert run.threshold_days == 180 and run.trigger == "manual" and run.products_count == 1
    assert d["run"]["trigger"] == "manual" and d["run"]["user_name"]
    assert client.get(f"{DS}/runs/{run.id}", headers=h).json()["items"] == live["items"]


@pytest.mark.parametrize("kw", [{"json": {"threshold_days": 120}}, {"params": {"threshold": 120}}])
def test_umbral_120_da_422_y_no_guarda_nada(client, db, auth_headers, admin_a, hand, kw):
    h = auth_headers(admin_a)
    assert client.post(f"{DS}/run", headers=h, **kw).status_code == 422
    assert client.get(DS, params={"threshold": 120}, headers=h).status_code == 422
    assert db.query(models.DeadStockRun).count() == 0 and db.query(models.Alert).count() == 0


def test_dos_ejecuciones_no_duplican_alertas_y_otro_umbral_no_resuelve(client, db, auth_headers, admin_a, hand):
    h = auth_headers(admin_a)
    client.post(f"{DS}/run", json={"threshold_days": 90}, headers=h)
    client.post(f"{DS}/run", json={"threshold_days": 90}, headers=h)
    db.expire_all()
    q = db.query(models.Alert).filter_by(alert_type="dead_stock")
    assert q.count() == 5 and q.filter(models.Alert.resolved_at.is_(None)).count() == 5
    assert client.get(f"{AL}/summary", headers=h).json()["unread_dead_stock"] == 5
    # umbral distinto al de la empresa (90): no resuelve ni crea duplicados
    client.post(f"{DS}/run", json={"threshold_days": 365}, headers=h)
    db.expire_all()
    assert q.count() == 5 and q.filter(models.Alert.resolved_at.is_(None)).count() == 5
    assert client.get(f"{AL}/summary", headers=h).json()["unread_dead_stock"] == 5


def test_ejecucion_con_el_umbral_de_la_empresa_resuelve_las_que_ya_no_califican(client, db, auth_headers, admin_a, hand):
    h = auth_headers(admin_a)
    client.post(f"{DS}/run", json={"threshold_days": 90}, headers=h)
    q = db.query(models.Alert).filter_by(alert_type="dead_stock")
    pid = q.first().product_id
    db.query(models.Product).filter_by(id=pid).update({"stock": 0})  # sin pasar por los endpoints
    db.commit()
    client.post(f"{DS}/run", json={"threshold_days": 365}, headers=h)
    db.expire_all()
    assert db.query(models.Alert).filter_by(product_id=pid, alert_type="dead_stock").one().resolved_at is None
    client.post(f"{DS}/run", json={"threshold_days": 90}, headers=h)
    db.expire_all()
    assert db.query(models.Alert).filter_by(product_id=pid, alert_type="dead_stock").one().resolved_at is not None
    assert q.filter(models.Alert.resolved_at.is_(None)).count() == 4


def test_producto_vendido_o_desactivado_resuelve_alerta_y_sale_del_analisis(client, db, auth_headers, admin_a, cashier_a, hand):
    h = auth_headers(admin_a)
    client.post(f"{DS}/run", json={"threshold_days": 90}, headers=h)
    r = client.post("/api/sales", json={"items": [{"product_id": hand["A"].id, "quantity": 1}],
                                         "payment_method": "efectivo", "discount": 0}, headers=auth_headers(cashier_a))
    assert r.status_code == 201, r.text
    db.expire_all()
    a = db.query(models.Alert).filter_by(product_id=hand["A"].id, alert_type="dead_stock").one()
    assert a.resolved_at is not None
    db.query(models.Product).filter_by(id=hand["J"].id).update({"is_active": False})
    db.commit()
    b = client.get(DS, params={"threshold": 90}, headers=h).json()
    assert "J" not in {i["code"] for i in b["items"]}
    assert b["inventory_total_value"] == 817.50 - 20.0 - 12.50  # J inactivo; A paso de 15 a 14 unidades
    client.post(f"{DS}/run", json={"threshold_days": 90}, headers=h)
    db.expire_all()
    j = db.query(models.Alert).filter_by(product_id=hand["J"].id, alert_type="dead_stock").one()
    assert j.resolved_at is not None


def test_aislamiento_alertas_y_ejecuciones_entre_empresas(client, db, auth_headers, admin_a, admin_b, hand):
    ha, hb = auth_headers(admin_a), auth_headers(admin_b)
    run_id = client.post(f"{DS}/run", json={"threshold_days": 90}, headers=ha).json()["run"]["id"]
    alert_id = db.query(models.Alert).first().id
    assert client.put(f"{AL}/{alert_id}/read", headers=hb).status_code == 404
    assert client.get(AL, headers=hb).json()["items"] == []
    assert client.get(f"{AL}/summary", headers=hb).json()["unread_total"] == 0
    assert client.post(f"{AL}/read-all", headers=hb).json() == {"marked": 0}
    assert client.get(f"{DS}/runs", headers=hb).json() == []
    assert client.get(f"{DS}/runs/{run_id}", headers=hb).status_code == 404
    assert client.get(DS, params={"threshold": 90}, headers=hb).json()["items"] == []
    db.expire_all()
    assert db.get(models.Alert, alert_id).is_read is False


@pytest.mark.parametrize("method,path", [("get", DS), ("post", f"{DS}/run"), ("get", f"{DS}/runs"), ("get", f"{DS}/runs/1")])
def test_dead_stock_prohibido_para_encargado_y_cajero(client, auth_headers, manager_a, cashier_a, method, path):
    for u in (manager_a, cashier_a):
        assert getattr(client, method)(path, headers=auth_headers(u)).status_code == 403
    assert getattr(client, method)(path).status_code == 401


def test_planificador_registra_diario_0230_y_abc_mensual():
    s = scheduler.build_scheduler()
    d, m = s.get_job(scheduler.DAILY_JOB_ID), s.get_job(scheduler.JOB_ID)
    fd = {f.name: str(f) for f in d.trigger.fields}
    fm = {f.name: str(f) for f in m.trigger.fields}
    assert (fd["hour"], fd["minute"], fd["day"]) == ("2", "30", "*") and str(d.trigger.timezone) == "America/Lima"
    assert (fm["day"], fm["hour"], fm["minute"]) == ("1", "2", "0")
    assert {j.id for j in s.get_jobs()} == {scheduler.DAILY_JOB_ID, scheduler.JOB_ID}


# ─── HU-017: ciclo de vida de alertas de reposicion de punta a punta ─────────

def test_ciclo_de_vida_de_alertas_de_reposicion(client, db, auth_headers, admin_a, manager_a, cashier_a, company_a, make_product):
    ha, hm, hc = auth_headers(admin_a), auth_headers(manager_a), auth_headers(cashier_a)
    assert client.put("/api/settings", json={"min_history_days": 7}, headers=ha).status_code == 200
    sup = models.Supplier(company_id=company_a.id, name="Prov", lead_time_days=4)
    db.add(sup)
    db.commit()
    p = make_product(company_a, "Brasier Push Up T34", stock=100, code="BRA-001", supplier_id=sup.id)
    for i, q in enumerate(SERIES):
        sale(db, company_a, p, len(SERIES) - 1 - i, qty=q)
    par = client.get(f"{PAR}/{p.id}", headers=ha).json()
    assert par["status"] == "ok"
    rop = par["reorder_point"]

    def pos(qty):
        return client.post("/api/sales", json={"items": [{"product_id": p.id, "quantity": qty}],
                                               "payment_method": "efectivo", "discount": 0}, headers=hc)

    assert client.get(f"{AL}/summary", headers=ha).json()["unread_total"] == 0
    stock_after = int(rop)
    assert pos(100 - stock_after).status_code == 201  # deja el stock en floor(ROP) <= ROP
    items = client.get(AL, headers=ha).json()["items"]
    assert len(items) == 1 and items[0]["alert_type"] == "reorder"
    rop = client.get(f"{PAR}/{p.id}", headers=ha).json()["reorder_point"]  # la venta recalculo el ROP
    assert items[0]["message"] == f"BRA-001 Brasier Push Up T34: stock {stock_after} ≤ punto de reorden {rop:.2f}"
    assert pos(1).status_code == 201
    assert len(client.get(AL, headers=ha).json()["items"]) == 1  # no se duplica
    assert client.get(f"{AL}/summary", headers=ha).json() == {"unread_total": 1, "unread_reorder": 1, "unread_dead_stock": 0}
    assert client.get(f"{AL}/summary", headers=hm).json()["unread_reorder"] == 1
    assert client.get(AL, headers=hc).status_code == 403
    dead = models.Alert(company_id=company_a.id, product_id=p.id, alert_type="dead_stock", message="x", stock_at_alert=1)
    db.add(dead)
    db.commit()
    assert client.get(f"{AL}/summary", headers=hm).json()["unread_total"] == 1  # el encargado no cuenta la de stock muerto
    assert client.put(f"{AL}/{dead.id}/read", headers=hm).status_code == 404
    aid = items[0]["id"]
    r = client.put(f"{AL}/{aid}/read", headers=hm).json()
    assert r["is_read"] and r["read_by"] == manager_a.id and r["read_at"]
    assert client.get(f"{AL}/summary", headers=ha).json() == {"unread_total": 1, "unread_reorder": 0, "unread_dead_stock": 1}
    assert client.post("/api/inventory/movements", json={"product_id": p.id, "movement_type": "in", "quantity": 500},
                       headers=hm).status_code == 201
    db.expire_all()
    assert db.get(models.Alert, aid).resolved_at is not None
    assert client.get(AL, params={"type": "reorder"}, headers=ha).json()["items"] == []
    assert len(client.get(AL, params={"type": "reorder", "include_resolved": True}, headers=ha).json()["items"]) == 1
    assert client.post(f"{AL}/read-all", params={"type": "reorder"}, headers=ha).json() == {"marked": 0}
    assert client.post(f"{AL}/read-all", params={"type": "dead_stock"}, headers=ha).json() == {"marked": 1}
