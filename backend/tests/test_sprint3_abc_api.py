"""Sprint 3 - HU-011/012/013: ejecución, endpoints, planificador, exportación y datos de demostración."""
import io
import re
from datetime import timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

import models
from services import abc_runner, scheduler
from timeutils import lima_day_bounds, today_lima

A = "/api/abc"


def make_prod(db, company, code, cost, manual=None, active=True, name=None):
    p = models.Product(company_id=company.id, code=code, name=name or f"Producto {code}", unit_cost=cost,
                       sale_price="50.00", stock=100, manual_abc=manual, is_active=active)
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


def add_sale(db, company, product, qty, days_ago=1, status="completed", source="pos"):
    d = today_lima() - timedelta(days=days_ago)
    sale = models.Sale(company_id=company.id, sale_date=lima_day_bounds(d)[0] + timedelta(hours=12),
                       total_amount=0, status=status, source=source)
    db.add(sale)
    db.flush()
    db.add(models.SaleItem(sale_id=sale.id, product_id=product.id, quantity=qty, unit_price=50, subtotal=50 * qty))
    db.commit()


@pytest.fixture
def catalog(db, company_a):
    """Valores de consumo: P1 80, P2 15, P3 5 (acumulados 80, 95, 100); P4 sin ventas."""
    ps = [make_prod(db, company_a, "P1", "2.00", manual="A"),
          make_prod(db, company_a, "P2", "3.00", manual="A"),
          make_prod(db, company_a, "P3", "1.00", manual="C"),
          make_prod(db, company_a, "P4", "9.00")]
    add_sale(db, company_a, ps[0], 40)   # 40 x 2 = 80
    add_sale(db, company_a, ps[1], 5)    # 5 x 3 = 15
    add_sale(db, company_a, ps[2], 5)    # 5 x 1 = 5
    return ps


# ─── run_abc ─────────────────────────────────────────────────────────────────

def test_run_abc_guarda_ejecucion_y_detalle(db, company_a, catalog):
    run = abc_runner.run_abc(db, company_a.id, "manual", None)
    assert run.trigger == "manual" and run.products_count == 4
    assert run.total_consumption_value == Decimal("100.00")
    assert run.date_to == today_lima() and (run.date_to - run.date_from).days == 364
    rows = db.query(models.AbcClassification).filter_by(run_id=run.id).all()
    by_code = {db.get(models.Product, r.product_id).code: r for r in rows}
    assert {c: r.category for c, r in by_code.items()} == {"P1": "A", "P2": "B", "P3": "C", "P4": "C"}
    assert by_code["P4"].no_history is True and by_code["P4"].cumulative_percentage == 0
    assert by_code["P1"].units_sold == 40 and by_code["P1"].consumption_value == Decimal("80.00")
    assert by_code["P2"].cumulative_percentage == Decimal("95")


def test_run_abc_crea_company_settings_por_defecto(db, company_a):
    assert db.get(models.CompanySettings, company_a.id) is None
    abc_runner.run_abc(db, company_a.id, "manual", None)
    s = db.get(models.CompanySettings, company_a.id)
    assert (s.abc_window_days, float(s.service_level), s.demand_window_days, s.min_history_days, s.dead_stock_days) == (365, 0.95, 180, 30, 90)


def test_ventana_de_365_dias_incluye_el_dia_364_y_excluye_el_365(db, company_a):
    p = make_prod(db, company_a, "X", "1.00")
    add_sale(db, company_a, p, 3, days_ago=364)   # dentro
    add_sale(db, company_a, p, 100, days_ago=365)  # fuera
    run = abc_runner.run_abc(db, company_a.id, "manual", None)
    assert db.query(models.AbcClassification).filter_by(run_id=run.id).one().units_sold == 3


def test_ventana_configurable_por_empresa(db, company_a):
    p = make_prod(db, company_a, "X", "1.00")
    add_sale(db, company_a, p, 3, days_ago=5)
    add_sale(db, company_a, p, 100, days_ago=40)
    db.add(models.CompanySettings(company_id=company_a.id, abc_window_days=30))
    db.commit()
    run = abc_runner.run_abc(db, company_a.id, "manual", None)
    assert (run.date_to - run.date_from).days == 29
    assert db.query(models.AbcClassification).filter_by(run_id=run.id).one().units_sold == 3


