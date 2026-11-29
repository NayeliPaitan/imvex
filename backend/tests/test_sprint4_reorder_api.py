"""Sprint 4 - HU-014, HU-015 y HU-016: ajustes, parametros de inventario, SS y ROP."""
from datetime import timedelta

import pytest

import models
from services import reorder_runner
from timeutils import lima_day_bounds, today_lima

SET = "/api/settings"
PAR = "/api/parameters"
SERIES = [2, 4, 4, 4, 5, 5, 7, 9]  # media 5, sigma muestral 2.138


# ─── Ayudas ──────────────────────────────────────────────────────────────────

def add_sale(db, company, product, qty, day, source="pos"):
    """Venta completada de `qty` unidades del producto, a las 12:00 (Lima) del dia `day`."""
    sale = models.Sale(company_id=company.id, sale_date=lima_day_bounds(day)[0] + timedelta(hours=12),
                       total_amount=0, status="completed", source=source)
    db.add(sale)
    db.flush()
    db.add(models.SaleItem(sale_id=sale.id, product_id=product.id, quantity=qty, unit_price=1, subtotal=qty))
    db.commit()
    return sale


def seed_series(db, company, product, series=SERIES):
    """Una venta por dia, terminando hoy: la primera venta es hace len(series) - 1 dias."""
    today = today_lima()
    for i, q in enumerate(series):
        if q:
            add_sale(db, company, product, q, today - timedelta(days=len(series) - 1 - i))


def mk_supplier(db, company, lead=4, name="Proveedor"):
    s = models.Supplier(company_id=company.id, name=name, lead_time_days=lead)
    db.add(s)
    db.commit()
    db.refresh(s)
    return s


def put_settings(client, h, **kw):
    return client.put(SET, json=kw, headers=h)


