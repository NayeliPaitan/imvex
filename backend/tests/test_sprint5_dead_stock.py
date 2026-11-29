"""Sprint 5 - HU-018, HU-019 y job diario: capital inmovilizado."""
from datetime import date, timedelta
from decimal import Decimal

import pytest

import models
from services import dead_stock_runner, scheduler
from services.dead_stock import NO_MOVEMENTS, detect_dead_stock
from timeutils import lima_day_bounds, today_lima

TODAY = date(2026, 11, 28)
DS = "/api/dead-stock"


def ago(n, today=TODAY):
    return today - timedelta(days=n)


def item(pid=1, stock=5, cost="10.00", entry=None, first_sale=None, last_sale=None):
    return {"product_id": pid, "stock": stock, "unit_cost": Decimal(cost), "first_entry_date": entry,
            "first_sale_date": first_sale, "last_sale_date": last_sale}


def detect(items, threshold=90):
    return detect_dead_stock(items, threshold, TODAY)


# ─── detect_dead_stock: casos calculados a mano ──────────────────────────────

def test_antiguedad_de_89_dias_se_omite():
    assert detect([item(entry=ago(89))]) == ([], [])


def test_antiguedad_de_90_dias_sin_ventas_con_umbral_90_se_incluye():
    found, inc = detect([item(entry=ago(90))])
    assert inc == []
    assert len(found) == 1
    assert found[0]["days_without_rotation"] == 90 and found[0]["age_days"] == 90
    assert found[0]["immobilized_value"] == Decimal("50.00") and found[0]["last_sale_date"] is None


def test_sin_ventas_los_dias_sin_rotacion_son_la_antiguedad_y_el_umbral_los_filtra():
    found, _ = detect([item(entry=ago(150))], threshold=180)
    assert found == []
    found, _ = detect([item(entry=ago(200))], threshold=180)
    assert found[0]["days_without_rotation"] == 200


def test_ultima_venta_hace_100_dias_entra_con_90_y_no_con_180():
    it = item(entry=ago(365), first_sale=ago(300), last_sale=ago(100))
    found, _ = detect([it], 90)
    assert found[0]["days_without_rotation"] == 100 and found[0]["last_sale_date"] == ago(100)
    assert detect([it], 180) == ([], [])


def test_ultima_venta_hace_89_dias_no_entra_con_90():
    assert detect([item(entry=ago(365), last_sale=ago(89))], 90) == ([], [])
    assert len(detect([item(entry=ago(365), last_sale=ago(90))], 90)[0]) == 1


def test_sin_entradas_se_usa_la_primera_venta_d09():
    found, inc = detect([item(first_sale=ago(200), last_sale=ago(120))], 90)
    assert inc == []
    assert found[0]["days_without_rotation"] == 120 and found[0]["age_days"] == 200
    # la antiguedad tambien se mide desde la primera venta: 89 dias de primera venta se omite
    assert detect([item(first_sale=ago(89), last_sale=ago(89))]) == ([], [])


def test_la_primera_entrada_prevalece_sobre_la_primera_venta():
    found, _ = detect([item(entry=ago(100), first_sale=ago(200), last_sale=ago(95))])
    assert found[0]["age_days"] == 100 and found[0]["days_without_rotation"] == 95


def test_sin_entradas_ni_ventas_genera_incidencia_y_continua():
    found, inc = detect([item(pid=7), item(pid=8, entry=ago(120))])
    assert inc == [{"product_id": 7, "message": NO_MOVEMENTS}]
    assert [f["product_id"] for f in found] == [8]


def test_stock_cero_se_excluye_y_el_valor_es_stock_por_costo():
    assert detect([item(stock=0, entry=ago(300)), item(pid=2, stock=-1, entry=ago(300))]) == ([], [])
    # el stock 0 sin movimientos tampoco genera incidencia (se excluye antes)
    assert detect([item(stock=0)]) == ([], [])
    found, _ = detect([item(stock=15, cost="12.50", entry=ago(300))])
    assert found[0]["immobilized_value"] == Decimal("187.50")


def test_el_umbral_de_antiguedad_es_fijo_de_90_dias_aun_con_umbral_menor():
    # umbral de rotacion 90, pero una antiguedad de 80 dias se omite siempre (D-24)
    assert detect([item(entry=ago(80), last_sale=ago(80))]) == ([], [])


# ─── Ayudas con base de datos ────────────────────────────────────────────────

def noon(day):
    return lima_day_bounds(day)[0] + timedelta(hours=12)