def test_run_abc_ignora_anuladas_inactivas_y_otras_empresas(db, company_a, company_b):
    p = make_prod(db, company_a, "X", "1.00")
    gone = make_prod(db, company_a, "G", "1.00", active=False)
    other = make_prod(db, company_b, "X", "1.00")
    add_sale(db, company_a, p, 2)
    add_sale(db, company_a, p, 50, status="cancelled")
    add_sale(db, company_a, gone, 9)
    add_sale(db, company_b, other, 7)
    run = abc_runner.run_abc(db, company_a.id, "manual", None)
    rows = db.query(models.AbcClassification).filter_by(run_id=run.id).all()
    assert [(r.product_id, r.units_sold) for r in rows] == [(p.id, 2)]


def test_run_abc_cuenta_ventas_de_cualquier_origen(db, company_a):
    p = make_prod(db, company_a, "X", "1.00")
    for src in ("pos", "inventory", "import"):
        add_sale(db, company_a, p, 1, source=src)
    run = abc_runner.run_abc(db, company_a.id, "manual", None)
    assert db.query(models.AbcClassification).filter_by(run_id=run.id).one().units_sold == 3


def test_run_abc_usa_el_dia_de_lima_en_los_bordes(db, company_a):
    p = make_prod(db, company_a, "X", "1.00")
    # hoy 23:30 Lima cuenta como hoy (ya es el día siguiente en UTC); mañana 00:10 Lima queda fuera
    hoy = today_lima()
    inicio_hoy = lima_day_bounds(hoy)[0]
    for when, qty in ((inicio_hoy + timedelta(hours=23, minutes=30), 4), (inicio_hoy + timedelta(hours=24, minutes=10), 90)):
        s = models.Sale(company_id=company_a.id, sale_date=when, total_amount=0, status="completed", source="pos")
        db.add(s)
        db.flush()
        db.add(models.SaleItem(sale_id=s.id, product_id=p.id, quantity=qty, unit_price=1, subtotal=qty))
    db.commit()
    run = abc_runner.run_abc(db, company_a.id, "manual", None)
    assert db.query(models.AbcClassification).filter_by(run_id=run.id).one().units_sold == 4


def test_run_abc_sin_productos_crea_ejecucion_vacia(db, company_a):
    run = abc_runner.run_abc(db, company_a.id, "manual", None)
    assert run.products_count == 0 and run.total_consumption_value == 0


def test_la_clasificacion_vigente_es_la_ultima_ejecucion(db, company_a, catalog):
    r1 = abc_runner.run_abc(db, company_a.id, "manual", None)
    add_sale(db, company_a, catalog[3], 100)  # P4 pasa a ser el de mayor valor (900)
    r2 = abc_runner.run_abc(db, company_a.id, "manual", None)
    assert r2.id > r1.id
    # valores 900, 80, 15, 5 (total 1000): acumulados 90 (B), 98 (C), 99.5 (C), 100 (C) y antes P1 era A
    cats = abc_runner.latest_categories(db, company_a.id)
    assert cats[catalog[3].id] == "B" and cats[catalog[0].id] == "C"
    assert db.query(models.AbcRun).count() == 2  # el historial se conserva


def test_run_abc_atomico_si_falla_no_deja_ejecucion(db, company_a, catalog, monkeypatch):
    def boom(items):
        raise RuntimeError("fallo")
    monkeypatch.setattr(abc_runner, "classify_abc", boom)
    with pytest.raises(RuntimeError):
        abc_runner.run_abc(db, company_a.id, "manual", None)
    assert db.query(models.AbcRun).count() == 0 and db.query(models.AbcClassification).count() == 0


# ─── Endpoints ───────────────────────────────────────────────────────────────

