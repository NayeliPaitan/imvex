"""Sprint 6 - HU-020: indicadores de la Tabla 3 (D-25). Los valores esperados se calcularon a mano."""
from datetime import date, timedelta

import pytest

import models
from services import indicators
from timeutils import lima_day_bounds, lima_month_bounds, today_lima

IND = "/api/dashboard/indicators"


def prev_month_first(today=None):
    today = today or today_lima()
    return (today.replace(day=1) - timedelta(days=1)).replace(day=1)


def month_str(first):
    return f"{first.year:04d}-{first.month:02d}"


def at(first, day, hour=12):
    """Instante (UTC) del dia `day` del mes que empieza en `first`, a las `hour` de Lima."""
    return lima_day_bounds(first.replace(day=day))[0] + timedelta(hours=hour)


def add_move(db, company, product, mtype, qty, prev, new, when):
    db.add(models.InventoryMovement(company_id=company.id, product_id=product.id, movement_type=mtype, quantity=qty,
                                    previous_stock=prev, new_stock=new, created_at=when))
    db.commit()


def add_sale(db, company, product, qty, when, source="pos", status="completed"):
    sale = models.Sale(company_id=company.id, sale_date=when, total_amount=0, status=status, source=source)
    db.add(sale)
    db.flush()
    db.add(models.SaleItem(sale_id=sale.id, product_id=product.id, quantity=qty, unit_price=1, subtotal=qty))
    db.commit()


def set_cost(db, product, cost):
    db.query(models.Product).filter_by(id=product.id).update({"unit_cost": cost})
    db.commit()


def get(client, headers, month=None, **kw):
    params = {"month": month} if month else {}
    return client.get(IND, params=params, headers=headers)


# ─── Rotacion ────────────────────────────────────────────────────────────────

def test_rotacion_con_reconstruccion_del_stock_inicial(client, db, company_a, admin_a, auth_headers, make_product):
    """Mes anterior M.
    P1 (costo 10, stock actual 40): entrada 30->50 en M (+20) y salida 50->40 despues de M (-10).
      stock al inicio de M = 40 - (+20 - 10) = 30; al final de M = 40 - (-10) = 50.
    P2 (costo 20, stock actual 8): salida 10->8 en M (-2). Inicio = 8 - (-2) = 10; final = 8.
    P3 inactivo (stock 100, costo 5): no cuenta.
    Inventario inicial = 30*10 + 10*20 = 500; final = 50*10 + 8*20 = 660; promedio = 580.
    Costo de ventas en M = pos 3*10 + importada 2*20 = 70 (la anulada y la de otro mes no cuentan).
    Rotacion = 70 / 580 = 0.1207 -> 0.12."""
    first = prev_month_first()
    after = lima_month_bounds(first)[1] + timedelta(days=1, hours=12)
    p1 = make_product(company_a, "P1", stock=40, code="P1")
    p2 = make_product(company_a, "P2", stock=8, code="P2")
    p3 = make_product(company_a, "P3", stock=100, code="P3", is_active=False)
    set_cost(db, p2, "20.00")
    set_cost(db, p3, "5.00")
    add_move(db, company_a, p1, "in", 20, 30, 50, at(first, 3))
    add_move(db, company_a, p1, "out", 10, 50, 40, after)
    add_move(db, company_a, p2, "out", 2, 10, 8, at(first, 10))
    add_sale(db, company_a, p1, 3, at(first, 5), source="pos")
    add_sale(db, company_a, p2, 2, at(first, 6), source="import")
    add_sale(db, company_a, p1, 100, at(first, 7), status="cancelled")
    add_sale(db, company_a, p1, 5, after)

    r = get(client, auth_headers(admin_a), month_str(first))
    assert r.status_code == 200
    rot = r.json()["indicators"]["rotation"]
    assert rot["opening_value"] == 500.0 and rot["closing_value"] == 660.0
    assert rot["numerator"] == 70.0 and rot["denominator"] == 580.0
    assert rot["value"] == 0.12
    assert rot["status"] == "ok" and rot["unit"] == "veces" and "÷" in rot["formula"]
    assert r.json()["month"] == month_str(first)
    assert r.json()["period"]["is_current"] is False