def add_entry(db, company, product, days_ago, qty=10):
    db.add(models.InventoryMovement(company_id=company.id, product_id=product.id, movement_type="in", quantity=qty,
                                    previous_stock=0, new_stock=qty, created_at=noon(today_lima() - timedelta(days=days_ago))))
    db.commit()


def add_sale(db, company, product, days_ago, source="pos", status="completed", qty=1):
    sale = models.Sale(company_id=company.id, sale_date=noon(today_lima() - timedelta(days=days_ago)), total_amount=0,
                       status=status, source=source)
    db.add(sale)
    db.flush()
    db.add(models.SaleItem(sale_id=sale.id, product_id=product.id, quantity=qty, unit_price=1, subtotal=qty))
    db.commit()


def set_cost(db, product, cost):
    db.query(models.Product).filter_by(id=product.id).update({"unit_cost": cost})
    db.commit()


@pytest.fixture
def scenario(db, company_a, make_product):
    """Costo 10.00 salvo indicacion. Valores esperados con umbral 90:
    X: stock 10, entrada hace 200 d, ultima venta hace 100 d -> 100 dias, S/ 100.00
    Y: stock 5, entrada hace 100 d, sin ventas             -> 100 dias, S/ 50.00 (costo 10)
    Z: stock 0 antiguo -> excluido            W: entrada hace 30 d -> omitido
    V: vendio hace 20 d -> no entra           U: venta importada hace 10 d -> no entra (D-21)
    T: merma hace 5 d (no es venta), entrada hace 300 d -> entra con 300 dias, stock 2, costo 7.50 = 15.00
    I: inactivo -> excluido
    """
    P = {}
    for name, stock in [("X", 10), ("Y", 5), ("Z", 0), ("W", 8), ("V", 4), ("U", 3), ("T", 2)]:
        P[name] = make_product(company_a, name, stock=stock, code=name)
    P["I"] = make_product(company_a, "I", stock=9, code="I", is_active=False)
    set_cost(db, P["T"], "7.50")
    add_entry(db, company_a, P["X"], 200)
    add_sale(db, company_a, P["X"], 150)
    add_sale(db, company_a, P["X"], 100)
    add_entry(db, company_a, P["Y"], 100)
    add_entry(db, company_a, P["Z"], 400)
    add_entry(db, company_a, P["W"], 30)
    add_entry(db, company_a, P["V"], 300)
    add_sale(db, company_a, P["V"], 20)
    add_entry(db, company_a, P["U"], 300)
    add_sale(db, company_a, P["U"], 10, source="import")
    add_entry(db, company_a, P["T"], 300)
    db.add(models.InventoryMovement(company_id=company_a.id, product_id=P["T"].id, movement_type="out", quantity=1,
                                    previous_stock=3, new_stock=2, reason_code="merma",
                                    created_at=noon(today_lima() - timedelta(days=5))))
    add_entry(db, company_a, P["I"], 500)
    db.commit()
    return P


# ─── HU-018 / HU-019: analisis en vivo ───────────────────────────────────────

def test_analisis_calcula_dias_valor_porcentaje_y_maximo(client, auth_headers, admin_a, scenario):
    r = client.get(DS, params={"threshold": 90}, headers=auth_headers(admin_a))
    assert r.status_code == 200, r.text
    b = r.json()
    rows = {i["code"]: i for i in b["items"]}
    assert set(rows) == {"X", "Y", "T"}
    assert rows["X"]["days_without_rotation"] == 100 and rows["X"]["immobilized_value"] == 100.0
    assert rows["X"]["last_sale_date"] == (today_lima() - timedelta(days=100)).isoformat()
    assert rows["Y"]["days_without_rotation"] == 100 and rows["Y"]["immobilized_value"] == 50.0
    assert rows["Y"]["last_sale_date"] is None
    assert rows["T"]["days_without_rotation"] == 300 and rows["T"]["immobilized_value"] == 15.0
    assert rows["T"]["unit_cost"] == 7.5 and rows["T"]["stock"] == 2
    assert [i["code"] for i in b["items"]] == ["X", "Y", "T"]  # por valor inmovilizado descendente
    assert b["products_count"] == 3 and b["threshold_days"] == 90
    assert b["total_immobilized_value"] == pytest.approx(165.0)
    # inventario: activos con stock > 0: X100 + Y50 + W80 + V40 + U30 + T15 = 315
    assert b["inventory_total_value"] == pytest.approx(315.0)
    assert b["immobilized_percentage"] == pytest.approx(round(165 / 315 * 100, 2))
    assert b["max_days_without_rotation"] == 300
    assert b["incidents"] == []