def test_post_run_manual_y_get_latest(client, auth_headers, admin_a, catalog):
    h = auth_headers(admin_a)
    assert client.get(f"{A}/latest", headers=h).json() is None
    r = client.post(f"{A}/run", headers=h)
    assert r.status_code == 201
    b = r.json()
    assert b["run"]["trigger"] == "manual" and b["run"]["user_name"] == "admin_a" and b["run"]["window_days"] == 365
    assert b["summary"]["A"] == {"products": 1, "value": 80.0, "percentage": 80.0}
    assert b["summary"]["B"]["products"] == 1 and b["summary"]["B"]["percentage"] == 15.0
    assert b["summary"]["C"]["products"] == 2 and b["summary"]["C"]["value"] == 5.0
    assert [(i["code"], i["category"], i["no_history"]) for i in b["items"]] == [
        ("P1", "A", False), ("P2", "B", False), ("P3", "C", False), ("P4", "C", True)]
    assert [i["position"] for i in b["items"]] == [1, 2, 3, 4]
    latest = client.get(f"{A}/latest", headers=h).json()
    assert latest["run"]["id"] == b["run"]["id"] and len(latest["items"]) == 4


def test_exactitud_segun_d16(client, auth_headers, admin_a, catalog):
    # manual: P1=A (auto A, coincide), P2=A (auto B), P3=C (auto C, coincide), P4 sin manual -> 2 de 3 = 66.67
    b = client.post(f"{A}/run", headers=auth_headers(admin_a)).json()
    assert b["accuracy"] == {"percentage": 66.67, "matched": 2, "evaluated": 3}
    by = {i["code"]: i for i in b["items"]}
    assert by["P1"]["matches"] is True and by["P2"]["matches"] is False and by["P4"]["matches"] is None
    assert by["P2"]["manual_abc"] == "A"


def test_exactitud_sin_datos_si_no_hay_clasificacion_manual(client, auth_headers, db, admin_a, company_a):
    make_prod(db, company_a, "Z", "1.00")
    b = client.post(f"{A}/run", headers=auth_headers(admin_a)).json()
    assert b["accuracy"] == {"percentage": None, "matched": 0, "evaluated": 0}


def test_historial_y_detalle_de_ejecucion(client, auth_headers, admin_a, catalog):
    h = auth_headers(admin_a)
    id1 = client.post(f"{A}/run", headers=h).json()["run"]["id"]
    id2 = client.post(f"{A}/run", headers=h).json()["run"]["id"]
    runs = client.get(f"{A}/runs", headers=h).json()
    assert [r["id"] for r in runs] == [id2, id1]
    assert runs[0]["trigger"] == "manual" and runs[0]["products_count"] == 4
    d = client.get(f"{A}/runs/{id1}", headers=h).json()
    assert d["run"]["id"] == id1 and len(d["items"]) == 4


def test_ejecucion_de_otra_empresa_404(client, auth_headers, admin_a, admin_b, catalog):
    rid = client.post(f"{A}/run", headers=auth_headers(admin_a)).json()["run"]["id"]
    hb = auth_headers(admin_b)
    assert client.get(f"{A}/runs/{rid}", headers=hb).status_code == 404
    assert client.get(f"{A}/runs/{rid}/export", params={"format": "xlsx"}, headers=hb).status_code == 404
    assert client.get(f"{A}/runs/{rid}/export", params={"format": "pdf"}, headers=hb).status_code == 404
    assert client.get(f"{A}/runs", headers=hb).json() == []
    assert client.get(f"{A}/latest", headers=hb).json() is None


def test_inventory_manager_y_cajero_reciben_403(client, auth_headers, admin_a, manager_a, cashier_a, catalog):
    rid = client.post(f"{A}/run", headers=auth_headers(admin_a)).json()["run"]["id"]
    for user in (manager_a, cashier_a):
        h = auth_headers(user)
        assert client.post(f"{A}/run", headers=h).status_code == 403
        assert client.get(f"{A}/latest", headers=h).status_code == 403
        assert client.get(f"{A}/runs", headers=h).status_code == 403
        assert client.get(f"{A}/runs/{rid}", headers=h).status_code == 403
        assert client.get(f"{A}/runs/{rid}/export", params={"format": "xlsx"}, headers=h).status_code == 403
        assert client.get(f"{A}/runs/{rid}/export", params={"format": "pdf"}, headers=h).status_code == 403
    assert client.get(f"{A}/latest").status_code == 401