def test_rotacion_sin_inventario_es_nula(client, company_a, admin_a, auth_headers):
    r = get(client, auth_headers(admin_a))
    rot = r.json()["indicators"]["rotation"]
    assert rot["value"] is None and rot["status"] == "no_data" and rot["status_label"] == "Sin datos"
    assert rot["denominator"] == 0


def test_rotacion_sin_ventas_es_cero(client, company_a, admin_a, auth_headers, make_product):
    make_product(company_a, "P", stock=5)  # inventario 50, sin ventas
    rot = get(client, auth_headers(admin_a)).json()["indicators"]["rotation"]
    assert rot["value"] == 0.0 and rot["status"] == "ok" and rot["denominator"] == 50.0


def test_mes_en_curso_por_defecto(client, company_a, admin_a, auth_headers):
    r = get(client, auth_headers(admin_a)).json()
    first = today_lima().replace(day=1)
    assert r["month"] == month_str(first)
    assert r["period"] == {"from": first.isoformat(), "to": today_lima().isoformat(), "is_current": True}
    assert set(r["indicators"]) == {"rotation", "abc_accuracy", "immobilized", "stockouts"}
    assert r["abc_distribution"] == {"run": None, "categories": []}
    assert r["reorder_alerts"] == []


# ─── Exactitud ABC ───────────────────────────────────────────────────────────

def test_exactitud_coincide_con_la_ultima_ejecucion_abc(client, db, company_a, admin_a, auth_headers, make_product):
    """Ventas: Pa 70 u (700), Pb 20 u (200), Pc 10 u (100) a costo 10 -> acumulados 70 %, 90 %, 100 % -> A, B, C.
    Manual: Pa=A (coincide), Pb=A (no), Pc=C (coincide) -> 2 de 3 = 66.67 %."""
    h = auth_headers(admin_a)
    day = today_lima() - timedelta(days=10)
    for code, units, manual in (("Pa", 70, "A"), ("Pb", 20, "A"), ("Pc", 10, "C")):
        p = make_product(company_a, code, stock=100, code=code, manual_abc=manual)
        add_sale(db, company_a, p, units, lima_day_bounds(day)[0] + timedelta(hours=12))
    # sin ejecucion previa -> sin datos
    assert get(client, h).json()["indicators"]["abc_accuracy"]["value"] is None
    run = client.post("/api/abc/run", headers=h).json()
    acc = get(client, h).json()["indicators"]["abc_accuracy"]
    assert acc["value"] == 66.67 and acc["numerator"] == 2 and acc["denominator"] == 3
    assert acc["value"] == run["accuracy"]["percentage"] == client.get("/api/abc/latest", headers=h).json()["accuracy"]["percentage"]
    assert acc["run_id"] == run["run"]["id"]
    dist = get(client, h).json()["abc_distribution"]
    assert dist["run"]["id"] == run["run"]["id"]
    by_cat = {c["category"]: c for c in dist["categories"]}
    assert [by_cat[c]["products"] for c in "ABC"] == [1, 1, 1]
    assert [by_cat[c]["percentage"] for c in "ABC"] == [70.0, 20.0, 10.0]


def test_exactitud_nula_si_ningun_producto_tiene_clasificacion_manual(client, db, company_a, admin_a, auth_headers, make_product):
    h = auth_headers(admin_a)
    p = make_product(company_a, "P", stock=5)
    add_sale(db, company_a, p, 3, lima_day_bounds(today_lima() - timedelta(days=2))[0] + timedelta(hours=12))
    client.post("/api/abc/run", headers=h)
    acc = get(client, h).json()["indicators"]["abc_accuracy"]
    assert acc["value"] is None and acc["status"] == "no_data"


