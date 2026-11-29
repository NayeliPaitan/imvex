"""QA Sprint 6: huecos de cobertura de HU-003 (recuperacion de contrasena), HU-020 (indicadores) y HU-021 (reportes).

Los valores esperados se calcularon a mano (ver el comentario de cada prueba). Casos: limites de mes y de dia en hora
de Lima (cambio de ano, medianoche), eliminacion de la enumeracion de cuentas, evasion del limite de solicitudes,
tokens, concurrencia, inyeccion de formulas y robustez del PDF.
"""
import io
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

import models
from auth import get_password_hash
from main import app
from services import indicators, password_reset
from timeutils import lima_day_bounds, lima_month_bounds, today_lima

IND = "/api/dashboard/indicators"
HIST = "/api/dashboard/indicators/history"
FORGOT = "/api/auth/forgot-password"
RESET = "/api/auth/reset-password"
GENERIC = "Si la cuenta existe, se enviaron instrucciones al correo registrado"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
REPORTS = ["inventory", "reorder", "dead-stock", "indicators", "movements"]


@pytest.fixture(autouse=True)
def _no_smtp(monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.setenv("FRONTEND_URL", "http://front.test")


# ─── Utilidades ───────────────────────────────────────────────────────────────

def add_move(db, company, product, mtype, qty, prev, new, when):
    db.add(models.InventoryMovement(company_id=company.id, product_id=product.id, movement_type=mtype, quantity=qty,
                                    previous_stock=prev, new_stock=new, created_at=when))
    db.commit()


def add_sale(db, company, items, when, source="pos", status="completed"):
    """`items`: lista de (producto, cantidad)."""
    sale = models.Sale(company_id=company.id, sale_date=when, total_amount=0, status=status, source=source)
    db.add(sale)
    db.flush()
    for product, qty in items:
        db.add(models.SaleItem(sale_id=sale.id, product_id=product.id, quantity=qty, unit_price=1, subtotal=qty))
    db.commit()


def ind(client, headers, month):
    r = client.get(IND, params={"month": month}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["indicators"]


def dl(client, headers, report, fmt="xlsx", **params):
    return client.get(f"/api/reports/{report}", params={"format": fmt, **params}, headers=headers)


def wb_of(resp):
    return load_workbook(io.BytesIO(resp.content))


def make_user(db, username, company, role=models.UserRole.company_admin, email=None, active=True):
    u = models.User(username=username, email=email or f"{username}@test.com", full_name=username,
                    hashed_password=get_password_hash("pass1234"), role=role, company_id=company.id,
                    is_active=active)
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def request_token(client, caplog, identifier):
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="imvex.auth"):
        r = client.post(FORGOT, json={"identifier": identifier})
    assert r.status_code == 200
    m = re.search(r"http://front\.test/reset-password\?token=([A-Za-z0-9_\-]+)", caplog.text)
    return m.group(1) if m else None


def tokens(db, user):
    db.expire_all()
    return db.query(models.PasswordResetToken).filter_by(user_id=user.id).order_by(models.PasswordResetToken.id).all()


def login(client, username, password):
    return client.post("/api/auth/login", json={"username": username, "password": password})


# ═══ HU-020: indicadores, limites de mes y de hora de Lima ═══════════════════

def test_limites_de_mes_lima_con_cambio_de_ano():
    """Lima es UTC-5 sin horario de verano. Diciembre 2025 = [2025-12-01 05:00 UTC, 2026-01-01 05:00 UTC)."""
    s, e = lima_month_bounds(date(2025, 12, 1))
    assert s == datetime(2025, 12, 1, 5, 0, tzinfo=timezone.utc)
    assert e == datetime(2026, 1, 1, 5, 0, tzinfo=timezone.utc)
    s, e = lima_month_bounds(date(2026, 11, 17))  # cualquier dia del mes da el mismo rango
    assert s == datetime(2026, 11, 1, 5, 0, tzinfo=timezone.utc)
    assert e == datetime(2026, 12, 1, 5, 0, tzinfo=timezone.utc)


def test_rotacion_en_diciembre_con_movimientos_exactamente_en_los_limites(client, db, company_a, admin_a, auth_headers,
                                                                          make_product):
    """Mes 2025-12. Producto costo 10, stock actual 5.
    M1 a las 00:00:00 Lima del 01/12 (entrada 0->8, +8) y M2 a las 00:00:00 Lima del 01/01 (salida 8->5, -3).
    Un movimiento en el instante de inicio pertenece al mes (no a su stock inicial); uno en el instante de fin no.
      inicio = 5 - (M1 + M2 = +5) = 0            -> valor 0
      final  = 5 - (M2 = -3)      = 8            -> valor 80
      promedio = (0 + 80) / 2 = 40
    Ventas completadas: 01/12 00:00 Lima x1, 15/12 x4 => cuentan; 01/01 00:00 Lima x100 y 30/11 23:59:59 Lima x7
    => no cuentan. Costo de ventas = (1 + 4) x 10 = 50. Rotacion = 50 / 40 = 1.25."""
    start, end = lima_month_bounds(date(2025, 12, 1))
    p = make_product(company_a, "P", stock=5, code="P")
    add_move(db, company_a, p, "in", 8, 0, 8, start)
    add_move(db, company_a, p, "out", 3, 8, 5, end)
    add_sale(db, company_a, [(p, 1)], start)
    add_sale(db, company_a, [(p, 4)], start + timedelta(days=14, hours=12))
    add_sale(db, company_a, [(p, 100)], end)
    add_sale(db, company_a, [(p, 7)], start - timedelta(seconds=1))
    rot = ind(client, auth_headers(admin_a), "2025-12")["rotation"]
    assert rot["opening_value"] == 0.0 and rot["closing_value"] == 80.0
    assert rot["numerator"] == 50.0 and rot["denominator"] == 40.0 and rot["value"] == 1.25
    # Enero 2026 (mes siguiente): la venta de 100 si cuenta (cogs 1000) y la reconstruccion usa M2 como evento de enero
    #   inicio enero = 5 - (-3) = 8 -> 80; final enero = 5 (no hay movimientos posteriores) -> 50; promedio 65
    jan = ind(client, auth_headers(admin_a), "2026-01")["rotation"]
    assert jan["opening_value"] == 80.0 and jan["closing_value"] == 50.0
    assert jan["numerator"] == 1000.0 and jan["denominator"] == 65.0 and jan["value"] == round(1000 / 65, 2)


def test_quiebres_en_los_limites_de_mes_y_de_medianoche_de_lima(client, db, company_a, admin_a, auth_headers,
                                                                make_product):
    """Mes 2025-12. Eventos (previo > 0 y nuevo = 0): 01/12 00:00:00 Lima (cuenta), 31/12 23:59:59 Lima (cuenta),
    15/12 (cuenta) = 3. No cuentan: 30/11 23:59:59 Lima, 01/01 00:00:00 Lima, previo NULL -> 0.
    Pedidos: pos 01/12 00:00, inventory 31/12 23:59 (Lima), pos 10/12, pos 20/12 = 4; no cuentan pos 01/01 00:00 Lima
    ni pos 30/11 23:59 Lima. Quiebres = 3 / 4 x 100 = 75.00."""
    start, end = lima_month_bounds(date(2025, 12, 1))
    p = make_product(company_a, "P", stock=0)
    for when in (start, end - timedelta(seconds=1), start + timedelta(days=14)):
        add_move(db, company_a, p, "out", 5, 5, 0, when)
    for when in (start - timedelta(seconds=1), end):
        add_move(db, company_a, p, "out", 5, 5, 0, when)
    add_move(db, company_a, p, "adjustment", 0, None, 0, start + timedelta(days=3))
    add_sale(db, company_a, [(p, 1)], start, source="pos")
    add_sale(db, company_a, [(p, 1)], end - timedelta(minutes=1), source="inventory")
    add_sale(db, company_a, [(p, 1)], start + timedelta(days=9), source="pos")
    add_sale(db, company_a, [(p, 1)], start + timedelta(days=19), source="pos")
    add_sale(db, company_a, [(p, 1)], end, source="pos")
    add_sale(db, company_a, [(p, 1)], start - timedelta(minutes=1), source="pos")
    q = ind(client, auth_headers(admin_a), "2025-12")["stockouts"]
    assert q["numerator"] == 3 and q["denominator"] == 4 and q["value"] == 75.0


def test_quiebres_una_venta_con_varias_lineas_es_un_solo_pedido_y_redondeo(client, db, company_a, admin_a,
                                                                          auth_headers, make_product):
    """3 pedidos (uno con 2 lineas), 1 evento => 1/3 x 100 = 33.33."""
    start, _ = lima_month_bounds(date(2025, 6, 1))
    p1, p2 = make_product(company_a, "P1", stock=0), make_product(company_a, "P2", stock=0)
    add_move(db, company_a, p1, "out", 1, 1, 0, start + timedelta(days=1))
    add_sale(db, company_a, [(p1, 1), (p2, 1)], start + timedelta(days=1))
    add_sale(db, company_a, [(p1, 1)], start + timedelta(days=2))
    add_sale(db, company_a, [(p2, 1)], start + timedelta(days=3))
    q = ind(client, auth_headers(admin_a), "2025-06")["stockouts"]
    assert q["denominator"] == 3 and q["numerator"] == 1 and q["value"] == 33.33


def test_rotacion_y_quiebres_aislados_entre_empresas(client, db, company_a, company_b, admin_a, admin_b, auth_headers,
                                                     make_product):
    """Todos los datos son de la empresa B: la empresa A debe ver rotacion y quiebres nulos."""
    start, _ = lima_month_bounds(date(2025, 6, 1))
    pb = make_product(company_b, "PB", stock=0)
    add_move(db, company_b, pb, "out", 5, 5, 0, start + timedelta(days=2))
    add_sale(db, company_b, [(pb, 3)], start + timedelta(days=2))
    a = ind(client, auth_headers(admin_a), "2025-06")
    assert a["stockouts"]["value"] is None and a["stockouts"]["numerator"] == 0
    assert a["rotation"]["value"] is None and a["rotation"]["numerator"] == 0.0
    b = ind(client, auth_headers(admin_b), "2025-06")
    assert b["stockouts"]["numerator"] == 1 and b["stockouts"]["denominator"] == 1


def test_movimientos_con_previo_o_nuevo_nulos_no_distorsionan_la_reconstruccion(client, db, company_a, admin_a,
                                                                               auth_headers, make_product):
    """Costo 10, stock actual 7. Movimientos de 2025-06: A(prev NULL, new 4) = +4; B(prev 3, new NULL) = 0;
    C(NULL, NULL) = 0. Inicio = 7 - 4 = 3 -> 30; final = 7 (nada despues) -> 70; promedio 50."""
    start, _ = lima_month_bounds(date(2025, 6, 1))
    p = make_product(company_a, "P", stock=7)
    add_move(db, company_a, p, "in", 4, None, 4, start + timedelta(days=1))
    add_move(db, company_a, p, "adjustment", 0, 3, None, start + timedelta(days=2))
    add_move(db, company_a, p, "adjustment", 0, None, None, start + timedelta(days=3))
    rot = ind(client, auth_headers(admin_a), "2025-06")["rotation"]
    assert rot["opening_value"] == 30.0 and rot["closing_value"] == 70.0 and rot["denominator"] == 50.0


def test_parse_month_casos_limite():
    today = date(2026, 12, 15)
    assert indicators.parse_month("2026-12", today) == date(2026, 12, 1)  # mes en curso (diciembre)
    assert indicators.parse_month("2026-01", today) == date(2026, 1, 1)
    assert indicators.parse_month(None, today) == date(2026, 12, 1)
    for bad in ("2027-01", "2026-00", "2026-13", "26-11", "2026-1", "2026-11-01", "", "abcd-ef", "2026/11",
                "+2026-11", "2026-11\n2026-12", "0000-01", "9999-12"):
        with pytest.raises(ValueError):
            indicators.parse_month(bad, today)


@pytest.mark.parametrize("value", ["2026-00", "2026-13", "26-11", "2026-1", "2026-11-01", "", "abcd-ef", "9999-12",
                                   "0000-01", "2999-01"])
def test_endpoint_rechaza_meses_invalidos_con_422_y_nunca_500(client, company_a, admin_a, auth_headers, value):
    for url in (IND,):
        assert client.get(url, params={"month": value}, headers=auth_headers(admin_a)).status_code == 422


@pytest.mark.parametrize("month", ["0001-01", "0001-12", "0002-01"])
def test_endpoint_mes_muy_antiguo_no_devuelve_500(client, company_a, admin_a, auth_headers, month):
    """DEFECTO (bajo): el ano 0001 desborda pytz.localize en lima_month_bounds -> OverflowError -> HTTP 500.
    Se espera 200 o 422, nunca 500."""
    r = client.get(IND, params={"month": month}, headers=auth_headers(admin_a))
    assert r.status_code in (200, 422), r.status_code
    r = client.get("/api/reports/indicators", params={"month": month}, headers=auth_headers(admin_a))
    assert r.status_code in (200, 422), r.status_code


def test_historial_cruza_el_cambio_de_ano_y_el_mes_en_curso_es_el_ultimo(db, company_a, monkeypatch):
    """Hoy = 15/01/2026. Los 3 ultimos meses: 2025-11, 2025-12, 2026-01 (el ultimo, en curso, 'hasta hoy');
    12 meses: 2025-02 ... 2026-01."""
    monkeypatch.setattr(indicators, "today_lima", lambda: date(2026, 1, 15))
    h = indicators.history(db, company_a.id, 3)
    assert [x["month"] for x in h] == ["2025-11", "2025-12", "2026-01"]
    assert [x["period"]["is_current"] for x in h] == [False, False, True]
    assert h[0]["period"] == {"from": "2025-11-01", "to": "2025-11-30", "is_current": False}
    assert h[1]["period"]["to"] == "2025-12-31"
    assert h[2]["period"]["to"] == "2026-01-15"
    h12 = indicators.history(db, company_a.id, 12)
    assert h12[0]["month"] == "2025-02" and h12[-1]["month"] == "2026-01" and len(h12) == 12
    assert h12[0]["period"]["to"] == "2025-02-28"


@pytest.mark.parametrize("months", [0, 13, -1, "abc"])
def test_historial_valida_el_numero_de_meses(client, company_a, admin_a, auth_headers, months):
    assert client.get(HIST, params={"months": months}, headers=auth_headers(admin_a)).status_code == 422


def test_historial_por_defecto_son_6_meses_y_roles(client, company_a, admin_a, manager_a, auth_headers):
    r = client.get(HIST, headers=auth_headers(admin_a))
    assert r.status_code == 200 and len(r.json()) == 6
    assert r.json()[-1]["period"]["is_current"] is True
    assert client.get(HIST, headers=auth_headers(manager_a)).status_code == 403


def test_dashboard_y_reportes_exigen_autenticacion(client):
    assert client.get(IND).status_code == 401
    assert client.get(HIST).status_code == 401
    assert client.get("/api/reports/inventory").status_code == 401


# ═══ HU-003: recuperacion de contrasena ══════════════════════════════════════

def test_respuestas_identicas_en_todos_los_casos(client, db, caplog, company_a, admin_a, manager_a):
    """Cuenta valida, inexistente, inactiva, sin correo util y bloqueada por limite: mismo estado, cuerpo y cabeceras
    (salvo la fecha), asi no se revela la existencia de la cuenta."""
    make_user(db, "inactivo", company_a, active=False)
    make_user(db, "sinmail", company_a, email="   ")
    for _ in range(3):  # agota el limite de manager_a
        request_token(client, caplog, "manager_a")
    cases = ["admin_a", "no_existe_xyz", "inactivo", "sinmail", "manager_a", "ADMIN_A@TEST.COM", "x@y.z"]
    seen = []
    for ident in cases:
        r = client.post(FORGOT, json={"identifier": ident})
        hdrs = {k: v for k, v in r.headers.items() if k.lower() not in ("date", "server")}
        seen.append((r.status_code, r.content, hdrs))
    assert all(s == seen[0] for s in seen)
    assert seen[0][0] == 200 and GENERIC.encode() in seen[0][1]


def test_el_limite_se_aplica_por_usuario_aunque_cambie_el_identificador(client, db, caplog, admin_a):
    """Usuario, correo, correo en mayusculas y con espacios son la misma cuenta: la 4.a solicitud no crea token."""
    for ident in ("admin_a", "admin_a@test.com", "ADMIN_A@TEST.COM"):
        assert request_token(client, caplog, ident) is not None
    assert len(tokens(db, admin_a)) == 3
    for ident in ("  admin_a  ", "Admin_A@Test.com", "admin_a"):
        assert request_token(client, caplog, ident) is None
    assert len(tokens(db, admin_a)) == 3


def test_la_ventana_del_limite_es_de_una_hora(client, db, caplog, admin_a):
    """3 tokens de hace 61 minutos no cuentan; 3 de hace 59 minutos si."""
    old = datetime.now(timezone.utc) - timedelta(minutes=61)
    for i in range(3):
        db.add(models.PasswordResetToken(user_id=admin_a.id, token_hash=f"old{i}".ljust(64, "0"),
                                         expires_at=old + timedelta(minutes=60), created_at=old))
    db.commit()
    assert request_token(client, caplog, "admin_a") is not None  # 4 filas, 1 reciente
    db.query(models.PasswordResetToken).filter(models.PasswordResetToken.token_hash.like("old%")).update(
        {"created_at": datetime.now(timezone.utc) - timedelta(minutes=59)}, synchronize_session=False)
    db.commit()
    assert request_token(client, caplog, "admin_a") is None  # ahora hay 4 en la ultima hora
    assert len(tokens(db, admin_a)) == 4


def test_identificadores_raros_no_crean_tokens_ni_cambian_la_respuesta(client, db, caplog, admin_a):
    for ident in ("   ", "%", "admin_a%", "' OR '1'='1", "admin_a@test.com ' --", "_" * 150):
        r = client.post(FORGOT, json={"identifier": ident})
        assert r.status_code == 200 and r.json() == {"message": GENERIC}, ident
    assert tokens(db, admin_a) == []
    for bad in ("a\nb", "a\x00b", "x" * 151, "", None):
        assert client.post(FORGOT, json={"identifier": bad}).status_code == 422
    assert client.post(FORGOT, json={}).status_code == 422


def test_token_aleatorio_unico_con_vigencia_de_60_minutos_y_solo_su_hash(client, db, caplog, admin_a, manager_a):
    t1 = request_token(client, caplog, "admin_a")
    t2 = request_token(client, caplog, "admin_a")
    t3 = request_token(client, caplog, "manager_a")
    assert len({t1, t2, t3}) == 3 and all(len(t) >= 43 for t in (t1, t2, t3))  # 32 bytes en base64 url
    row = tokens(db, admin_a)[0]
    assert row.token_hash == password_reset.hash_token(t1) and t1 not in row.token_hash
    ttl = (row.expires_at - row.created_at).total_seconds() / 60
    assert 59.9 <= ttl <= 60.1
    assert row.used_at is None


def test_tokens_vencidos_se_rechazan_al_segundo_y_el_mensaje_es_el_mismo_que_para_otros_fallos(client, db, caplog,
                                                                                               admin_a, manager_a):
    t_exp = request_token(client, caplog, "admin_a")
    row = tokens(db, admin_a)[0]
    row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()
    t_used = request_token(client, caplog, "manager_a")
    assert client.post(RESET, json={"token": t_used, "new_password": "NuevaClave1"}).status_code == 200
    manager_a_inactive = make_user(db, "baja", admin_a.company)
    t_inactive = request_token(client, caplog, "baja")
    manager_a_inactive.is_active = False
    db.commit()
    bodies = []
    for tok in (t_exp, t_used, t_inactive, "no-existe", "x" * 200):
        r = client.post(RESET, json={"token": tok, "new_password": "NuevaClave1"})
        assert r.status_code == 400
        bodies.append(r.content)
    assert len(set(bodies)) == 1 and "Enlace inválido o vencido" in bodies[0].decode()


def test_token_vigente_cerca_del_vencimiento_funciona(client, db, caplog, admin_a):
    t = request_token(client, caplog, "admin_a")
    row = tokens(db, admin_a)[0]
    row.expires_at = datetime.now(timezone.utc) + timedelta(seconds=30)
    db.commit()
    assert client.post(RESET, json={"token": t, "new_password": "NuevaClave1"}).status_code == 200


@pytest.mark.parametrize("pwd,ok", [
    ("1234567", False),                 # 7
    ("12345678", True),                 # 8
    ("a" * 72, True),                   # 72
    ("a" * 73, False),                  # 73
    ("ñ" * 36, True),                   # 36 caracteres = 72 bytes
    ("ñ" * 37, False),                  # 37 caracteres = 74 bytes (limite de bcrypt)
    ("", False),
])
def test_limites_de_la_nueva_contrasena_y_un_422_no_consume_el_token(client, db, caplog, admin_a, pwd, ok):
    t = request_token(client, caplog, "admin_a")
    r = client.post(RESET, json={"token": t, "new_password": pwd})
    if ok:
        assert r.status_code == 200
        assert login(client, "admin_a", pwd).status_code == 200
    else:
        assert r.status_code == 422
        assert tokens(db, admin_a)[0].used_at is None  # el token sigue vigente tras un intento invalido
        assert client.post(RESET, json={"token": t, "new_password": "ValidaClave1"}).status_code == 200


def test_restablecer_solo_afecta_al_dueno_del_token(client, db, caplog, admin_a, manager_a):
    ta, tm = request_token(client, caplog, "admin_a"), request_token(client, caplog, "manager_a")
    assert client.post(RESET, json={"token": ta, "new_password": "NuevaClave1"}).status_code == 200
    assert login(client, "manager_a", "pass1234").status_code == 200  # el otro usuario no cambio
    assert tokens(db, manager_a)[0].used_at is None
    assert client.post(RESET, json={"token": tm, "new_password": "OtraClave99"}).status_code == 200
    assert login(client, "admin_a", "NuevaClave1").status_code == 200
    assert login(client, "manager_a", "OtraClave99").status_code == 200


def test_correo_cambiado_en_mayusculas_y_correo_sin_arroba_no_reciben_token_de_otro(client, db, caplog, admin_a,
                                                                                   manager_a):
    """El correo de admin_a no sirve para identificar a manager_a y viceversa."""
    tok = request_token(client, caplog, "manager_a@test.com")
    assert tok and tokens(db, manager_a) and tokens(db, admin_a) == []


def test_solo_un_canje_gana_con_solicitudes_simultaneas(client, db, caplog, admin_a):
    """5 canjes en paralelo con el mismo token: exactamente uno recibe 200; solo su contrasena queda vigente."""
    t = request_token(client, caplog, "admin_a")
    passwords = [f"Concurrente{i}!" for i in range(5)]

    def redeem(pwd):
        with TestClient(app) as c:
            return c.post(RESET, json={"token": t, "new_password": pwd}).status_code

    with ThreadPoolExecutor(max_workers=5) as ex:
        codes = list(ex.map(redeem, passwords))
    assert sorted(codes) == [200, 400, 400, 400, 400]
    working = [p for p in passwords if login(client, "admin_a", p).status_code == 200]
    assert len(working) == 1
    assert tokens(db, admin_a)[0].used_at is not None


def test_la_solicitud_no_filtra_el_token_en_la_respuesta_ni_en_cabeceras(client, caplog, admin_a):
    with caplog.at_level(logging.WARNING, logger="imvex.auth"):
        r = client.post(FORGOT, json={"identifier": "admin_a"})
    tok = re.search(r"token=([A-Za-z0-9_\-]+)", caplog.text).group(1)
    assert tok not in r.text and all(tok not in v for v in r.headers.values())


# ═══ HU-021: reportes ════════════════════════════════════════════════════════

@pytest.fixture
def rich(db, company_a, admin_a, make_product):
    """Datos hostiles en todos los reportes: formulas y marcado en textos de producto, proveedor, motivo y usuario."""
    company_a.name = "=1+1 Empresa"
    sup = models.Supplier(company_id=company_a.id, name="-2+3 Prov", lead_time_days=5)
    db.add(sup)
    db.commit()
    admin_a.full_name = "@evil"
    db.commit()
    p = make_product(company_a, "=HYPERLINK(\"http://x\",\"y\")", stock=1, code="+cmd", supplier_id=sup.id)
    q = make_product(company_a, "<b>sin cerrar & <font color='red'>x</para>", stock=3, code="@q")
    long = make_product(company_a, "L" * 190, stock=2, code="LONG")
    uni = make_product(company_a, "Ñandú 日本語 😀", stock=4, code="UNI")
    db.add(models.InventoryParameter(company_id=company_a.id, product_id=p.id, status="ok", safety_stock=1,
                                     reorder_point=5, lead_time_used=5))
    db.add(models.InventoryMovement(
        company_id=company_a.id, product_id=p.id, user_id=admin_a.id, movement_type="in", quantity=1,
        previous_stock=0, new_stock=1, reason="\t=cmd|' /C calc'!A0", reason_code="+x",
        created_at=lima_day_bounds(today_lima())[0] + timedelta(minutes=1)))
    db.add(models.InventoryMovement(
        company_id=company_a.id, product_id=q.id, user_id=admin_a.id, movement_type="in", quantity=1,
        previous_stock=0, new_stock=1, reason="<b>nota</i> & más", reason_code="compra",
        created_at=lima_day_bounds(today_lima())[0] + timedelta(minutes=2)))
    db.commit()
    return {"p": p, "q": q}


@pytest.mark.parametrize("report", REPORTS)
def test_ninguna_celda_de_ningun_reporte_es_una_formula(client, rich, admin_a, auth_headers, report):
    """Se recorren todas las celdas de ambas hojas: nada se carga como formula y los textos que empiezan con
    = + - @ tab o CR quedan como texto."""
    r = dl(client, auth_headers(admin_a), report)
    assert r.status_code == 200 and r.headers["content-type"].startswith(XLSX)
    wb = wb_of(r)
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                assert c.data_type != "f", (report, ws.title, c.coordinate, c.value)
                if isinstance(c.value, str) and c.value[:1] in "=+-@\t\r":
                    assert c.data_type == "s", (report, ws.title, c.coordinate)


def test_nombre_de_empresa_hostil_va_como_texto_en_el_encabezado(client, rich, admin_a, auth_headers):
    ws = wb_of(dl(client, auth_headers(admin_a), "inventory"))["Resumen"]
    assert ws["A3"].value == "Empresa" and ws["B3"].value == "=1+1 Empresa" and ws["B3"].data_type == "s"


@pytest.mark.parametrize("report", REPORTS)
def test_pdf_resiste_marcado_texto_largo_y_unicode(client, rich, admin_a, auth_headers, report):
    r = dl(client, auth_headers(admin_a), report, "pdf")
    assert r.status_code == 200 and r.content[:5] == b"%PDF-" and r.content.rstrip().endswith(b"%%EOF")
    assert r.headers["content-type"] == "application/pdf"
    assert "attachment" in r.headers["content-disposition"] and r.headers["content-disposition"].endswith('.pdf"')


@pytest.mark.parametrize("report", REPORTS)
def test_el_encabezado_incluye_empresa_y_fecha_de_emision(client, company_a, admin_a, auth_headers, report):
    ws = wb_of(dl(client, auth_headers(admin_a), report))["Resumen"]
    pairs = {r[0].value: r[1].value for r in ws.iter_rows(min_row=3) if r[0].value}
    assert pairs["Empresa"] == "Empresa A"
    assert pairs["Fecha de emisión"].startswith(today_lima().strftime("%d/%m/%Y"))


def test_parametros_se_muestran_en_el_encabezado(client, company_a, admin_a, auth_headers):
    h = auth_headers(admin_a)
    pairs = lambda rep, **p: {r[0].value: r[1].value for r in wb_of(dl(client, h, rep, **p))["Resumen"].iter_rows(min_row=3)
                              if r[0].value}
    assert pairs("dead-stock", threshold=90)["Umbral de rotación"] == "90 días"
    assert pairs("dead-stock", threshold=365)["Umbral de rotación"] == "365 días"
    assert pairs("indicators", month="2025-12")["Mes"] == "2025-12"
    mv = pairs("movements", date_from="2025-12-01", date_to="2025-12-31")
    assert mv["Desde"] == "01/12/2025" and mv["Hasta"] == "31/12/2025"


@pytest.mark.parametrize("params,code", [
    ({"format": "csv"}, 422), ({"format": "PDF"}, 422), ({"format": ""}, 422),
])
def test_formato_invalido_es_422(client, company_a, admin_a, auth_headers, params, code):
    assert client.get("/api/reports/inventory", params=params, headers=auth_headers(admin_a)).status_code == code


@pytest.mark.parametrize("report,params", [
    ("dead-stock", {"threshold": 0}), ("dead-stock", {"threshold": -90}), ("dead-stock", {"threshold": 91}),
    ("dead-stock", {"threshold": "abc"}), ("dead-stock", {"threshold": 1e3}),
    ("indicators", {"month": "2026-13"}), ("indicators", {"month": "2999-01"}), ("indicators", {"month": "x"}),
    ("movements", {"date_from": "2026-02-30"}), ("movements", {"date_from": "garbage"}),
    ("movements", {"date_from": "2026-02-10", "date_to": "2026-02-09"}),
    ("movements", {"date_from": "2020-01-01", "date_to": "2026-01-01"}),
])
def test_parametros_invalidos_son_422(client, company_a, admin_a, auth_headers, report, params):
    assert dl(client, auth_headers(admin_a), report, **params).status_code == 422


def test_reporte_desconocido_404_para_admin_y_403_para_otros_roles(client, company_a, admin_a, manager_a, auth_headers):
    for slug in ("nope", "..%2Fetc", "Inventory", "dead_stock"):
        assert client.get(f"/api/reports/{slug}", headers=auth_headers(admin_a)).status_code == 404, slug
    assert client.get("/api/reports/nope", headers=auth_headers(manager_a)).status_code == 403


def test_movimientos_limites_de_dia_en_hora_de_lima(client, db, company_a, admin_a, auth_headers, make_product):
    """Dia D = hoy - 5. Movimientos: D-1 23:59 Lima, D 00:00 Lima, D 23:59 Lima, D+1 00:00 Lima.
    Con date_from = date_to = D solo entran los 2 centrales y se muestran con hora de Lima (23:59 Lima es el dia
    siguiente en UTC)."""
    d = today_lima() - timedelta(days=5)
    s, e = lima_day_bounds(d)
    p = make_product(company_a, "P", stock=1, code="P")
    for when in (s - timedelta(minutes=1), s, e - timedelta(minutes=1), e):
        add_move(db, company_a, p, "in", 1, 0, 1, when)
    r = dl(client, auth_headers(admin_a), "movements", date_from=d.isoformat(), date_to=d.isoformat())
    ws = wb_of(r)["Detalle"]
    fechas = [ws.cell(row=i, column=1).value for i in range(2, ws.max_row + 1)]
    assert fechas == [f"{d.strftime('%d/%m/%Y')} 00:00", f"{d.strftime('%d/%m/%Y')} 23:59"]


def test_movimientos_solo_date_to_o_solo_date_from(client, company_a, admin_a, auth_headers):
    h = auth_headers(admin_a)
    pairs = lambda **p: {r[0].value: r[1].value for r in wb_of(dl(client, h, "movements", **p))["Resumen"].iter_rows(min_row=3)
                         if r[0].value}
    assert pairs(date_to="2025-03-20")["Desde"] == "01/03/2025"           # primer dia del mes de date_to
    fut = (today_lima() + timedelta(days=10)).isoformat()
    only_future = pairs(date_from=fut)
    assert only_future["Desde"] == only_future["Hasta"] == (today_lima() + timedelta(days=10)).strftime("%d/%m/%Y")
    assert pairs(date_from=(today_lima() - timedelta(days=10)).isoformat())["Hasta"] == today_lima().strftime("%d/%m/%Y")


def test_reporte_de_indicadores_sin_datos_dice_sin_datos(client, company_a, admin_a, auth_headers):
    ws = wb_of(dl(client, auth_headers(admin_a), "indicators", month="2025-12"))["Detalle"]
    rows = [[c.value for c in r] for r in ws.iter_rows(min_row=2)]
    assert [r[0] for r in rows] == [
        "Índice de rotación de inventario", "Exactitud de la clasificación ABC",
        "Porcentaje de capital inmovilizado", "Porcentaje de quiebres de stock"]
    assert all(r[1] == "Sin datos" and r[6] == "Sin datos" for r in rows)
    assert all("÷" in r[5] for r in rows)


def test_inventario_sin_parametros_dice_sin_calcular_y_totales_suman(client, db, company_a, admin_a, auth_headers,
                                                                     make_product):
    """2 productos costo 10: stock 3 y 4 => valores 30.00 y 40.00, total 70.00, 7 unidades."""
    make_product(company_a, "A", stock=3, code="A")
    make_product(company_a, "B", stock=4, code="B")
    ws = wb_of(dl(client, auth_headers(admin_a), "inventory"))["Detalle"]
    rows = [[c.value for c in r] for r in ws.iter_rows(min_row=2)]
    assert [r[10] for r in rows[:2]] == ["Sin calcular", "Sin calcular"]
    assert rows[-1][0] == "TOTAL" and rows[-1][4] == 7 and rows[-1][6] == 70.0
    assert [r[6] for r in rows[:2]] == [30.0, 40.0]


def test_reportes_no_ven_datos_de_otra_empresa(client, db, company_a, company_b, admin_a, admin_b, auth_headers,
                                               make_product):
    pb = make_product(company_b, "SECRETO-B", stock=0, code="SB")
    db.add(models.InventoryParameter(company_id=company_b.id, product_id=pb.id, status="ok", safety_stock=1,
                                     reorder_point=5, lead_time_used=3))
    add_move(db, company_b, pb, "out", 1, 1, 0, lima_day_bounds(today_lima())[0] + timedelta(minutes=5))
    db.commit()
    for rep in REPORTS:
        for fmt in ("xlsx",):
            ws = wb_of(dl(client, auth_headers(admin_a), rep, fmt))
            blob = " ".join(str(c.value) for s in ws.worksheets for row in s.iter_rows() for c in row)
            assert "SECRETO-B" not in blob and "Empresa B" not in blob, rep
    blob_b = " ".join(str(c.value) for row in wb_of(dl(client, auth_headers(admin_b), "reorder"))["Detalle"].iter_rows()
                      for c in row)
    assert "SECRETO-B" in blob_b
