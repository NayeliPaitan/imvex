"""QA Sprint 3: pruebas independientes de extremo a extremo (API) con cálculos hechos a mano.

Las pruebas marcadas "DEFECTO" documentan comportamientos que incumplen la especificación; fallan
hasta que se corrija el código de la aplicación.
"""
import io
from datetime import datetime, timedelta

import pytest
import pytz
from openpyxl import load_workbook

import models
from services import abc_runner
from timeutils import lima_day_bounds, today_lima

A = "/api/abc"
LIMA = pytz.timezone("America/Lima")


# ─── helpers ──────────────────────────────────────────────────────────────────

def new_product(client, h, code, cost, **kw):
    body = {"code": code, "name": f"Prod {code}", "unit_cost": cost, "sale_price": "20.00", "stock": 100000}
    body.update(kw)
    r = client.post("/api/products", json=body, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def sell(client, h, product_id, qty):
    r = client.post("/api/sales", json={"items": [{"product_id": product_id, "quantity": qty}]}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def db_sale(db, company, product_id, qty, days_ago, source="pos", status="completed"):
    d = today_lima() - timedelta(days=days_ago)
    s = models.Sale(company_id=company.id, sale_date=lima_day_bounds(d)[0] + timedelta(hours=12),
                    total_amount=0, status=status, source=source)
    db.add(s)
    db.flush()
    db.add(models.SaleItem(sale_id=s.id, product_id=product_id, quantity=qty, unit_price=1, subtotal=qty))
    db.commit()


def latest(client, h):
    r = client.get(f"{A}/latest", headers=h)
    assert r.status_code == 200
    return r.json()


def by_code(detail):
    return {i["code"]: i for i in detail["items"]}


# ─── ABC de extremo a extremo (API real: productos, ventas, POST /run, GET /latest) ──

def test_abc_e2e_cinco_productos_500_300_100_60_40(client, auth_headers, admin_a):
    """Valores 500, 300, 100, 60, 40 (total 1000): acumulados 50, 80, 90, 96, 100 -> A, A, B, C, C."""
    h = auth_headers(admin_a)
    spec = [("P1", "10.00", 50), ("P2", "10.00", 30), ("P3", "10.00", 10), ("P4", "10.00", 6), ("P5", "10.00", 4)]
    for code, cost, units in spec:
        p = new_product(client, h, code, cost)
        sell(client, h, p["id"], units)
    assert client.post(f"{A}/run", headers=h).status_code == 201
    d = latest(client, h)
    assert d["run"]["total_consumption_value"] == 1000.0 and d["run"]["trigger"] == "manual"
    items = d["items"]
    assert [i["code"] for i in items] == ["P1", "P2", "P3", "P4", "P5"]
    assert [i["consumption_value"] for i in items] == [500.0, 300.0, 100.0, 60.0, 40.0]
    assert [i["percentage"] for i in items] == [50.0, 30.0, 10.0, 6.0, 4.0]
    assert [i["cumulative_percentage"] for i in items] == [50.0, 80.0, 90.0, 96.0, 100.0]
    assert [i["category"] for i in items] == ["A", "A", "B", "C", "C"]
    assert not any(i["no_history"] for i in items)
    assert {c: d["summary"][c]["products"] for c in "ABC"} == {"A": 2, "B": 1, "C": 2}
    assert [d["summary"][c]["percentage"] for c in "ABC"] == [80.0, 10.0, 10.0]


def test_abc_e2e_con_producto_sin_ventas_va_a_c_sin_historial(client, auth_headers, admin_a):
    """Valores 70, 30 y un producto sin ventas: acumulados 70 (A), 100 (C); el sin ventas: 0, C, no_history."""
    h = auth_headers(admin_a)
    for code, units in (("V1", 7), ("V2", 3)):
        sell(client, h, new_product(client, h, code, "10.00")["id"], units)
    new_product(client, h, "V3", "99.00")
    client.post(f"{A}/run", headers=h)
    d = latest(client, h)
    assert [i["code"] for i in d["items"]] == ["V1", "V2", "V3"]
    v1, v2, v3 = d["items"]
    assert (v1["category"], v1["cumulative_percentage"]) == ("A", 70.0)
    assert (v2["category"], v2["cumulative_percentage"]) == ("C", 100.0)  # su acumulado 100 > 95
    assert (v3["category"], v3["cumulative_percentage"], v3["no_history"], v3["consumption_value"]) == ("C", 0.0, True, 0.0)
    assert d["run"]["total_consumption_value"] == 100.0


def test_abc_tres_valores_iguales_acumulados_exactos(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    for code in ("E1", "E2", "E3"):
        sell(client, h, new_product(client, h, code, "1.00")["id"], 1)
    client.post(f"{A}/run", headers=h)
    items = latest(client, h)["items"]
    assert [i["code"] for i in items] == ["E1", "E2", "E3"]  # empate: por id
    assert [i["cumulative_percentage"] for i in items] == [33.3333, 66.6667, 100.0]
    assert [i["category"] for i in items] == ["A", "A", "C"]


def test_abc_usa_el_costo_unitario_vigente_al_ejecutar(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    a = new_product(client, h, "C1", "10.00")
    b = new_product(client, h, "C2", "10.00")
    sell(client, h, a["id"], 10)   # 100
    sell(client, h, b["id"], 5)    # 50
    client.post(f"{A}/run", headers=h)
    it = by_code(latest(client, h))
    assert (it["C1"]["consumption_value"], it["C2"]["consumption_value"]) == (100.0, 50.0)
    # cambia el costo de C2: la ventana se revalora con el costo actual (D-10/T10)
    assert client.put(f"/api/products/{b['id']}", json={"unit_cost": "40.00"}, headers=h).status_code == 200
    client.post(f"{A}/run", headers=h)
    d = latest(client, h)
    it = by_code(d)
    assert it["C2"]["unit_cost"] == 40.0 and it["C2"]["consumption_value"] == 200.0
    assert [i["code"] for i in d["items"]] == ["C2", "C1"]
    # la ejecución anterior conserva su valoración histórica
    runs = client.get(f"{A}/runs", headers=h).json()
    old = client.get(f"{A}/runs/{runs[1]['id']}", headers=h).json()
    assert by_code(old)["C2"]["consumption_value"] == 50.0


def test_abc_excluye_productos_inactivos_y_su_valor_del_total(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    a = new_product(client, h, "I1", "10.00")
    b = new_product(client, h, "I2", "10.00")
    sell(client, h, a["id"], 10)
    sell(client, h, b["id"], 90)
    assert client.delete(f"/api/products/{b['id']}", headers=h).status_code == 204
    client.post(f"{A}/run", headers=h)
    d = latest(client, h)
    assert [i["code"] for i in d["items"]] == ["I1"]
    assert d["run"]["total_consumption_value"] == 100.0
    # se reactiva y vuelve a clasificarse con su historial
    assert client.post(f"/api/products/{b['id']}/reactivate", headers=h).status_code == 200
    client.post(f"{A}/run", headers=h)
    d = latest(client, h)
    assert [i["code"] for i in d["items"]] == ["I2", "I1"]


def test_abc_cuenta_producto_con_ventas_solo_importadas(client, auth_headers, db, admin_a, company_a):
    h = auth_headers(admin_a)
    p = new_product(client, h, "IMP-1", "5.00")
    csv = "fecha,codigo,cantidad,precio_unitario,documento\n"
    d = today_lima() - timedelta(days=10)
    csv += f"{d.strftime('%d/%m/%Y')},IMP-1,8,,\n"
    r = client.post("/api/imports/sales", files={"file": ("v.csv", csv.encode(), "text/csv")}, headers=h)
    assert r.status_code == 201, r.text
    client.post(f"{A}/run", headers=h)
    it = by_code(latest(client, h))["IMP-1"]
    assert it["units_sold"] == 8 and it["consumption_value"] == 40.0 and it["no_history"] is False
    # revertir el lote deja el producto sin historial en la siguiente ejecución
    bid = client.get("/api/imports/sales", headers=h).json()[0]["id"]
    assert client.delete(f"/api/imports/sales/{bid}", headers=h).status_code == 200
    client.post(f"{A}/run", headers=h)
    assert by_code(latest(client, h))["IMP-1"]["no_history"] is True


def test_abc_ventana_borde_dia_364_dentro_365_fuera_via_api(client, auth_headers, db, admin_a, company_a):
    h = auth_headers(admin_a)
    p = new_product(client, h, "W1", "2.00")
    db_sale(db, company_a, p["id"], 3, days_ago=364)
    db_sale(db, company_a, p["id"], 7, days_ago=365)
    db_sale(db, company_a, p["id"], 11, days_ago=0)
    d = client.post(f"{A}/run", headers=h).json()
    assert by_code(d)["W1"]["units_sold"] == 14
    assert d["run"]["window_days"] == 365 and d["run"]["date_to"] == today_lima().isoformat()
    assert d["run"]["date_from"] == (today_lima() - timedelta(days=364)).isoformat()


def test_exactitud_d16_con_manual_en_algunos_productos(client, auth_headers, admin_a):
    """A(80)->manual A coincide; B(15)->manual A no; C(5)->manual B no; D sin ventas -> manual C coincide; E sin manual."""
    h = auth_headers(admin_a)
    spec = [("M1", 80, "A"), ("M2", 15, "A"), ("M3", 5, "B"), ("M4", 0, "C"), ("M5", 0, None)]
    for code, units, manual in spec:
        p = new_product(client, h, code, "1.00", manual_abc=manual) if manual else new_product(client, h, code, "1.00")
        if units:
            sell(client, h, p["id"], units)
    client.post(f"{A}/run", headers=h)
    d = latest(client, h)
    assert [i["category"] for i in d["items"]] == ["A", "B", "C", "C", "C"]
    # evaluados = 4 con manual; coinciden M1 y M4 -> 2/4 = 50 %
    assert d["accuracy"] == {"percentage": 50.0, "matched": 2, "evaluated": 4}
    it = by_code(d)
    assert [it[c]["matches"] for c in ("M1", "M2", "M3", "M4", "M5")] == [True, False, False, True, None]


def test_abc_category_de_productos_proviene_de_la_ultima_ejecucion(client, auth_headers, admin_a, manager_a):
    h = auth_headers(admin_a)
    a = new_product(client, h, "L1", "10.00")
    b = new_product(client, h, "L2", "10.00")
    sell(client, h, a["id"], 10)
    sell(client, h, b["id"], 1)
    client.post(f"{A}/run", headers=h)

    def cats(hh):
        return {p["code"]: p["abc_category"] for p in client.get("/api/products", headers=hh).json()}
    assert cats(h) == {"L1": "B", "L2": "C"}  # 100/110 -> acum 90.9 (B); 100 (C)
    sell(client, h, b["id"], 100)  # L2 pasa a dominar: 101 vs 10 unidades
    client.post(f"{A}/run", headers=h)
    assert cats(h) == {"L1": "C", "L2": "B"}  # 1010/1110 -> acum 90.99 (B); L1 acum 100 (C)
    d = latest(client, h)
    assert cats(h) == {i["code"]: i["category"] for i in d["items"]}
    assert cats(auth_headers(manager_a)) == cats(h)  # el encargado también ve la categoría


def test_ejecucion_programada_queda_registrada_como_scheduled_en_el_historial(client, auth_headers, db, admin_a, company_a):
    from services.scheduler import run_scheduled_abc
    h = auth_headers(admin_a)
    run_scheduled_abc(db)
    runs = client.get(f"{A}/runs", headers=h).json()
    assert len(runs) == 1 and runs[0]["trigger"] == "scheduled" and runs[0]["user_name"] is None
    assert latest(client, h)["run"]["trigger"] == "scheduled"


def test_latest_sin_ejecuciones_es_200_nulo_y_runs_vacio(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    r = client.get(f"{A}/latest", headers=h)
    assert r.status_code == 200 and r.json() is None
    assert client.get(f"{A}/runs", headers=h).json() == []


def test_historial_ordenado_de_la_mas_reciente_a_la_mas_antigua(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    ids = [client.post(f"{A}/run", headers=h).json()["run"]["id"] for _ in range(3)]
    assert [r["id"] for r in client.get(f"{A}/runs", headers=h).json()] == ids[::-1]


def test_run_manual_registra_el_usuario(client, auth_headers, admin_a):
    d = client.post(f"{A}/run", headers=auth_headers(admin_a)).json()
    assert d["run"]["user_name"] == "admin_a"


def test_superadmin_sin_empresa_y_sin_token_no_acceden_al_abc(client, auth_headers, superadmin):
    assert client.get(f"{A}/latest").status_code == 401
    assert client.post(f"{A}/run").status_code == 401
    assert client.get(f"{A}/latest", headers=auth_headers(superadmin)).status_code == 403


def test_exportacion_inyeccion_de_formulas_en_excel_defecto(client, auth_headers, admin_a):
    """Un nombre de producto que empieza con '=' no debe quedar como fórmula en el Excel."""
    h = auth_headers(admin_a)
    new_product(client, h, "F1", "1.00", name='=HYPERLINK("http://x.test","clic")')
    rid = client.post(f"{A}/run", headers=h).json()["run"]["id"]
    r = client.get(f"{A}/runs/{rid}/export", params={"format": "xlsx"}, headers=h)
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.content))["Detalle"]
    cell = ws.cell(row=2, column=3)
    assert cell.data_type != "f", f"DEFECTO: el nombre se exporta como fórmula: {cell.value!r}"


def test_exportacion_con_caracteres_de_control_en_nombre_no_da_500(client, auth_headers, db, admin_a, company_a):
    p = models.Product(company_id=company_a.id, code="K1", name="Nombre\x01raro", unit_cost="1.00",
                       sale_price="2.00", stock=1)
    db.add(p)
    db.commit()
    h = auth_headers(admin_a)
    rid = client.post(f"{A}/run", headers=h).json()["run"]["id"]
    for fmt in ("xlsx", "pdf"):
        r = client.get(f"{A}/runs/{rid}/export", params={"format": fmt}, headers=h)
        assert r.status_code == 200, f"{fmt}: {r.status_code}"


def test_exportacion_pdf_es_pdf_y_usa_la_ejecucion_pedida(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    rid = client.post(f"{A}/run", headers=h).json()["run"]["id"]
    r = client.get(f"{A}/runs/{rid}/export", params={"format": "pdf"}, headers=h)
    assert r.content[:5] == b"%PDF-" and f"clasificacion_abc_{rid}.pdf" in r.headers["content-disposition"]
    assert client.get(f"{A}/runs/99999/export", headers=h).status_code == 404


# ─── Proveedores ──────────────────────────────────────────────────────────────

S = "/api/suppliers"


@pytest.mark.parametrize("lead", [0, 366, -1, "abc", None, 1.5])
def test_proveedor_lead_time_invalido_422_en_creacion_y_edicion(client, auth_headers, admin_a, lead):
    h = auth_headers(admin_a)
    assert client.post(S, json={"name": "Prov", "lead_time_days": lead}, headers=h).status_code == 422
    sid = client.post(S, json={"name": "Ok", "lead_time_days": 5}, headers=h).json()["id"]
    if lead is not None:
        assert client.put(f"{S}/{sid}", json={"lead_time_days": lead}, headers=h).status_code == 422


def test_proveedor_nombre_solo_espacios_422_y_nombre_con_espacios_duplica_409(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    assert client.post(S, json={"name": "   ", "lead_time_days": 3}, headers=h).status_code == 422
    assert client.post(S, json={"name": "Textil SAC", "lead_time_days": 3}, headers=h).status_code == 201
    assert client.post(S, json={"name": "  TEXTIL sac ", "lead_time_days": 3}, headers=h).status_code == 409


@pytest.mark.parametrize("ruc", ["1234567890", "123456789012", "2012345678a", "abcdefghijk", "20 123456 7"])
def test_proveedor_ruc_invalido_422(client, auth_headers, admin_a, ruc):
    assert client.post(S, json={"name": "R", "ruc": ruc, "lead_time_days": 3},
                       headers=auth_headers(admin_a)).status_code == 422


def test_proveedor_ruc_vacio_se_guarda_como_nulo_y_email_invalido_422(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    r = client.post(S, json={"name": "R", "ruc": "", "lead_time_days": 3}, headers=h)
    assert r.status_code == 201 and r.json()["ruc"] is None
    assert client.post(S, json={"name": "R2", "email": "no-es-correo", "lead_time_days": 3}, headers=h).status_code == 422


def test_proveedor_otra_empresa_get_put_delete_404(client, auth_headers, admin_a, admin_b):
    hb = auth_headers(admin_b)
    sid = client.post(S, json={"name": "De B", "lead_time_days": 3}, headers=hb).json()["id"]
    ha = auth_headers(admin_a)
    assert client.get(f"{S}/{sid}", headers=ha).status_code == 404
    assert client.put(f"{S}/{sid}", json={"lead_time_days": 9}, headers=ha).status_code == 404
    assert client.delete(f"{S}/{sid}", headers=ha).status_code == 404
    assert client.get(S, headers=ha).json() == []


def test_proveedor_desactivado_se_puede_reactivar_y_reasignar(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    sid = client.post(S, json={"name": "Prov", "lead_time_days": 7}, headers=h).json()["id"]
    client.put(f"{S}/{sid}", json={"is_active": False}, headers=h)
    r = client.post("/api/products", json={"code": "S1", "name": "S1", "supplier_id": sid}, headers=h)
    assert r.status_code == 400
    client.put(f"{S}/{sid}", json={"is_active": True}, headers=h)
    r = client.post("/api/products", json={"code": "S1", "name": "S1", "supplier_id": sid}, headers=h)
    assert r.status_code == 201
    assert (r.json()["supplier_name"], r.json()["supplier_lead_time_days"]) == ("Prov", 7)


def test_producto_con_proveedor_que_luego_se_desactiva_sigue_mostrandolo(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    sid = client.post(S, json={"name": "Prov", "lead_time_days": 7}, headers=h).json()["id"]
    pid = client.post("/api/products", json={"code": "S2", "name": "S2", "supplier_id": sid}, headers=h).json()["id"]
    client.delete(f"{S}/{sid}", headers=h)  # desactiva (referenciado)
    p = [x for x in client.get("/api/products", headers=h).json() if x["id"] == pid][0]
    assert p["supplier_name"] == "Prov"
    # editar otro campo del producto no debe fallar por el proveedor inactivo
    assert client.put(f"/api/products/{pid}", json={"name": "Nuevo nombre"}, headers=h).status_code == 200
    # quitar el proveedor
    r = client.put(f"/api/products/{pid}", json={"supplier_id": None}, headers=h)
    assert r.status_code == 200 and r.json()["supplier_id"] is None


def test_producto_edicion_proveedor_de_otra_empresa_o_inexistente_400(client, auth_headers, admin_a, admin_b):
    hb = auth_headers(admin_b)
    sb = client.post(S, json={"name": "De B", "lead_time_days": 3}, headers=hb).json()["id"]
    ha = auth_headers(admin_a)
    pid = client.post("/api/products", json={"code": "Z1", "name": "Z1"}, headers=ha).json()["id"]
    assert client.put(f"/api/products/{pid}", json={"supplier_id": sb}, headers=ha).status_code == 400
    assert client.put(f"/api/products/{pid}", json={"supplier_id": 99999}, headers=ha).status_code == 400


def test_encargado_no_escribe_proveedores_ni_borra(client, auth_headers, admin_a, manager_a):
    ha, hm = auth_headers(admin_a), auth_headers(manager_a)
    sid = client.post(S, json={"name": "P", "lead_time_days": 3}, headers=ha).json()["id"]
    assert client.get(f"{S}/{sid}", headers=hm).status_code == 200
    for method, url, body in (("post", S, {"name": "N", "lead_time_days": 3}),
                              ("put", f"{S}/{sid}", {"lead_time_days": 4}), ("delete", f"{S}/{sid}", None)):
        kw = {"json": body} if body else {}
        assert getattr(client, method)(url, headers=hm, **kw).status_code == 403


# ─── Reactivación de productos ────────────────────────────────────────────────

def test_reactivacion_y_listado_de_eliminados_permisos(client, auth_headers, admin_a, manager_a, cashier_a):
    ha = auth_headers(admin_a)
    pid = client.post("/api/products", json={"code": "D1", "name": "D1"}, headers=ha).json()["id"]
    client.delete(f"/api/products/{pid}", headers=ha)
    assert client.get("/api/products", headers=ha).json() == []
    inactive = client.get("/api/products", params={"include_inactive": "true"}, headers=ha).json()
    assert [(p["id"], p["is_active"]) for p in inactive] == [(pid, False)]
    assert client.get("/api/products", params={"include_inactive": "true"},
                      headers=auth_headers(manager_a)).status_code == 403
    assert client.post(f"/api/products/{pid}/reactivate", headers=auth_headers(cashier_a)).status_code == 403
    assert client.post(f"/api/products/{pid}/reactivate", headers=auth_headers(manager_a)).status_code == 200
    assert client.post(f"/api/products/{pid}/reactivate", headers=ha).status_code == 409


def test_reactivar_producto_cuyo_codigo_fue_reutilizado(client, auth_headers, admin_a):
    """Si un producto eliminado y uno nuevo comparten código, la reactivación no debe producir un 500."""
    ha = auth_headers(admin_a)
    pid = client.post("/api/products", json={"code": "DUP", "name": "viejo"}, headers=ha).json()["id"]
    client.delete(f"/api/products/{pid}", headers=ha)
    r = client.post("/api/products", json={"code": "DUP", "name": "nuevo"}, headers=ha)
    r2 = client.post(f"/api/products/{pid}/reactivate", headers=ha)
    assert r.status_code in (201, 409)
    assert r2.status_code < 500


# ─── Kardex ───────────────────────────────────────────────────────────────────

def K(pid):
    return f"/api/inventory/kardex/{pid}"


def _mv(client, h, pid, mtype, qty, **kw):
    r = client.post("/api/inventory/movements", json={"product_id": pid, "movement_type": mtype, "quantity": qty, **kw},
                    headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _at(db, mid, y, m, d, hh=12):
    mov = db.get(models.InventoryMovement, mid)
    mov.created_at = LIMA.localize(datetime(y, m, d, hh)).astimezone(pytz.utc)
    db.commit()


@pytest.fixture
def kstory(client, auth_headers, db, manager_a, product_a):
    """Stock inicial 10. +5 el 10/01 (15); -3 el 20/01 (12); ajuste a 20 el 05/02."""
    h = auth_headers(manager_a)
    ids = [_mv(client, h, product_a.id, "in", 5, reason_code="compra"),
           _mv(client, h, product_a.id, "out", 3, reason_code="merma"),
           _mv(client, h, product_a.id, "adjustment", 20)]
    for mid, (m, d) in zip(ids, [(1, 10), (1, 20), (2, 5)]):
        _at(db, mid, 2026, m, d)
    return product_a, h


def test_kardex_saldo_corrido_por_fila_es_continuo(client, kstory):
    p, h = kstory
    k = client.get(K(p.id), headers=h).json()
    assert k["saldo_inicial"] == 10
    bal = k["saldo_inicial"]
    for row in k["rows"]:
        bal = bal + row["entrada"] - row["salida"]
        assert row["saldo"] == bal
    assert [(r["entrada"], r["salida"], r["saldo"]) for r in k["rows"]] == [(5, 0, 15), (0, 3, 12), (8, 0, 20)]
    assert k["saldo_final"] == 20 == bal


def test_kardex_solo_date_to_antes_del_primer_movimiento_defecto(client, kstory):
    """DEFECTO: con solo date_to anterior al primer movimiento, el saldo inicial debe ser el previous_stock (10) y no el stock actual."""
    p, h = kstory
    k = client.get(K(p.id), params={"date_to": "2026-01-05"}, headers=h).json()
    assert k["rows"] == []
    assert k["saldo_inicial"] == 10 and k["saldo_final"] == 10


def test_kardex_un_solo_dia_y_limites_de_lima(client, kstory):
    p, h = kstory
    k = client.get(K(p.id), params={"date_from": "2026-01-20", "date_to": "2026-01-20"}, headers=h).json()
    assert [r["salida"] for r in k["rows"]] == [3] and k["saldo_inicial"] == 15 and k["saldo_final"] == 12


def test_kardex_solo_date_from_posterior_a_todo(client, kstory):
    p, h = kstory
    k = client.get(K(p.id), params={"date_from": "2026-03-01"}, headers=h).json()
    assert k["rows"] == [] and k["saldo_inicial"] == 20 and k["saldo_final"] == 20


def test_kardex_movimiento_a_las_23_30_lima_pertenece_a_su_dia_lima(client, auth_headers, db, manager_a, product_a):
    h = auth_headers(manager_a)
    mid = _mv(client, h, product_a.id, "in", 1)
    _at(db, mid, 2026, 3, 1, hh=23)  # 04:00 UTC del 02/03, pero 01/03 en Lima
    k1 = client.get(K(product_a.id), params={"date_from": "2026-03-01", "date_to": "2026-03-01"}, headers=h).json()
    k2 = client.get(K(product_a.id), params={"date_from": "2026-03-02", "date_to": "2026-03-02"}, headers=h).json()
    assert len(k1["rows"]) == 1 and k2["rows"] == []


def test_kardex_venta_pos_muestra_referencia_de_venta(client, auth_headers, admin_a, manager_a, product_a):
    sale = client.post("/api/sales", json={"items": [{"product_id": product_a.id, "quantity": 2}]},
                       headers=auth_headers(admin_a)).json()
    k = client.get(K(product_a.id), headers=auth_headers(manager_a)).json()
    assert k["rows"][-1]["document"] == f"Venta #{sale['id']}" and k["rows"][-1]["salida"] == 2
    assert k["saldo_final"] == 8


def test_kardex_producto_inexistente_404_y_rango_vacio_formato_invalido_422(client, auth_headers, manager_a, product_a):
    h = auth_headers(manager_a)
    assert client.get(K(999999), headers=h).status_code == 404
    assert client.get(K(product_a.id), params={"date_from": "31/01/2026"}, headers=h).status_code == 422


# ─── Script de datos de demostración ─────────────────────────────────────────

def test_seed_demo_empresa_con_demo_admin_pero_sin_productos_demo(db, company_a):
    """Sin los 4 productos demo no debe quedar un lote «completed» con datos inexistentes ni un error 500."""
    from fastapi import HTTPException
    from scripts import seed_demo_sales as seed
    db.add(models.User(username="demo_admin", email="d@x.com", hashed_password="x",
                       role=models.UserRole.company_admin, company_id=company_a.id))
    db.commit()
    try:
        seed.seed(db)
    except HTTPException as e:
        assert e.status_code < 500
    assert db.query(models.Sale).count() == 0


def test_seed_demo_solo_toca_la_empresa_del_demo_admin(db, company_a, company_b):
    from scripts import seed_demo_sales as seed
    db.add(models.User(username="demo_admin", email="d@x.com", hashed_password="x",
                       role=models.UserRole.company_admin, company_id=company_a.id))
    for c in (company_a, company_b):
        for code in ("BRA-001", "FAJ-001", "TRU-001", "MED-001"):
            db.add(models.Product(company_id=c.id, code=code, name=code, unit_cost="5.00", sale_price="9.00", stock=5))
    db.commit()
    seed.seed(db)
    assert db.query(models.Sale).filter(models.Sale.company_id == company_b.id).count() == 0
    assert db.query(models.SalesImport).one().filename == "DATOS_DE_PRUEBA_demo.csv"