# ─── Capital inmovilizado ────────────────────────────────────────────────────

def test_porcentaje_inmovilizado_coincide_con_dead_stock(client, db, company_a, admin_a, auth_headers, make_product):
    """X: stock 10 x 10 = 100, entrada hace 200 d y sin ventas -> inmovilizado. Y: stock 30 x 10 = 300 con venta
    ayer -> rota. Total 400; inmovilizado 100 -> 25.00 %."""
    h = auth_headers(admin_a)
    x = make_product(company_a, "X", stock=10, code="X")
    y = make_product(company_a, "Y", stock=30, code="Y")
    add_move(db, company_a, x, "in", 10, 0, 10, lima_day_bounds(today_lima() - timedelta(days=200))[0] + timedelta(hours=12))
    add_move(db, company_a, y, "in", 30, 0, 30, lima_day_bounds(today_lima() - timedelta(days=200))[0] + timedelta(hours=12))
    add_sale(db, company_a, y, 1, lima_day_bounds(today_lima() - timedelta(days=1))[0] + timedelta(hours=12))
    imm = get(client, h).json()["indicators"]["immobilized"]
    live = client.get("/api/dead-stock", headers=h).json()
    assert imm["value"] == live["immobilized_percentage"] == 25.0
    assert imm["numerator"] == live["total_immobilized_value"] == 100.0
    assert imm["denominator"] == live["inventory_total_value"] == 400.0
    assert imm["threshold_days"] == 90


def test_inmovilizado_usa_el_umbral_de_la_empresa(client, db, company_a, admin_a, auth_headers, make_product):
    h = auth_headers(admin_a)
    x = make_product(company_a, "X", stock=10, code="X")
    add_move(db, company_a, x, "in", 10, 0, 10, lima_day_bounds(today_lima() - timedelta(days=120))[0] + timedelta(hours=12))
    assert get(client, h).json()["indicators"]["immobilized"]["value"] == 100.0  # 120 dias >= 90
    db.query(models.CompanySettings).filter_by(company_id=company_a.id).update({"dead_stock_days": 180})
    db.commit()
    imm = get(client, h).json()["indicators"]["immobilized"]
    assert imm["value"] == 0.0 and imm["threshold_days"] == 180
    assert imm["value"] == client.get("/api/dead-stock", headers=h).json()["immobilized_percentage"]


def test_inmovilizado_nulo_sin_inventario(client, company_a, admin_a, auth_headers):
    imm = get(client, auth_headers(admin_a)).json()["indicators"]["immobilized"]
    assert imm["value"] is None and imm["status"] == "no_data"


# ─── Quiebres de stock ───────────────────────────────────────────────────────

def test_quiebres_cuentan_transiciones_a_cero_entre_pedidos_pos_e_inventory(client, db, company_a, admin_a, auth_headers, make_product):
    """Eventos del mes M: P1 salida 5->0, P2 salida 10->0 y P2 ajuste 3->0 = 3. No cuentan: entrada 0->10,
    salida 8->3, movimiento 0->0 y un 5->0 del mes siguiente. Pedidos de M: pos x3 + inventory x1 = 4
    (la importada, la anulada y la de otro mes no cuentan). Quiebres = 3 / 4 x 100 = 75.00 %."""
    first = prev_month_first()
    nxt = lima_month_bounds(first)[1] + timedelta(days=1, hours=12)
    p1 = make_product(company_a, "P1", stock=10)
    p2 = make_product(company_a, "P2", stock=0)
    p3 = make_product(company_a, "P3", stock=3)
    add_move(db, company_a, p1, "out", 5, 5, 0, at(first, 2))
    add_move(db, company_a, p1, "in", 10, 0, 10, at(first, 3))
    add_move(db, company_a, p2, "out", 10, 10, 0, at(first, 4))
    add_move(db, company_a, p2, "adjustment", 0, 3, 0, at(first, 5))
    add_move(db, company_a, p3, "out", 5, 8, 3, at(first, 6))
    add_move(db, company_a, p3, "out", 0, 0, 0, at(first, 7))
    add_move(db, company_a, p1, "out", 5, 5, 0, nxt)
    for d in (2, 3, 4):
        add_sale(db, company_a, p1, 1, at(first, d), source="pos")
    add_sale(db, company_a, p1, 1, at(first, 8), source="inventory")
    add_sale(db, company_a, p1, 1, at(first, 9), source="import")
    add_sale(db, company_a, p1, 1, at(first, 9), source="pos", status="cancelled")
    add_sale(db, company_a, p1, 1, nxt, source="pos")
    q = get(client, auth_headers(admin_a), month_str(first)).json()["indicators"]["stockouts"]
    assert q["numerator"] == 3 and q["denominator"] == 4 and q["value"] == 75.0
    assert q["status"] == "ok" and "×" in q["formula"]