def test_productos_incluyen_abc_category(client, auth_headers, admin_a, manager_a, catalog):
    h = auth_headers(admin_a)
    assert all(p["abc_category"] is None for p in client.get("/api/products", headers=h).json())
    client.post(f"{A}/run", headers=h)
    by = {p["code"]: p["abc_category"] for p in client.get("/api/products", headers=h).json()}
    assert by == {"P1": "A", "P2": "B", "P3": "C", "P4": "C"}
    # también lo ve el encargado
    by_m = {p["code"]: p["abc_category"] for p in client.get("/api/products", headers=auth_headers(manager_a)).json()}
    assert by_m == by
    assert client.get(f"/api/products/{catalog[0].id}", headers=h).json()["abc_category"] == "A"


# ─── HU-012: planificador ────────────────────────────────────────────────────

def test_run_scheduled_abc_una_ejecucion_por_empresa_activa(db, company_a, company_b):
    inactiva = models.Company(name="Inactiva", ruc="20000000003", is_active=False)
    db.add(inactiva)
    db.commit()
    make_prod(db, company_a, "X", "1.00")
    ids = scheduler.run_scheduled_abc(db)
    runs = db.query(models.AbcRun).order_by(models.AbcRun.company_id).all()
    assert [r.company_id for r in runs] == [company_a.id, company_b.id]
    assert all(r.trigger == "scheduled" and r.user_id is None for r in runs)
    assert sorted(ids) == sorted(r.id for r in runs)
    assert db.query(models.AbcRun).filter_by(company_id=inactiva.id).count() == 0


def test_run_scheduled_abc_continua_si_una_empresa_falla(db, company_a, company_b, monkeypatch):
    original = scheduler.run_abc

    def flaky(db_, company_id, trigger="manual", user_id=None):
        if company_id == company_a.id:
            raise RuntimeError("fallo")
        return original(db_, company_id, trigger, user_id)

    monkeypatch.setattr(scheduler, "run_abc", flaky)
    scheduler.run_scheduled_abc(db)
    assert [r.company_id for r in db.query(models.AbcRun).all()] == [company_b.id]


def test_job_mensual_registrado_dia_1_a_las_02_00_lima():
    sched = scheduler.build_scheduler()
    job = sched.get_job(scheduler.JOB_ID)
    assert job is not None
    fields = {f.name: str(f) for f in job.trigger.fields}
    assert fields["day"] == "1" and fields["hour"] == "2" and fields["minute"] == "0"
    assert fields["month"] == "*" and fields["day_of_week"] == "*"
    assert str(job.trigger.timezone) == "America/Lima"
    assert str(sched.timezone) == "America/Lima"
    assert job.func is scheduler._monthly_job


def test_planificador_desactivado_en_pruebas(monkeypatch):
    import os
    assert os.environ["ENABLE_SCHEDULER"] == "false" and scheduler.scheduler_enabled() is False
    assert scheduler._scheduler is None


def test_arranque_de_la_app_inicia_y_apaga_el_planificador(monkeypatch):
    from main import app
    monkeypatch.setenv("ENABLE_SCHEDULER", "true")
    with TestClient(app):
        assert scheduler._scheduler is not None and scheduler._scheduler.running
        assert scheduler._scheduler.get_job(scheduler.JOB_ID) is not None
    assert scheduler._scheduler is None


def test_job_mensual_usa_su_propia_sesion(company_a, db):
    scheduler._monthly_job()
    db.expire_all()
    assert db.query(models.AbcRun).filter_by(company_id=company_a.id, trigger="scheduled").count() == 1


def test_reporte_indica_fecha_y_tipo_de_ultima_ejecucion(client, auth_headers, db, admin_a, company_a):
    scheduler.run_scheduled_abc(db)
    latest = client.get(f"{A}/latest", headers=auth_headers(admin_a)).json()
    assert latest["run"]["trigger"] == "scheduled" and latest["run"]["executed_at"] and latest["run"]["user_name"] is None


# ─── HU-013: exportación ─────────────────────────────────────────────────────