def test_cambiar_el_umbral_cambia_la_lista_sin_guardar_nada(client, db, auth_headers, admin_a, scenario):
    h = auth_headers(admin_a)
    ids = lambda t: [i["code"] for i in client.get(DS, params={"threshold": t}, headers=h).json()["items"]]  # noqa: E731
    assert ids(90) == ["X", "Y", "T"]
    assert ids(180) == ["T"]
    assert ids(365) == []
    b = client.get(DS, params={"threshold": 365}, headers=h).json()
    assert b["products_count"] == 0 and b["total_immobilized_value"] == 0
    assert b["immobilized_percentage"] == 0.0 and b["max_days_without_rotation"] is None
    assert db.query(models.DeadStockRun).count() == 0
    assert db.query(models.DeadStockRecord).count() == 0
    assert db.query(models.Alert).count() == 0


@pytest.mark.parametrize("value", ["100", "0", "-90", "abc", "91"])
def test_umbral_invalido_422(client, auth_headers, admin_a, value):
    assert client.get(DS, params={"threshold": value}, headers=auth_headers(admin_a)).status_code == 422


def test_umbral_por_defecto_es_el_de_la_empresa(client, auth_headers, admin_a, scenario):
    h = auth_headers(admin_a)
    assert client.get(DS, headers=h).json()["threshold_days"] == 90
    assert client.put("/api/settings", json={"dead_stock_days": 180}, headers=h).status_code == 200
    b = client.get(DS, headers=h).json()
    assert b["threshold_days"] == 180 and [i["code"] for i in b["items"]] == ["T"]


def test_valor_de_inventario_cero_da_porcentaje_nulo(client, auth_headers, admin_a):
    b = client.get(DS, headers=auth_headers(admin_a)).json()
    assert b["inventory_total_value"] == 0 and b["immobilized_percentage"] is None and b["items"] == []


def test_producto_sin_movimientos_genera_incidencia(client, auth_headers, admin_a, company_a, make_product):
    p = make_product(company_a, "Fantasma", stock=4, code="FAN")
    b = client.get(DS, headers=auth_headers(admin_a)).json()
    assert b["items"] == []
    assert b["incidents"] == [{"product_id": p.id, "message": NO_MOVEMENTS, "code": "FAN", "name": "Fantasma"}]


def test_producto_sin_entradas_usa_la_primera_venta_d09(client, db, auth_headers, admin_a, company_a, make_product):
    p = make_product(company_a, "Importado", stock=6, code="IMP")
    add_sale(db, company_a, p, 200, source="import")
    add_sale(db, company_a, p, 120, source="import")
    b = client.get(DS, headers=auth_headers(admin_a)).json()
    assert [(i["code"], i["days_without_rotation"]) for i in b["items"]] == [("IMP", 120)]


def test_ventas_anuladas_no_cuentan_como_rotacion(client, db, auth_headers, admin_a, company_a, make_product):
    p = make_product(company_a, "Anulada", stock=2, code="ANU")
    add_entry(db, company_a, p, 300)
    add_sale(db, company_a, p, 5, status="cancelled")
    assert client.get(DS, headers=auth_headers(admin_a)).json()["items"][0]["days_without_rotation"] == 300


def test_categoria_abc_de_la_ultima_ejecucion(client, auth_headers, admin_a, scenario):
    h = auth_headers(admin_a)
    assert client.post("/api/abc/run", headers=h).status_code == 201
    cats = {i["code"]: i["abc_category"] for i in client.get(DS, headers=h).json()["items"]}
    assert set(cats.values()) <= {"A", "B", "C"} and None not in cats.values()


# ─── Ejecuciones guardadas y alertas ─────────────────────────────────────────

