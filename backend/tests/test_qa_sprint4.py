"""QA Sprint 4: escenarios calculados a mano a traves de la API y casos limite adicionales."""
from datetime import timedelta

import pytest

from services import reorder_runner
from timeutils import today_lima
from test_sprint4_reorder_api import (  # noqa: F401  (ready es un fixture reutilizado)
    PAR, SET, add_sale, detail, mk_supplier, put_settings, ready, seed_series,
)


def import_series(client, h, code, series):
    """Importa por la API una venta por dia (la serie termina hoy); los ceros no generan fila."""
    today = today_lima()
    n = len(series)
    rows = "\n".join(f"{(today - timedelta(days=n - 1 - i)).isoformat()},{code},{q},," for i, q in enumerate(series) if q)
    csv = f"fecha,codigo,cantidad,precio_unitario,documento\n{rows}\n".encode()
    r = client.post("/api/imports/sales", files={"file": ("v.csv", csv, "text/csv")}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


# --- Escenarios calculados a mano ------------------------------------------------

def test_escenario_a_tiempo_propio_prevalece_y_nivel_propio(client, db, auth_headers, admin_a, company_a, make_product):
    """Serie [3,0,5,2,0,0,8,1,4,6]: n=10, media 2.9, suma de cuadrados 70.9, var 7.8778, sigma 2.8067.
    Nivel propio 0.975 (z=1.9600), L propio 5 (proveedor 9): SS=1.96*2.8067*sqrt5=12.30; ROP=2.9*5+12.30=26.80."""
    h = auth_headers(admin_a)
    put_settings(client, h, min_history_days=7)
    sup = mk_supplier(db, company_a, lead=9)
    p = make_product(company_a, "A", stock=500, code="A-1", supplier_id=sup.id)
    import_series(client, h, "A-1", [3, 0, 5, 2, 0, 0, 8, 1, 4, 6])
    r = client.put(f"{PAR}/{p.id}", json={"service_level": 0.975, "lead_time_override_days": 5}, headers=h)
    assert r.status_code == 200
    d = detail(client, h, p)
    assert d["status"] == "ok" and d["history_days"] == 10 and d["lead_time_used"] == 5
    assert d["service_level_used"] == 0.975
    assert d["avg_daily_demand"] == 2.9
    assert d["demand_std"] == pytest.approx(2.8067, abs=1e-4)
    assert d["z_value"] == pytest.approx(1.9600, abs=1e-4)
    assert d["safety_stock"] == 12.30 and d["reorder_point"] == 26.80
    assert d["expressions"]["safety_stock"] == "SS = 1.9600 × 2.8067 × √5 = 12.30"
    # sin tiempo propio vuelve al del proveedor (L=9): SS = 1.96*2.8067*3 = 16.50, ROP = 2.9*9 + 16.50 = 42.60
    d = client.put(f"{PAR}/{p.id}", json={"lead_time_override_days": None}, headers=h).json()
    assert d["lead_time_used"] == 9 and d["safety_stock"] == 16.50 and d["reorder_point"] == 42.60


def test_escenario_b_limite_del_historial_minimo(client, db, auth_headers, admin_a, company_a, make_product):
    """Serie [4,0,0,6,2,0,1], minimo 7, L=3, nivel 0.95: 7 dias es calculable (SS 6.67, ROP 12.24);
    con 6 dias (primera venta un dia despues) es no calculable."""
    h = auth_headers(admin_a)
    put_settings(client, h, min_history_days=7)
    sup = mk_supplier(db, company_a, lead=3)
    ok = make_product(company_a, "Ok7", stock=100, code="B-1", supplier_id=sup.id)
    corto = make_product(company_a, "Corto6", stock=100, code="B-2", supplier_id=sup.id)
    import_series(client, h, "B-1", [4, 0, 0, 6, 2, 0, 1])
    import_series(client, h, "B-2", [6, 2, 0, 1, 0, 3])  # 6 dias
    d = detail(client, h, ok)
    assert d["status"] == "ok" and d["history_days"] == 7
    assert d["avg_daily_demand"] == pytest.approx(1.8571, abs=1e-4)
    assert d["demand_std"] == pytest.approx(2.3401, abs=1e-4)
    assert d["z_value"] == pytest.approx(1.6449, abs=1e-4)
    assert d["safety_stock"] == 6.67 and d["reorder_point"] == 12.24
    c = detail(client, h, corto)
    assert c["status"] == "insufficient_history" and c["history_days"] == 6
    assert all(c[k] is None for k in ("avg_daily_demand", "demand_std", "z_value", "safety_stock", "reorder_point"))
    # nivel de la empresa 0.90 (z=1.2816): SS = 1.2816*2.3401*sqrt3 = 5.19; ROP = 1.8571*3 + 5.19 = 10.77
    r = put_settings(client, h, service_level=0.9)
    assert r.json()["recalculated_products"] == 2
    d = detail(client, h, ok)
    assert d["safety_stock"] == 5.19 and d["reorder_point"] == 10.77


# --- Casos adicionales -----------------------------------------------------------

def test_venta_pos_con_dos_productos_recalcula_ambos(client, db, auth_headers, cashier_a, admin_a, company_a, make_product):
    h = auth_headers(admin_a)
    put_settings(client, h, min_history_days=7)
    sup = mk_supplier(db, company_a, lead=4)
    ps = [make_product(company_a, n, stock=100, supplier_id=sup.id) for n in ("P1", "P2")]
    for p in ps:
        seed_series(db, company_a, p)
        assert detail(client, h, p)["avg_daily_demand"] == 5.0
    r = client.post("/api/sales", json={"items": [{"product_id": p.id, "quantity": 8} for p in ps],
                                         "payment_method": "efectivo", "discount": 0}, headers=auth_headers(cashier_a))
    assert r.status_code == 201
    for p in ps:  # (40 + 8) / 8 = 6
        assert detail(client, h, p)["avg_daily_demand"] == 6.0


def test_ventas_de_otra_empresa_no_cuentan(client, db, auth_headers, admin_a, company_a, company_b, make_product):
    h = auth_headers(admin_a)
    put_settings(client, h, min_history_days=7)
    sup = mk_supplier(db, company_a, lead=4)
    p = make_product(company_a, "Aislado", stock=10, supplier_id=sup.id)
    add_sale(db, company_b, p, 50, today_lima() - timedelta(days=20))  # venta ajena que referencia el producto
    d = detail(client, h, p)
    assert d["status"] == "insufficient_history" and d["history_days"] == 0


def test_primera_venta_exactamente_en_la_ventana(client, db, auth_headers, admin_a, company_a, make_product):
    h = auth_headers(admin_a)
    put_settings(client, h, demand_window_days=30, min_history_days=7)
    sup = mk_supplier(db, company_a, lead=2)
    p = make_product(company_a, "Borde", stock=10, supplier_id=sup.id)
    add_sale(db, company_a, p, 3, today_lima() - timedelta(days=29))
    assert detail(client, h, p)["history_days"] == 30
    add_sale(db, company_a, p, 3, today_lima() - timedelta(days=30))  # mas antigua: sigue topado a 30
    d = detail(client, h, p)
    assert d["history_days"] == 30 and d["avg_daily_demand"] == pytest.approx(3 / 30, abs=1e-4)


def test_revertir_importacion_restaura_los_valores_previos(client, db, auth_headers, admin_a, company_a, make_product):
    h = auth_headers(admin_a)
    put_settings(client, h, min_history_days=7)
    sup = mk_supplier(db, company_a, lead=4)
    p = make_product(company_a, "Rev", stock=100, code="REV", supplier_id=sup.id)
    for i, q in enumerate([2, 4, 4, 4, 5, 5, 7, 9]):
        add_sale(db, company_a, p, q, today_lima() - timedelta(days=7 - i))
    antes = detail(client, h, p)
    assert antes["reorder_point"] == 27.03
    batch = import_series(client, h, "REV", [0, 0, 0, 0, 0, 0, 0, 30])  # +30 hoy
    db.expire_all()
    from models import InventoryParameter
    assert float(db.query(InventoryParameter).filter_by(product_id=p.id).one().avg_daily_demand) != 5.0
    assert client.delete(f"/api/imports/sales/{batch}", headers=h).status_code == 200
    db.expire_all()
    prm = db.query(InventoryParameter).filter_by(product_id=p.id).one()  # sin consultar el detalle
    assert float(prm.avg_daily_demand) == 5.0 and float(prm.reorder_point) == 27.03 and prm.history_days == 8


def test_needs_reorder_en_el_borde_stock_igual_al_rop(client, db, auth_headers, admin_a, company_a, make_product):
    h = auth_headers(admin_a)
    put_settings(client, h, min_history_days=7)
    sup = mk_supplier(db, company_a, lead=4)
    p = make_product(company_a, "Borde", stock=100, supplier_id=sup.id)
    seed_series(db, company_a, p)  # ROP 27.03
    detail(client, h, p)
    for stock, expected in ((27, True), (28, False)):
        assert client.post("/api/inventory/movements", json={"product_id": p.id, "movement_type": "adjustment",
                                                             "quantity": stock}, headers=h).status_code == 201
        assert detail(client, h, p)["needs_reorder"] is expected


@pytest.mark.parametrize("body", [
    {"service_level": 0.4}, {"service_level": 1.0}, {"service_level": 0.9995}, {"service_level": 0.4999},
    {"demand_window_days": 29}, {"demand_window_days": 731}, {"min_history_days": 6}, {"min_history_days": 366},
    {"abc_window_days": 29}, {"abc_window_days": 731}, {"dead_stock_days": 120}, {"dead_stock_days": 0},
    {"min_history_days": 100, "demand_window_days": 60},
])
def test_ajustes_invalidos_422(client, auth_headers, admin_a, body):
    assert client.put(SET, json=body, headers=auth_headers(admin_a)).status_code == 422


def test_ajustes_limites_validos(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    for body in ({"service_level": 0.5}, {"service_level": 0.999}, {"demand_window_days": 30, "min_history_days": 7},
                 {"demand_window_days": 730, "min_history_days": 365}, {"dead_stock_days": 90},
                 {"dead_stock_days": 180}, {"dead_stock_days": 365}, {"abc_window_days": 30}, {"abc_window_days": 730}):
        assert client.put(SET, json=body, headers=h).status_code == 200, body


def test_reducir_ventana_por_debajo_del_minimo_guardado_422(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    assert put_settings(client, h, demand_window_days=90, min_history_days=60).status_code == 200
    assert put_settings(client, h, demand_window_days=45).status_code == 422
    assert client.get(SET, headers=h).json()["demand_window_days"] == 90  # no se guardo


def test_permisos_ajustes_y_parametros(client, auth_headers, manager_a, cashier_a, admin_b, ready):
    p, _, _ = ready
    m, c = auth_headers(manager_a), auth_headers(cashier_a)
    assert client.get(PAR, headers=m).status_code == 200 and client.get(f"{PAR}/{p.id}", headers=m).status_code == 200
    assert client.put(f"{PAR}/{p.id}", json={"service_level": 0.9}, headers=m).status_code == 403
    assert client.post(f"{PAR}/recalculate", headers=m).status_code == 403
    assert client.put(SET, json={"service_level": 0.9}, headers=m).status_code == 403
    assert client.get(PAR, headers=c).status_code == 403 and client.get(f"{PAR}/{p.id}", headers=c).status_code == 403
    assert client.post(f"{PAR}/recalculate", headers=c).status_code == 403
    hb = auth_headers(admin_b)  # otra empresa: no ve ni modifica
    assert client.get(PAR, headers=hb).json() == []
    assert client.get(f"{PAR}/{p.id}", headers=hb).status_code == 404
    assert client.put(f"{PAR}/{p.id}", json={"service_level": 0.9}, headers=hb).status_code == 404


def test_fallo_del_recalculo_no_impide_guardar_ajustes(client, monkeypatch, ready):
    p, _, h = ready

    def boom(*a, **k):
        raise RuntimeError("fallo simulado")

    monkeypatch.setattr(reorder_runner, "recalculate_product", boom)
    r = put_settings(client, h, service_level=0.9)
    assert r.status_code == 200 and r.json()["service_level"] == 0.9 and r.json()["recalculated_products"] is None


def test_tiempo_de_entrega_propio_fuera_de_rango_422(client, ready):
    p, _, h = ready
    for v in (0, -1, 366):
        assert client.put(f"{PAR}/{p.id}", json={"lead_time_override_days": v}, headers=h).status_code == 422
    for v in (1, 365):
        assert client.put(f"{PAR}/{p.id}", json={"lead_time_override_days": v}, headers=h).status_code == 200