def test_quiebres_nulos_sin_pedidos(client, db, company_a, admin_a, auth_headers, make_product):
    first = prev_month_first()
    p = make_product(company_a, "P", stock=0)
    add_move(db, company_a, p, "out", 5, 5, 0, at(first, 2))
    add_sale(db, company_a, p, 1, at(first, 3), source="import")  # solo historial importado: no es pedido
    q = get(client, auth_headers(admin_a), month_str(first)).json()["indicators"]["stockouts"]
    assert q["numerator"] == 1 and q["denominator"] == 0
    assert q["value"] is None and q["status"] == "no_data"


def test_quiebre_real_del_pos_y_de_inventario(client, company_a, admin_a, manager_a, auth_headers, make_product):
    """Un quiebre generado por la API (venta POS que deja el stock en 0) se cuenta en el mes en curso."""
    p = make_product(company_a, "P", stock=2, code="P")
    r = client.post("/api/sales", json={"items": [{"product_id": p.id, "quantity": 2}], "payment_method": "efectivo"},
                    headers=auth_headers(admin_a))
    assert r.status_code == 201, r.text
    q = get(client, auth_headers(admin_a)).json()["indicators"]["stockouts"]
    assert q["numerator"] == 1 and q["denominator"] == 1 and q["value"] == 100.0


# ─── Reposicion ──────────────────────────────────────────────────────────────

def test_lista_de_reposicion(client, db, company_a, admin_a, auth_headers, make_product):
    sup = models.Supplier(company_id=company_a.id, name="Prov", lead_time_days=7)
    db.add(sup)
    db.commit()
    a = make_product(company_a, "Bajo", stock=5, code="B", supplier_id=sup.id)
    b = make_product(company_a, "Justo", stock=20, code="J")
    c = make_product(company_a, "Alto", stock=50, code="A")
    d = make_product(company_a, "Inactivo", stock=1, code="I", is_active=False)
    for p, rop in ((a, 20), (b, 20), (c, 20), (d, 20)):
        db.add(models.InventoryParameter(company_id=company_a.id, product_id=p.id, status="ok", reorder_point=rop,
                                         lead_time_used=7 if p is a else None))
    db.commit()
    alerts = get(client, auth_headers(admin_a)).json()["reorder_alerts"]
    assert [x["code"] for x in alerts] == ["B", "J"]  # stock <= ROP; mayor faltante primero
    assert alerts[0] == {"product_id": a.id, "code": "B", "name": "Bajo", "stock": 5, "reorder_point": 20.0,
                         "shortfall": 15.0, "supplier_name": "Prov", "lead_time_days": 7}
    assert alerts[1]["stock"] == 20 and alerts[1]["shortfall"] == 0.0 and alerts[1]["supplier_name"] is None


# ─── Validacion, historial, roles y aislamiento ──────────────────────────────