def test_registrar_deteccion_guarda_ejecucion_registros_y_alertas_sin_duplicar(client, db, auth_headers, admin_a, scenario):
    h = auth_headers(admin_a)
    r = client.post(f"{DS}/run", json={"threshold_days": 90}, headers=h)
    assert r.status_code == 201, r.text
    b = r.json()
    assert b["run"]["trigger"] == "manual" and b["run"]["user_name"] == "admin_a"
    assert b["products_count"] == 3 and b["total_immobilized_value"] == pytest.approx(165.0)
    assert b["inventory_total_value"] == pytest.approx(315.0)
    run = db.query(models.DeadStockRun).one()
    assert run.threshold_days == 90 and run.user_id == admin_a.id and run.products_count == 3
    assert db.query(models.DeadStockRecord).filter_by(run_id=run.id).count() == 3
    alerts = db.query(models.Alert).filter_by(alert_type="dead_stock").all()
    assert len(alerts) == 3 and all(a.resolved_at is None and a.is_read is False for a in alerts)
    x = next(a for a in alerts if a.product_id == scenario["X"].id)
    assert x.days_without_rotation == 100 and float(x.immobilized_value) == 100.0 and x.stock_at_alert == 10
    assert x.message == "X X: 100 días sin rotación, S/ 100.00 inmovilizados"
    # segunda ejecucion: sin alertas duplicadas, pero dos ejecuciones guardadas
    assert client.post(f"{DS}/run", params={"threshold": 90}, headers=h).status_code == 201
    assert db.query(models.Alert).filter_by(alert_type="dead_stock").count() == 3
    assert db.query(models.DeadStockRun).count() == 2


def test_umbral_de_la_ejecucion_manual_y_por_defecto(client, db, auth_headers, admin_a, scenario):
    h = auth_headers(admin_a)
    assert client.post(f"{DS}/run", json={"threshold_days": 180}, headers=h).json()["products_count"] == 1
    assert client.post(f"{DS}/run", headers=h).json()["threshold_days"] == 90  # sin cuerpo: el de la empresa
    assert client.post(f"{DS}/run", json={"threshold_days": 100}, headers=h).status_code == 422
    assert client.post(f"{DS}/run", params={"threshold": 100}, headers=h).status_code == 422
    assert db.query(models.DeadStockRun).count() == 2


def test_la_deteccion_resuelve_las_alertas_de_productos_que_ya_no_califican(client, db, auth_headers, admin_a, company_a, scenario):
    h = auth_headers(admin_a)
    client.post(f"{DS}/run", json={"threshold_days": 90}, headers=h)
    # Y vuelve a venderse (venta directa en la base, sin pasar por los endpoints) y T se agota
    add_sale(db, company_a, scenario["Y"], 0)
    db.query(models.Product).filter_by(id=scenario["T"].id).update({"stock": 0})
    db.commit()
    client.post(f"{DS}/run", json={"threshold_days": 90}, headers=h)
    db.expire_all()
    by = {a.product_id: a for a in db.query(models.Alert).filter_by(alert_type="dead_stock").all()}
    assert by[scenario["X"].id].resolved_at is None
    assert by[scenario["Y"].id].resolved_at is not None
    assert by[scenario["T"].id].resolved_at is not None
    assert len(by) == 3


def test_fallo_al_generar_alertas_no_impide_guardar_la_ejecucion(client, db, monkeypatch, auth_headers, admin_a, scenario):
    from services import alerts

    def boom(*a, **k):
        raise RuntimeError("fallo simulado")

    monkeypatch.setattr(alerts, "sync_dead_stock_alerts", boom)
    assert client.post(f"{DS}/run", json={"threshold_days": 90}, headers=auth_headers(admin_a)).status_code == 201
    assert db.query(models.DeadStockRun).count() == 1 and db.query(models.DeadStockRecord).count() == 3
    assert db.query(models.Alert).count() == 0


def test_historial_y_detalle_de_ejecuciones(client, auth_headers, admin_a, scenario):
    h = auth_headers(admin_a)
    first = client.post(f"{DS}/run", json={"threshold_days": 90}, headers=h).json()
    second = client.post(f"{DS}/run", json={"threshold_days": 180}, headers=h).json()
    runs = client.get(f"{DS}/runs", headers=h).json()
    assert [r["id"] for r in runs] == [second["run"]["id"], first["run"]["id"]]
    assert runs[0]["trigger"] == "manual" and runs[0]["threshold_days"] == 180
    assert runs[1]["immobilized_percentage"] == pytest.approx(round(165 / 315 * 100, 2))
    d = client.get(f"{DS}/runs/{first['run']['id']}", headers=h).json()
    assert [i["code"] for i in d["items"]] == ["X", "Y", "T"]
    assert d["max_days_without_rotation"] == 300 and d["total_immobilized_value"] == pytest.approx(165.0)


