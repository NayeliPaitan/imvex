"""Sprint 3 - HU-010: kardex por producto."""
from datetime import datetime

import pytest
import pytz

import models

LIMA = pytz.timezone("America/Lima")
M = "/api/inventory/movements"


def K(pid):
    return f"/api/inventory/kardex/{pid}"


def mv(client, h, pid, mtype, qty, reason_code=None, note=None):
    body = {"product_id": pid, "movement_type": mtype, "quantity": qty}
    if reason_code:
        body["reason_code"] = reason_code
    if note:
        body["reason"] = note
    r = client.post(M, json=body, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def set_time(db, movement_id, y, m, d, hh=12, mm=0):
    """Fija el instante del movimiento en hora de Lima."""
    mov = db.get(models.InventoryMovement, movement_id)
    mov.created_at = LIMA.localize(datetime(y, m, d, hh, mm)).astimezone(pytz.utc)
    db.commit()


@pytest.fixture
def story(client, auth_headers, db, manager_a, product_a):
    """Stock inicial 10; +5 (compra) el 10/01; -3 (merma) el 20/01; ajuste a 20 el 05/02; -4 venta el 06/02."""
    h = auth_headers(manager_a)
    ids = [
        mv(client, h, product_a.id, "in", 5, "compra", "Guía 001"),
        mv(client, h, product_a.id, "out", 3, "merma"),
        mv(client, h, product_a.id, "adjustment", 20, note="Conteo físico"),
        mv(client, h, product_a.id, "out", 4, "venta"),
    ]
    for mid, (d, mth) in zip(ids, [(10, 1), (20, 1), (5, 2), (6, 2)]):
        set_time(db, mid, 2026, mth, d)
    return product_a, ids, h


def test_kardex_completo_filas_y_saldos(client, story):
    p, ids, h = story
    r = client.get(K(p.id), headers=h)
    assert r.status_code == 200
    b = r.json()
    assert b["product"]["id"] == p.id and b["product"]["name"] == "Prod A"
    assert b["saldo_inicial"] == 10
    assert [(x["entrada"], x["salida"], x["saldo"]) for x in b["rows"]] == [(5, 0, 15), (0, 3, 12), (8, 0, 20), (0, 4, 16)]
    assert [x["reason_code"] for x in b["rows"]] == ["compra", "merma", "ajuste_conteo", "venta"]
    assert b["rows"][0]["note"] == "Guía 001" and b["rows"][0]["user_name"] == "manager_a"
    assert b["saldo_final"] == 16 and b["total_entradas"] == 13 and b["total_salidas"] == 7


def test_saldo_inicial_mas_entradas_menos_salidas_es_saldo_final(client, story):
    p, ids, h = story
    for params in ({}, {"date_from": "2026-01-15"}, {"date_to": "2026-02-05"}, {"date_from": "2026-01-20", "date_to": "2026-02-05"}):
        b = client.get(K(p.id), params=params, headers=h).json()
        assert b["saldo_inicial"] + b["total_entradas"] - b["total_salidas"] == b["saldo_final"], params
        # además, el saldo de cada fila encadena con la anterior
        bal = b["saldo_inicial"]
        for row in b["rows"]:
            bal = bal + row["entrada"] - row["salida"]
            assert row["saldo"] == bal


def test_filas_en_orden_cronologico_ascendente(client, story):
    p, ids, h = story
    dates = [x["date"] for x in client.get(K(p.id), headers=h).json()["rows"]]
    assert dates == sorted(dates)


def test_ajuste_aparece_con_el_saldo_que_fija(client, story):
    p, ids, h = story
    row = [x for x in client.get(K(p.id), headers=h).json()["rows"] if x["movement_type"] == "adjustment"][0]
    assert row["saldo"] == 20 and row["entrada"] == 8 and row["salida"] == 0 and row["note"] == "Conteo físico"


def test_ajuste_a_la_baja_es_salida(client, auth_headers, manager_a, product_a):
    h = auth_headers(manager_a)
    mv(client, h, product_a.id, "adjustment", 4)
    row = client.get(K(product_a.id), headers=h).json()["rows"][0]
    assert (row["entrada"], row["salida"], row["saldo"]) == (0, 6, 4)


def test_venta_muestra_documento_con_id_de_venta(client, story):
    p, ids, h = story
    row = [x for x in client.get(K(p.id), headers=h).json()["rows"] if x["reason_code"] == "venta"][0]
    assert row["reference_id"] is not None and row["document"] == f"Venta #{row['reference_id']}"


def test_rango_saldo_inicial_es_previous_stock_del_primer_movimiento(client, story):
    p, ids, h = story
    b = client.get(K(p.id), params={"date_from": "2026-01-15", "date_to": "2026-01-31"}, headers=h).json()
    assert b["saldo_inicial"] == 15  # previous_stock del movimiento del 20/01
    assert [x["saldo"] for x in b["rows"]] == [12] and b["saldo_final"] == 12
    assert b["date_from"] == "2026-01-15"


def test_rango_sin_movimientos_usa_el_saldo_del_ultimo_movimiento_anterior(client, story):
    p, ids, h = story
    b = client.get(K(p.id), params={"date_from": "2026-01-25", "date_to": "2026-02-01"}, headers=h).json()
    assert b["rows"] == []
    assert b["saldo_inicial"] == 12 and b["saldo_final"] == 12  # new_stock del movimiento del 20/01


def test_rango_antes_del_primer_movimiento(client, story):
    p, ids, h = story
    b = client.get(K(p.id), params={"date_from": "2025-12-01", "date_to": "2025-12-31"}, headers=h).json()
    assert b["rows"] == [] and b["saldo_inicial"] == 10 and b["saldo_final"] == 10


def test_producto_sin_movimientos_usa_stock_actual(client, auth_headers, manager_a, product_a):
    b = client.get(K(product_a.id), headers=auth_headers(manager_a)).json()
    assert b["rows"] == [] and b["saldo_inicial"] == 10 and b["saldo_final"] == 10
    assert b["total_entradas"] == 0 and b["total_salidas"] == 0


def test_rango_de_fechas_en_hora_de_lima(client, auth_headers, db, manager_a, product_a):
    h = auth_headers(manager_a)
    tarde = mv(client, h, product_a.id, "in", 1)   # 20/01 23:30 Lima = 21/01 04:30 UTC
    madrugada = mv(client, h, product_a.id, "in", 2)  # 21/01 00:30 Lima = 21/01 05:30 UTC
    set_time(db, tarde, 2026, 1, 20, 23, 30)
    set_time(db, madrugada, 2026, 1, 21, 0, 30)
    dia20 = client.get(K(product_a.id), params={"date_from": "2026-01-20", "date_to": "2026-01-20"}, headers=h).json()
    assert [x["entrada"] for x in dia20["rows"]] == [1]
    dia21 = client.get(K(product_a.id), params={"date_from": "2026-01-21", "date_to": "2026-01-21"}, headers=h).json()
    assert [x["entrada"] for x in dia21["rows"]] == [2]
    assert dia21["saldo_inicial"] == 11  # saldo tras el movimiento de la noche del 20


def test_rango_invalido_400(client, auth_headers, manager_a, product_a):
    r = client.get(K(product_a.id), params={"date_from": "2026-02-01", "date_to": "2026-01-01"}, headers=auth_headers(manager_a))
    assert r.status_code == 400


def test_producto_de_otra_empresa_404(client, auth_headers, admin_a, admin_b, company_b, make_product):
    pb = make_product(company_b, "De B")
    assert client.get(K(pb.id), headers=auth_headers(admin_a)).status_code == 404
    assert client.get(K(99999), headers=auth_headers(admin_a)).status_code == 404


def test_roles_del_kardex(client, auth_headers, admin_a, manager_a, cashier_a, product_a):
    assert client.get(K(product_a.id), headers=auth_headers(admin_a)).status_code == 200
    assert client.get(K(product_a.id), headers=auth_headers(manager_a)).status_code == 200
    assert client.get(K(product_a.id), headers=auth_headers(cashier_a)).status_code == 403
    assert client.get(K(product_a.id)).status_code == 401


def test_kardex_de_producto_eliminado_se_puede_consultar(client, auth_headers, admin_a, product_a):
    h = auth_headers(admin_a)
    mv(client, h, product_a.id, "in", 2)
    client.delete(f"/api/products/{product_a.id}", headers=h)
    b = client.get(K(product_a.id), headers=h).json()
    assert b["product"]["is_active"] is False and len(b["rows"]) == 1


def test_movimientos_de_venta_pos_aparecen_en_el_kardex(client, auth_headers, admin_a, product_a):
    h = auth_headers(admin_a)
    r = client.post("/api/sales", json={"items": [{"product_id": product_a.id, "quantity": 2}]}, headers=h)
    assert r.status_code == 201
    b = client.get(K(product_a.id), headers=h).json()
    assert (b["saldo_inicial"], b["saldo_final"], b["total_salidas"]) == (10, 8, 2)
    assert b["rows"][0]["document"] == f"Venta #{r.json()['id']}"