def test_exporta_excel_con_resumen_y_detalle(client, auth_headers, admin_a, company_a, catalog):
    h = auth_headers(admin_a)
    rid = client.post(f"{A}/run", headers=h).json()["run"]["id"]
    r = client.get(f"{A}/runs/{rid}/export", params={"format": "xlsx"}, headers=h)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    assert f"clasificacion_abc_{rid}.xlsx" in r.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Resumen", "Detalle"]

    res = {row[0].value: row[1].value for row in wb["Resumen"].iter_rows(min_row=3, max_row=9)}
    assert res["Empresa"] == "Empresa A"
    assert res["Tipo de ejecución"] == "Manual"
    assert res["Productos clasificados"] == 4
    assert res["Valor total de consumo (S/)"] == 100.0
    assert res["Exactitud de la clasificación"].startswith("66.67 %")
    assert str(today_lima().year) in res["Ventana de cálculo"] and "365 días" in res["Ventana de cálculo"]
    cat_rows = [[c.value for c in row] for row in wb["Resumen"].iter_rows(min_row=11, max_row=14)]
    assert cat_rows[0] == ["Categoría", "Productos", "Valor de consumo (S/)", "% del valor"]
    assert cat_rows[1:] == [["A", 1, 80.0, 80.0], ["B", 1, 15.0, 15.0], ["C", 2, 5.0, 5.0]]

    det = [[c.value for c in row] for row in wb["Detalle"].iter_rows()]
    assert det[0] == ["Posición", "Código", "Producto", "Unidades", "Costo unitario (S/)", "Valor de consumo (S/)",
                      "% individual", "% acumulado", "Categoría", "Clasificación manual", "Coincide"]
    assert det[1] == [1, "P1", "Producto P1", 40, 2.0, 80.0, 80.0, 80.0, "A", "A", "Sí"]
    assert det[2] == [2, "P2", "Producto P2", 5, 3.0, 15.0, 15.0, 95.0, "B", "A", "No"]
    assert det[3] == [3, "P3", "Producto P3", 5, 1.0, 5.0, 5.0, 100.0, "C", "C", "Sí"]
    assert det[4] == [4, "P4", "Producto P4", 0, 9.0, 0.0, 0.0, 0.0, "C", "—", "—"]
    assert len(det) == 5


def test_exporta_excel_de_ejecucion_antigua_no_de_la_ultima(client, auth_headers, db, admin_a, company_a, catalog):
    h = auth_headers(admin_a)
    rid1 = client.post(f"{A}/run", headers=h).json()["run"]["id"]
    add_sale(db, company_a, catalog[3], 100)
    client.post(f"{A}/run", headers=h)
    wb = load_workbook(io.BytesIO(client.get(f"{A}/runs/{rid1}/export", params={"format": "xlsx"}, headers=h).content))
    assert wb["Detalle"]["B2"].value == "P1"  # en la ejecución 1 el primero es P1, no P4


def test_exporta_pdf(client, auth_headers, admin_a, catalog):
    h = auth_headers(admin_a)
    rid = client.post(f"{A}/run", headers=h).json()["run"]["id"]
    r = client.get(f"{A}/runs/{rid}/export", params={"format": "pdf"}, headers=h)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert f"clasificacion_abc_{rid}.pdf" in r.headers["content-disposition"]
    assert r.content.startswith(b"%PDF") and r.content.rstrip().endswith(b"%%EOF")
    assert len(r.content) > 2000


def test_pdf_se_pagina_con_muchos_productos(client, auth_headers, db, admin_a, company_a):
    for i in range(150):
        p = make_prod(db, company_a, f"C{i:03d}", "1.00", name=f"Producto largo número {i} & <b>")
        add_sale(db, company_a, p, i + 1)
    h = auth_headers(admin_a)
    rid = client.post(f"{A}/run", headers=h).json()["run"]["id"]
    pdf = client.get(f"{A}/runs/{rid}/export", params={"format": "pdf"}, headers=h).content
    assert pdf.startswith(b"%PDF")
    assert len(re.findall(rb"/Type /Page\b(?!s)", pdf)) >= 3
    wb = load_workbook(io.BytesIO(client.get(f"{A}/runs/{rid}/export", params={"format": "xlsx"}, headers=h).content))
    assert wb["Detalle"].max_row == 151