def detail(client, h, product):
    r = client.get(f"{PAR}/{product.id}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def ready(client, db, auth_headers, admin_a, company_a, make_product):
    """Producto de Empresa A con la serie de referencia, proveedor L=4 y minimo de historial 7."""
    h = auth_headers(admin_a)
    assert put_settings(client, h, min_history_days=7).status_code == 200
    sup = mk_supplier(db, company_a, lead=4)
    p = make_product(company_a, "Arroz", stock=100, code="ARR", supplier_id=sup.id)
    seed_series(db, company_a, p)
    return p, sup, h


# ─── HU-014: ajustes de la empresa (T2) ──────────────────────────────────────

def test_leer_ajustes_por_defecto(client, auth_headers, admin_a):
    r = client.get(SET, headers=auth_headers(admin_a))
    assert r.status_code == 200
    b = r.json()
    assert (b["service_level"], b["demand_window_days"], b["min_history_days"],
            b["abc_window_days"], b["dead_stock_days"]) == (0.95, 180, 30, 365, 90)


@pytest.mark.parametrize("body", [
    {"service_level": 0.49}, {"service_level": 0.4}, {"service_level": 1.0}, {"service_level": 1}, {"service_level": 0.9995},
    {"demand_window_days": 29}, {"demand_window_days": 731},
    {"min_history_days": 6}, {"min_history_days": 366},
    {"abc_window_days": 29}, {"abc_window_days": 731},
    {"dead_stock_days": 100}, {"dead_stock_days": 0},
    {"service_level": "abc"},
    {"demand_window_days": 30, "min_history_days": 31},   # minimo > ventana
    {"min_history_days": 200},                            # ventana actual 180
])
def test_ajustes_fuera_de_rango_422(client, auth_headers, admin_a, body):
    h = auth_headers(admin_a)
    assert client.put(SET, json=body, headers=h).status_code == 422
    assert client.get(SET, headers=h).json()["demand_window_days"] == 180  # no cambia nada


def test_ajustes_validos_en_los_limites(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    r = put_settings(client, h, service_level=0.5, demand_window_days=30, min_history_days=7,
                     abc_window_days=730, dead_stock_days=365)
    assert r.status_code == 200
    assert (r.json()["service_level"], r.json()["demand_window_days"], r.json()["dead_stock_days"]) == (0.5, 30, 365)
    assert put_settings(client, h, service_level=0.999, demand_window_days=730, min_history_days=365).status_code == 200


def test_ajuste_parcial_conserva_los_demas(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    put_settings(client, h, dead_stock_days=180)
    b = client.get(SET, headers=h).json()
    assert b["dead_stock_days"] == 180 and b["service_level"] == 0.95 and b["min_history_days"] == 30


@pytest.mark.parametrize("fixture_name,code", [("manager_a", 403), ("cashier_a", 403), ("superadmin", 403)])
def test_ajustes_solo_company_admin(client, auth_headers, request, fixture_name, code):
    h = auth_headers(request.getfixturevalue(fixture_name))
    assert client.get(SET, headers=h).status_code == code
    assert client.put(SET, json={"service_level": 0.9}, headers=h).status_code == code
    assert client.get(SET).status_code == 401


def test_ajustes_aislados_entre_empresas(client, auth_headers, admin_a, admin_b):
    put_settings(client, auth_headers(admin_a), service_level=0.9, dead_stock_days=365)
    b = client.get(SET, headers=auth_headers(admin_b)).json()
    assert b["service_level"] == 0.95 and b["dead_stock_days"] == 90


def test_cambiar_ajustes_recalcula_solo_si_corresponde(client, db, ready):
    p, _, h = ready
    assert put_settings(client, h, abc_window_days=200).json()["recalculated_products"] is None
    assert put_settings(client, h, dead_stock_days=180).json()["recalculated_products"] is None
    assert put_settings(client, h, service_level=0.95).json()["recalculated_products"] is None  # sin cambio real
    r = put_settings(client, h, service_level=0.99)
    assert r.json()["recalculated_products"] == 1


# ─── HU-014: parametros por producto (T3) ────────────────────────────────────

@pytest.mark.parametrize("body", [
    {"service_level": 0.4}, {"service_level": 1.0}, {"service_level": 0.49}, {"service_level": 1.5},
    {"lead_time_override_days": 0}, {"lead_time_override_days": 366}, {"lead_time_override_days": -2},
])
def test_parametros_fuera_de_rango_422(client, auth_headers, admin_a, product_a, body):
    assert client.put(f"{PAR}/{product_a.id}", json=body, headers=auth_headers(admin_a)).status_code == 422


def test_nivel_de_servicio_propio_y_volver_al_de_la_empresa(client, ready):
    p, _, h = ready
    assert detail(client, h, p)["service_level_used"] == 0.95
    r = client.put(f"{PAR}/{p.id}", json={"service_level": 0.9}, headers=h).json()
    assert r["service_level"] == 0.9 and r["service_level_used"] == 0.9
    assert r["z_value"] == pytest.approx(1.2816, abs=1e-3)
    r = client.put(f"{PAR}/{p.id}", json={"service_level": None}, headers=h).json()
    assert r["service_level"] is None and r["service_level_used"] == 0.95
    assert r["z_value"] == pytest.approx(1.6449, abs=1e-3)


def test_cambiar_nivel_de_la_empresa_cambia_z_solo_de_productos_sin_nivel_propio(
        client, db, ready, company_a, make_product):
    p, sup, h = ready
    q = make_product(company_a, "Azucar", stock=50, code="AZU", supplier_id=sup.id)
    seed_series(db, company_a, q)
    client.put(f"{PAR}/{q.id}", json={"service_level": 0.9}, headers=h)
    z_before = detail(client, h, p)["z_value"]
    assert z_before == pytest.approx(1.6449, abs=1e-3)
    put_settings(client, h, service_level=0.99)
    assert detail(client, h, p)["z_value"] == pytest.approx(2.3263, abs=1e-3)
    assert detail(client, h, p)["service_level_used"] == 0.99
    assert detail(client, h, q)["z_value"] == pytest.approx(1.2816, abs=1e-3)  # nivel propio intacto


def test_tiempo_de_entrega_propio_prevalece_sobre_el_del_proveedor(client, ready):
    p, sup, h = ready
    assert detail(client, h, p)["lead_time_used"] == 4
    r = client.put(f"{PAR}/{p.id}", json={"lead_time_override_days": 9}, headers=h).json()
    assert r["lead_time_used"] == 9 and r["lead_time_override_days"] == 9 and r["supplier_lead_time_days"] == 4
    assert r["reorder_point"] == pytest.approx(5 * 9 + r["safety_stock"], abs=0.02)
    r = client.put(f"{PAR}/{p.id}", json={"lead_time_override_days": None}, headers=h).json()
    assert r["lead_time_used"] == 4


def test_campos_ausentes_no_cambian(client, ready):
    p, _, h = ready
    client.put(f"{PAR}/{p.id}", json={"service_level": 0.9, "lead_time_override_days": 6}, headers=h)
    r = client.put(f"{PAR}/{p.id}", json={}, headers=h).json()
    assert r["service_level"] == 0.9 and r["lead_time_override_days"] == 6


def test_cambiar_proveedor_desde_parametros(client, db, ready, company_a, company_b):
    p, sup, h = ready
    s2 = mk_supplier(db, company_a, lead=10, name="Otro")
    r = client.put(f"{PAR}/{p.id}", json={"supplier_id": s2.id}, headers=h).json()
    assert r["supplier_id"] == s2.id and r["lead_time_used"] == 10
    r = client.put(f"{PAR}/{p.id}", json={"supplier_id": None}, headers=h).json()
    assert r["supplier_id"] is None and r["status"] == "no_lead_time"
    ajeno = mk_supplier(db, company_b, lead=3, name="Ajeno")
    assert client.put(f"{PAR}/{p.id}", json={"supplier_id": ajeno.id}, headers=h).status_code == 400
    assert client.put(f"{PAR}/{p.id}", json={"supplier_id": 99999}, headers=h).status_code == 400
    inactivo = mk_supplier(db, company_a, lead=3, name="Inactivo")
    inactivo.is_active = False
    db.commit()
    assert client.put(f"{PAR}/{p.id}", json={"supplier_id": inactivo.id}, headers=h).status_code == 400


def test_encargado_no_escribe_pero_si_lee(client, auth_headers, manager_a, product_a, ready):
    p, _, _ = ready
    h = auth_headers(manager_a)
    assert client.put(f"{PAR}/{p.id}", json={"service_level": 0.9}, headers=h).status_code == 403
    assert client.post(f"{PAR}/recalculate", headers=h).status_code == 403
    assert client.get(PAR, headers=h).status_code == 200
    assert client.get(f"{PAR}/{p.id}", headers=h).status_code == 200


def test_cajero_y_anonimo_no_acceden(client, auth_headers, cashier_a, product_a):
    h = auth_headers(cashier_a)
    assert client.get(PAR, headers=h).status_code == 403
    assert client.get(f"{PAR}/{product_a.id}", headers=h).status_code == 403
    assert client.put(f"{PAR}/{product_a.id}", json={}, headers=h).status_code == 403
    assert client.get(PAR).status_code == 401


def test_aislamiento_entre_empresas(client, auth_headers, ready, admin_b):
    p, _, _ = ready
    hb = auth_headers(admin_b)
    assert client.get(PAR, headers=hb).json() == []
    assert client.get(f"{PAR}/{p.id}", headers=hb).status_code == 404
    assert client.put(f"{PAR}/{p.id}", json={"service_level": 0.9}, headers=hb).status_code == 404
    assert client.post(f"{PAR}/recalculate", headers=hb).json()["recalculated_products"] == 0


def test_producto_inexistente_o_eliminado_404(client, auth_headers, admin_a, product_a):
    h = auth_headers(admin_a)
    assert client.get(f"{PAR}/99999", headers=h).status_code == 404
    client.delete(f"/api/products/{product_a.id}", headers=h)
    assert client.get(f"{PAR}/{product_a.id}", headers=h).status_code == 404
    assert client.get(PAR, headers=h).json() == []


# ─── HU-015 y HU-016: calculo (T5, T7) ───────────────────────────────────────

def test_calculo_con_la_serie_de_referencia_y_expresiones(client, ready):
    p, _, h = ready
    d = detail(client, h, p)
    assert d["status"] == "ok" and d["history_days"] == 8 and d["lead_time_used"] == 4
    assert d["avg_daily_demand"] == pytest.approx(5.0)
    assert d["demand_std"] == pytest.approx(2.138, abs=1e-3)
    assert d["z_value"] == pytest.approx(1.6449, abs=1e-3)
    assert d["safety_stock"] == 7.03 and d["reorder_point"] == 27.03
    assert d["stock"] == 100 and d["needs_reorder"] is False
    ex = d["expressions"]
    assert ex["safety_stock"] == "SS = 1.6449 × 2.1381 × √4 = 7.03"
    assert ex["reorder_point"] == "ROP = (5.0000 × 4) + 7.03 = 27.03"


def test_expresiones_coherentes_con_los_valores_guardados(client, db, auth_headers, admin_a, company_a, make_product):
    h = auth_headers(admin_a)
    put_settings(client, h, min_history_days=7)
    sup = mk_supplier(db, company_a, lead=7)
    p = make_product(company_a, "Raro", stock=1, supplier_id=sup.id)
    seed_series(db, company_a, p, [3, 0, 1, 8, 2, 0, 6, 5, 1])
    d = detail(client, h, p)
    ss, rop, avg, std, z = d["safety_stock"], d["reorder_point"], d["avg_daily_demand"], d["demand_std"], d["z_value"]
    assert ss == pytest.approx(z * std * 7 ** 0.5, abs=0.01)
    assert rop == pytest.approx(avg * 7 + ss, abs=0.011)
    assert d["expressions"]["safety_stock"].endswith(f"= {ss:.2f}")
    assert d["expressions"]["reorder_point"].endswith(f"= {rop:.2f}") and f"+ {ss:.2f}" in d["expressions"]["reorder_point"]
    assert f"{z:.4f}" in d["expressions"]["safety_stock"] and "√7" in d["expressions"]["safety_stock"]


def test_serie_incluye_dias_sin_venta_con_cero(client, db, ready, company_a, make_product):
    _, sup, h = ready
    q = make_product(company_a, "Huecos", stock=5, supplier_id=sup.id)
    today = today_lima()
    add_sale(db, company_a, q, 4, today - timedelta(days=7))   # primera venta: 8 dias cubiertos
    add_sale(db, company_a, q, 4, today)
    d = detail(client, h, q)
    assert d["history_days"] == 8
    assert d["avg_daily_demand"] == pytest.approx(1.0)       # 8 / 8 dias
    assert d["demand_std"] == pytest.approx((2 * 9 + 6 * 1) ** 0.5 / 7 ** 0.5, abs=1e-3)


def test_historial_se_cuenta_desde_la_primera_venta_de_cualquier_origen(client, db, auth_headers, admin_a, company_a, make_product):
    h = auth_headers(admin_a)
    put_settings(client, h, min_history_days=7)
    sup = mk_supplier(db, company_a, lead=3)
    p = make_product(company_a, "Origen", stock=5, supplier_id=sup.id)
    add_sale(db, company_a, p, 1, today_lima() - timedelta(days=9), source="import")
    add_sale(db, company_a, p, 2, today_lima() - timedelta(days=3), source="inventory")
    d = detail(client, h, p)
    assert d["status"] == "ok" and d["history_days"] == 10


def test_ventana_de_demanda_limita_los_dias_cubiertos(client, db, auth_headers, admin_a, company_a, make_product):
    h = auth_headers(admin_a)
    put_settings(client, h, demand_window_days=30, min_history_days=7)
    sup = mk_supplier(db, company_a, lead=3)
    p = make_product(company_a, "Antiguo", stock=5, supplier_id=sup.id)
    add_sale(db, company_a, p, 10, today_lima() - timedelta(days=100))
    add_sale(db, company_a, p, 3, today_lima() - timedelta(days=2))
    d = detail(client, h, p)
    assert d["history_days"] == 30
    assert d["avg_daily_demand"] == pytest.approx(3 / 30, abs=1e-4)  # la venta de hace 100 dias queda fuera
    put_settings(client, h, demand_window_days=200)
    assert detail(client, h, p)["history_days"] == 101


def test_ventas_anuladas_no_cuentan(client, db, ready):
    p, _, h = ready
    sale = db.query(models.Sale).first()
    sale.status = "cancelled"
    db.commit()
    assert client.post(f"{PAR}/recalculate", headers=h).status_code == 200
    assert detail(client, h, p)["history_days"] == 7


def test_historial_insuficiente_sin_valores_inventados(client, db, auth_headers, admin_a, company_a, make_product):
    h = auth_headers(admin_a)
    sup = mk_supplier(db, company_a, lead=4)
    sin_ventas = make_product(company_a, "Sin ventas", stock=3, supplier_id=sup.id)
    poca = make_product(company_a, "Poca", stock=3, supplier_id=sup.id)
    seed_series(db, company_a, poca, [1, 2, 3])  # 3 dias < 30 (minimo por defecto)
    un_dia = make_product(company_a, "Un dia", stock=3, supplier_id=sup.id)
    add_sale(db, company_a, un_dia, 5, today_lima())
    for p, days in ((sin_ventas, 0), (poca, 3), (un_dia, 1)):
        d = detail(client, h, p)
        assert d["status"] == "insufficient_history" and d["history_days"] == days
        for k in ("avg_daily_demand", "demand_std", "z_value", "safety_stock", "reorder_point"):
            assert d[k] is None
        assert d["needs_reorder"] is False
        assert d["expressions"] == {"safety_stock": None, "reorder_point": None}
        assert "Historial insuficiente" in d["message"]


def test_un_dia_es_insuficiente_incluso_con_minimo_bajo(client, db, auth_headers, admin_a, company_a, make_product):
    h = auth_headers(admin_a)
    put_settings(client, h, min_history_days=7)
    sup = mk_supplier(db, company_a, lead=4)
    p = make_product(company_a, "Hoy", stock=3, supplier_id=sup.id)
    add_sale(db, company_a, p, 5, today_lima())
    assert detail(client, h, p)["status"] == "insufficient_history"


def test_sin_tiempo_de_entrega_sin_valores(client, db, auth_headers, admin_a, company_a, make_product):
    h = auth_headers(admin_a)
    put_settings(client, h, min_history_days=7)
    p = make_product(company_a, "Sin proveedor", stock=3)
    seed_series(db, company_a, p)
    d = detail(client, h, p)
    assert d["status"] == "no_lead_time" and d["lead_time_used"] is None and d["history_days"] == 8
    assert d["safety_stock"] is None and d["reorder_point"] is None and d["needs_reorder"] is False
    assert "Sin tiempo de entrega" in d["message"]
    # con un tiempo propio pasa a ser calculable
    r = client.put(f"{PAR}/{p.id}", json={"lead_time_override_days": 4}, headers=h).json()
    assert r["status"] == "ok" and r["reorder_point"] == 27.03


def test_listado_filtros_y_campos(client, db, ready, company_a, make_product):
    p, sup, h = ready
    low = make_product(company_a, "Bajo stock", stock=20, supplier_id=sup.id)
    seed_series(db, company_a, low)
    nolead = make_product(company_a, "Sin entrega", stock=5)
    seed_series(db, company_a, nolead)
    items = client.get(PAR, headers=h).json()
    assert [i["name"] for i in items] == ["Arroz", "Bajo stock", "Sin entrega"]
    row = next(i for i in items if i["name"] == "Arroz")
    for k in ("product_id", "code", "name", "supplier_name", "lead_time_used", "service_level_used", "avg_daily_demand",
              "demand_std", "history_days", "safety_stock", "reorder_point", "stock", "needs_reorder", "status",
              "calculated_at"):
        assert k in row
    assert row["supplier_name"] == "Proveedor" and row["calculated_at"]
    reorder_now = client.get(PAR, params={"needs_reorder": "true"}, headers=h).json()
    assert [i["name"] for i in reorder_now] == ["Bajo stock"]          # 20 <= 27.03
    assert [i["name"] for i in client.get(PAR, params={"needs_reorder": "false"}, headers=h).json()] == ["Arroz", "Sin entrega"]
    assert [i["name"] for i in client.get(PAR, params={"status": "no_lead_time"}, headers=h).json()] == ["Sin entrega"]
    assert len(client.get(PAR, params={"status": "ok"}, headers=h).json()) == 2
    assert nolead.id  # el producto sin calculo previo se calculo al listar


def test_recalcular_empresa_completa(client, db, ready):
    p, _, h = ready
    db.query(models.InventoryParameter).delete()
    db.commit()
    assert client.post(f"{PAR}/recalculate", headers=h).json() == {"recalculated_products": 1}
    assert detail(client, h, p)["reorder_point"] == 27.03


# ─── T6: disparo automatico ──────────────────────────────────────────────────

def calc_state(db, product):
    db.expire_all()
    prm = db.query(models.InventoryParameter).filter(models.InventoryParameter.product_id == product.id).one()
    return prm.safety_stock, prm.reorder_point, prm.avg_daily_demand, prm.calculated_at


def test_venta_pos_recalcula_el_producto_vendido(client, db, auth_headers, cashier_a, ready):
    p, _, h = ready
    antes = detail(client, h, p)
    assert antes["avg_daily_demand"] == pytest.approx(5.0)
    r = client.post("/api/sales", json={"items": [{"product_id": p.id, "quantity": 20}], "payment_method": "efectivo",
                                         "discount": 0}, headers=auth_headers(cashier_a))
    assert r.status_code == 201
    despues = detail(client, h, p)
    # hoy pasa de 9 a 29 unidades: la media sube a (40 + 20) / 8 = 7.5
    assert despues["avg_daily_demand"] == pytest.approx(7.5)
    assert despues["reorder_point"] != antes["reorder_point"]
    assert despues["stock"] == 80
    expected = 7.5 * 4 + despues["safety_stock"]
    assert despues["reorder_point"] == pytest.approx(expected, abs=0.011)


def test_venta_pos_solo_recalcula_los_productos_vendidos(client, db, auth_headers, cashier_a, ready, company_a, make_product):
    p, sup, h = ready
    q = make_product(company_a, "Otro", stock=10, supplier_id=sup.id)
    seed_series(db, company_a, q)
    detail(client, h, q)
    q_before = calc_state(db, q)
    client.post("/api/sales", json={"items": [{"product_id": p.id, "quantity": 1}], "payment_method": "efectivo",
                                     "discount": 0}, headers=auth_headers(cashier_a))
    assert calc_state(db, q) == q_before
    assert calc_state(db, p)[2] != q_before[2] or calc_state(db, p)[0] != q_before[0]


def test_salidas_y_ajustes_recalculan(client, db, ready):
    p, _, h = ready
    detail(client, h, p)
    # salida por venta: crea venta (demanda) y recalcula
    r = client.post("/api/inventory/movements", json={"product_id": p.id, "movement_type": "out", "quantity": 10,
                                                      "reason_code": "venta"}, headers=h)
    assert r.status_code == 201
    assert detail(client, h, p)["avg_daily_demand"] == pytest.approx(6.25)  # (40 + 10) / 8
    # otras salidas (merma) y ajustes tambien reevaluan, sin cambiar la demanda
    before = calc_state(db, p)
    assert client.post("/api/inventory/movements", json={"product_id": p.id, "movement_type": "out", "quantity": 5,
                                                         "reason_code": "merma"}, headers=h).status_code == 201
    mid = calc_state(db, p)
    assert mid[2] == before[2] and mid[3] > before[3]
    assert client.post("/api/inventory/movements", json={"product_id": p.id, "movement_type": "adjustment",
                                                         "quantity": 3}, headers=h).status_code == 201
    assert calc_state(db, p)[3] > mid[3]
    assert detail(client, h, p)["needs_reorder"] is True  # stock 3 <= ROP


def test_entrada_no_recalcula_pero_needs_reorder_vuelve_a_falso(client, db, ready):
    p, _, h = ready
    client.post("/api/inventory/movements", json={"product_id": p.id, "movement_type": "adjustment", "quantity": 10},
                headers=h)
    d = detail(client, h, p)
    assert d["stock"] == 10 and d["needs_reorder"] is True
    before = calc_state(db, p)
    r = client.post("/api/inventory/movements", json={"product_id": p.id, "movement_type": "in", "quantity": 50,
                                                      "reason_code": "compra"}, headers=h)
    assert r.status_code == 201
    assert calc_state(db, p) == before                     # no se recalculo
    d = detail(client, h, p)
    assert d["stock"] == 60 and d["needs_reorder"] is False
    assert [i["needs_reorder"] for i in client.get(PAR, headers=h).json()] == [False]
    assert client.get(PAR, params={"needs_reorder": "true"}, headers=h).json() == []


def test_importar_y_revertir_recalcula_los_productos_del_lote(client, db, auth_headers, admin_a, company_a, make_product):
    h = auth_headers(admin_a)
    put_settings(client, h, min_history_days=7)
    sup = mk_supplier(db, company_a, lead=4)
    p = make_product(company_a, "Importado", stock=5, code="IMP-1", supplier_id=sup.id)
    q = make_product(company_a, "Ajeno al lote", stock=5, code="IMP-2", supplier_id=sup.id)
    today = today_lima()
    rows = "\n".join(f"{(today - timedelta(days=7 - i)).isoformat()},IMP-1,{v},," for i, v in enumerate(SERIES))
    csv = f"fecha,codigo,cantidad,precio_unitario,documento\n{rows}\n".encode()
    r = client.post("/api/imports/sales", files={"file": ("v.csv", csv, "text/csv")}, headers=h)
    assert r.status_code == 201
    db.expire_all()
    prm = db.query(models.InventoryParameter).filter_by(product_id=p.id).one()  # sin llamar al detalle: ya se calculo
    assert prm.status == "ok" and float(prm.reorder_point) == 27.03
    assert db.query(models.InventoryParameter).filter_by(product_id=q.id).first() is None
    # revertir: el producto queda sin historial
    assert client.delete(f"/api/imports/sales/{r.json()['id']}", headers=h).status_code == 200
    db.expire_all()
    prm = db.query(models.InventoryParameter).filter_by(product_id=p.id).one()
    assert prm.status == "insufficient_history" and prm.reorder_point is None and prm.history_days == 0


def test_cambiar_proveedor_del_producto_recalcula(client, db, ready, company_a):
    p, sup, h = ready
    detail(client, h, p)
    s2 = mk_supplier(db, company_a, lead=10, name="Lento")
    assert client.put(f"/api/products/{p.id}", json={"supplier_id": s2.id}, headers=h).status_code == 200
    db.expire_all()
    prm = db.query(models.InventoryParameter).filter_by(product_id=p.id).one()
    assert prm.lead_time_used == 10 and float(prm.reorder_point) > 27.03


def test_cambiar_tiempo_de_entrega_del_proveedor_recalcula_sus_productos(client, db, ready):
    p, sup, h = ready
    detail(client, h, p)
    assert client.put(f"/api/suppliers/{sup.id}", json={"lead_time_days": 6}, headers=h).status_code == 200
    assert detail(client, h, p)["lead_time_used"] == 6


def test_fallo_del_recalculo_no_rompe_la_venta(client, db, monkeypatch, auth_headers, cashier_a, ready):
    p, _, h = ready

    def boom(*a, **k):
        raise RuntimeError("fallo simulado")

    monkeypatch.setattr(reorder_runner, "recalculate_product", boom)
    r = client.post("/api/sales", json={"items": [{"product_id": p.id, "quantity": 2}], "payment_method": "efectivo",
                                         "discount": 0}, headers=auth_headers(cashier_a))
    assert r.status_code == 201
    assert db.query(models.Sale).filter(models.Sale.id == r.json()["id"]).count() == 1
    db.expire_all()
    assert db.get(models.Product, p.id).stock == 98
    # tampoco rompen movimientos ni importaciones
    assert client.post("/api/inventory/movements", json={"product_id": p.id, "movement_type": "out", "quantity": 1,
                                                         "reason_code": "merma"}, headers=h).status_code == 201
    csv = f"fecha,codigo,cantidad,precio_unitario,documento\n{today_lima().isoformat()},ARR,1,,\n".encode()
    assert client.post("/api/imports/sales", files={"file": ("v.csv", csv, "text/csv")}, headers=h).status_code == 201


# ─── T8: productos ───────────────────────────────────────────────────────────

def test_productos_incluyen_punto_de_reorden_y_needs_reorder(client, db, ready, company_a, make_product):
    p, sup, h = ready
    low = make_product(company_a, "Bajo", stock=20, code="LOW", supplier_id=sup.id)
    seed_series(db, company_a, low)
    plain = make_product(company_a, "Nuevo", stock=1, code="NEW")
    client.post(f"{PAR}/recalculate", headers=h)
    by_name = {i["name"]: i for i in client.get("/api/products", headers=h).json()}
    assert by_name["Arroz"]["reorder_point"] == 27.03 and by_name["Arroz"]["needs_reorder"] is False
    assert by_name["Bajo"]["reorder_point"] == 27.03 and by_name["Bajo"]["needs_reorder"] is True
    assert by_name["Nuevo"]["reorder_point"] is None and by_name["Nuevo"]["needs_reorder"] is False
    one = client.get(f"/api/products/{low.id}", headers=h).json()
    assert one["needs_reorder"] is True and plain.id