def test_roles_y_aislamiento(client, db, auth_headers, admin_a, admin_b, manager_a, cashier_a, scenario):
    h = auth_headers(admin_a)
    run_id = client.post(f"{DS}/run", json={"threshold_days": 90}, headers=h).json()["run"]["id"]
    for user, code in ((manager_a, 403), (cashier_a, 403)):
        hu = auth_headers(user)
        assert client.get(DS, headers=hu).status_code == code
        assert client.post(f"{DS}/run", headers=hu).status_code == code
        assert client.get(f"{DS}/runs", headers=hu).status_code == code
        assert client.get(f"{DS}/runs/{run_id}", headers=hu).status_code == code
    assert client.get(DS).status_code == 401
    hb = auth_headers(admin_b)
    assert client.get(f"{DS}/runs/{run_id}", headers=hb).status_code == 404
    assert client.get(f"{DS}/runs", headers=hb).json() == []
    assert client.get(DS, headers=hb).json()["items"] == []
    assert client.get(f"{DS}/runs/99999", headers=h).status_code == 404


# ─── T9: job diario ──────────────────────────────────────────────────────────

def test_run_scheduled_daily_detecta_y_recalcula_por_empresa_activa(db, company_a, company_b, scenario):
    inactiva = models.Company(name="Inactiva", ruc="20000000003", is_active=False)
    db.add(inactiva)
    db.commit()
    db.add(models.CompanySettings(company_id=company_b.id, dead_stock_days=180))
    db.commit()
    res = scheduler.run_scheduled_daily(db)
    runs = db.query(models.DeadStockRun).order_by(models.DeadStockRun.company_id).all()
    assert [r.company_id for r in runs] == [company_a.id, company_b.id]
    assert all(r.trigger == "scheduled" and r.user_id is None for r in runs)
    assert [r.threshold_days for r in runs] == [90, 180]
    assert runs[0].products_count == 3
    assert res["dead_stock_runs"] == [r.id for r in runs] and res["failed"] == []
    assert set(res["recalculated"]) == {company_a.id, company_b.id}
    assert res["recalculated"][company_a.id] == 7  # productos activos de A (el inactivo no cuenta)
    assert db.query(models.InventoryParameter).filter_by(company_id=company_a.id).count() == 7
    assert db.query(models.DeadStockRun).filter_by(company_id=inactiva.id).count() == 0
    assert db.query(models.Alert).filter_by(alert_type="dead_stock").count() == 3


def test_run_scheduled_daily_continua_si_una_empresa_falla(db, monkeypatch, company_a, company_b, scenario):
    original = scheduler.run_detection

    def flaky(db_, company_id, *a, **k):
        if company_id == company_a.id:
            raise RuntimeError("fallo")
        return original(db_, company_id, *a, **k)

    monkeypatch.setattr(scheduler, "run_detection", flaky)
    res = scheduler.run_scheduled_daily(db)
    assert [r.company_id for r in db.query(models.DeadStockRun).all()] == [company_b.id]
    assert res["failed"] == [company_a.id]
    assert set(res["recalculated"]) == {company_a.id, company_b.id}  # el recalculo de A igual se ejecuta


def test_el_recalculo_nocturno_genera_alertas_de_reposicion(db, company_a, make_product):
    sup = models.Supplier(company_id=company_a.id, name="Prov", lead_time_days=4)
    db.add(sup)
    db.commit()
    p = make_product(company_a, "Arroz", stock=1, code="ARR", supplier_id=sup.id)
    today = today_lima()
    for i, q in enumerate([2, 4, 4, 4, 5, 5, 7, 9]):
        add_sale(db, company_a, p, 7 - i, qty=q)
    db.query(models.CompanySettings).delete()
    db.add(models.CompanySettings(company_id=company_a.id, min_history_days=7))
    db.commit()
    scheduler.run_scheduled_daily(db)
    assert db.query(models.Alert).filter_by(alert_type="reorder", product_id=p.id).count() == 1
    scheduler.run_scheduled_daily(db)  # otra noche: sin duplicados
    assert db.query(models.Alert).filter_by(alert_type="reorder", product_id=p.id).count() == 1
    assert today  # fecha de referencia usada por add_sale


def test_job_diario_registrado_a_las_02_30_lima_todos_los_dias():
    sched = scheduler.build_scheduler()
    job = sched.get_job(scheduler.DAILY_JOB_ID)
    assert job is not None
    fields = {f.name: str(f) for f in job.trigger.fields}
    assert fields["hour"] == "2" and fields["minute"] == "30"
    assert fields["day"] == "*" and fields["month"] == "*" and fields["day_of_week"] == "*"
    assert str(job.trigger.timezone) == "America/Lima"
    assert job.func is scheduler._daily_job
    # el job mensual de ABC sigue registrado
    assert sched.get_job(scheduler.JOB_ID) is not None