def test_formato_de_exportacion_invalido_422(client, auth_headers, admin_a, catalog):
    h = auth_headers(admin_a)
    rid = client.post(f"{A}/run", headers=h).json()["run"]["id"]
    assert client.get(f"{A}/runs/{rid}/export", params={"format": "csv"}, headers=h).status_code == 422


def test_exporta_ejecucion_vacia_sin_productos(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    rid = client.post(f"{A}/run", headers=h).json()["run"]["id"]
    assert client.get(f"{A}/runs/{rid}/export", params={"format": "pdf"}, headers=h).content.startswith(b"%PDF")
    wb = load_workbook(io.BytesIO(client.get(f"{A}/runs/{rid}/export", params={"format": "xlsx"}, headers=h).content))
    assert wb["Detalle"].max_row == 1


# ─── T17: datos de demostración ──────────────────────────────────────────────

def test_script_de_datos_de_demostracion(client, auth_headers, db, company_a):
    from scripts import seed_demo_sales as seed
    admin = models.User(username="demo_admin", email="demo@x.com", hashed_password="x",
                        role=models.UserRole.company_admin, company_id=company_a.id)
    db.add(admin)
    for code, cost in (("BRA-001", "12.00"), ("FAJ-001", "35.00"), ("TRU-001", "8.00"), ("MED-001", "4.50")):
        make_prod(db, company_a, code, cost)
    db.commit()

    res = seed.seed(db)
    assert res["filename"] == "DATOS_DE_PRUEBA_demo.csv" and res["rows_rejected"] == 0 and res["rows_imported"] > 100
    batch = db.query(models.SalesImport).one()
    assert batch.status == "completed"
    sales = db.query(models.Sale).all()
    assert sales and all(s.source == "import" and s.import_id == batch.id for s in sales)
    assert db.query(models.InventoryMovement).count() == 0  # no toca el stock
    assert {p.stock for p in db.query(models.Product).all()} == {100}

    # 12 meses de historial y un producto sin ventas recientes
    last = {}
    first = today_lima()
    for code, d in (db.query(models.Product.code, models.Sale.sale_date)
                    .join(models.SaleItem, models.SaleItem.product_id == models.Product.id)
                    .join(models.Sale, models.Sale.id == models.SaleItem.sale_id).all()):
        day = d.date()
        last[code] = max(last.get(code, day), day)
        first = min(first, day)
    assert (today_lima() - first).days >= 330
    assert (today_lima() - last["BRA-001"]).days <= 10
    assert (today_lima() - last["MED-001"]).days >= 140
    assert set(last) == {"BRA-001", "FAJ-001", "TRU-001", "MED-001"}

    # se puede revertir con el mecanismo de importación
    h = {"Authorization": "Bearer " + __import__("auth").create_access_token({"sub": "demo_admin"})}
    assert client.delete(f"/api/imports/sales/{batch.id}", headers=h).status_code == 200
    db.expire_all()
    assert db.query(models.Sale).count() == 0

    # la clasificación ABC resultante distingue demanda variada
    seed.seed(db)  # el lote anterior está revertido: se puede volver a cargar
    run = abc_runner.run_abc(db, company_a.id, "manual", None)
    cats = {db.get(models.Product, c.product_id).code: c.category for c in db.query(models.AbcClassification).filter_by(run_id=run.id)}
    assert set(cats) == {"BRA-001", "FAJ-001", "TRU-001", "MED-001"} and len(set(cats.values())) >= 2


def test_script_de_demostracion_exige_usuario_demo(db, company_a):
    from scripts import seed_demo_sales as seed
    with pytest.raises(SystemExit):
        seed.seed(db)
    assert db.query(models.SalesImport).count() == 0


def test_script_de_demostracion_no_se_repite_el_mismo_dia(db, company_a):
    from fastapi import HTTPException
    from scripts import seed_demo_sales as seed
    db.add(models.User(username="demo_admin", email="demo@x.com", hashed_password="x",
                       role=models.UserRole.company_admin, company_id=company_a.id))
    for code in ("BRA-001", "FAJ-001", "TRU-001", "MED-001"):
        make_prod(db, company_a, code, "5.00")
    db.commit()
    seed.seed(db)
    with pytest.raises(HTTPException) as e:
        seed.seed(db)
    assert e.value.status_code == 409