def test_mes_futuro_o_mal_formado_es_422(client, company_a, admin_a, auth_headers):
    h = auth_headers(admin_a)
    cur = today_lima().replace(day=1)
    future = month_str((cur + timedelta(days=32)).replace(day=1))
    for bad in (future, "2026-13", "2026-00", "2026-1", "abc", "202611", "2026-11-01", "0"):
        assert get(client, h, bad).status_code == 422, bad
    assert get(client, h, month_str(cur)).status_code == 200
    assert get(client, h, "2000-01").status_code == 200


def test_parse_month_unitario():
    today = date(2026, 11, 29)
    assert indicators.parse_month(None, today) == date(2026, 11, 1)
    assert indicators.parse_month("2026-11", today) == date(2026, 11, 1)
    assert indicators.parse_month("2025-12", today) == date(2025, 12, 1)
    for bad in ("2026-12", "2027-01", "2026-13", "x"):
        with pytest.raises(ValueError):
            indicators.parse_month(bad, today)


def test_historial_de_meses(client, db, company_a, admin_a, auth_headers, make_product):
    h = auth_headers(admin_a)
    first = prev_month_first()
    p = make_product(company_a, "P", stock=10, code="P")
    add_sale(db, company_a, p, 4, at(first, 5))
    r = client.get(IND + "/history", headers=h)
    assert r.status_code == 200
    hist = r.json()
    assert len(hist) == 6
    cur = today_lima().replace(day=1)
    assert hist[-1]["month"] == month_str(cur) and hist[-2]["month"] == month_str(first)
    months = [x["month"] for x in hist]
    assert months == sorted(months) and len(set(months)) == 6
    # cada mes coincide con la consulta directa
    direct = get(client, h, month_str(first)).json()["indicators"]
    assert hist[-2]["indicators"]["rotation"]["value"] == direct["rotation"]["value"]
    assert hist[-2]["indicators"]["rotation"]["numerator"] == 40.0
    assert len(client.get(IND + "/history?months=12", headers=h).json()) == 12
    assert len(client.get(IND + "/history?months=1", headers=h).json()) == 1
    for bad in (0, 13, -1):
        assert client.get(IND + f"/history?months={bad}", headers=h).status_code == 422


def test_roles_sin_acceso(client, company_a, manager_a, cashier_a, superadmin, auth_headers):
    for u in (manager_a, cashier_a, superadmin):
        assert client.get(IND, headers=auth_headers(u)).status_code == 403
        assert client.get(IND + "/history", headers=auth_headers(u)).status_code == 403
    assert client.get(IND).status_code == 401


def test_empresas_aisladas(client, db, company_a, company_b, admin_a, admin_b, auth_headers, make_product):
    p = make_product(company_a, "P", stock=10, code="P")
    add_sale(db, company_a, p, 4, lima_day_bounds()[0] + timedelta(hours=1))
    add_move(db, company_a, p, "out", 10, 10, 0, lima_day_bounds()[0] + timedelta(hours=1))
    db.add(models.InventoryParameter(company_id=company_a.id, product_id=p.id, status="ok", reorder_point=20))
    db.commit()
    mine = get(client, auth_headers(admin_a)).json()
    other = get(client, auth_headers(admin_b)).json()
    assert mine["indicators"]["rotation"]["numerator"] == 40.0
    assert len(mine["reorder_alerts"]) == 1
    for ind in other["indicators"].values():
        assert ind["value"] is None
    assert other["indicators"]["rotation"]["numerator"] == 0.0
    assert other["reorder_alerts"] == [] and other["abc_distribution"]["run"] is None


def test_meses_anteriores_a_2000_o_con_digitos_no_ascii_son_422(client, company_a, admin_a, auth_headers):
    h = auth_headers(admin_a)
    for bad in ("0001-01", "1999-12", "０２０２-01", "2026-０１"):
        assert get(client, h, bad).status_code == 422, bad
    assert get(client, h, "2000-01").status_code == 200
    with pytest.raises(ValueError, match="2000-01"):
        indicators.parse_month("1999-12", date(2026, 11, 29))
