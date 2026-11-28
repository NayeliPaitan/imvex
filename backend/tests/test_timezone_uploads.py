"""T12 (hora de Lima) y T13 (carga de imágenes por firma)."""
from datetime import date, datetime, timezone

import pytest

import models
import timeutils
from routers import sales as sales_router

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32
GIF = b"GIF89a" + b"\x00" * 32
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 32


# ─── T12 ──────────────────────────────────────────────────────────────────────

def test_limites_del_dia_lima():
    start, end = timeutils.lima_day_bounds(date(2026, 3, 9))
    assert start == datetime(2026, 3, 9, 5, 0, tzinfo=timezone.utc)   # 00:00 Lima = 05:00 UTC
    assert end == datetime(2026, 3, 10, 5, 0, tzinfo=timezone.utc)
    # 20:00 Lima = 01:00 UTC del día siguiente: pertenece al día de Lima
    assert start <= datetime(2026, 3, 10, 1, 0, tzinfo=timezone.utc) < end


def test_limites_del_mes_lima():
    start, end = timeutils.lima_month_bounds(date(2026, 12, 15))
    assert start == datetime(2026, 12, 1, 5, 0, tzinfo=timezone.utc)
    assert end == datetime(2027, 1, 1, 5, 0, tzinfo=timezone.utc)


def _freeze_today(monkeypatch, d):
    monkeypatch.setattr(timeutils, "today_lima", lambda: d)
    monkeypatch.setattr(sales_router, "today_lima", lambda: d)


def _insert_sale(db, company, user, when_utc, total=50):
    s = models.Sale(company_id=company.id, user_id=user.id, sale_date=when_utc,
                    total_amount=total, discount=0, status="completed")
    db.add(s)
    db.commit()
    return s


def test_venta_20h_lima_cuenta_para_el_dia_de_lima(
        client, auth_headers, db, monkeypatch, admin_a, company_a):
    # 2026-03-10 01:00 UTC == 2026-03-09 20:00 en Lima
    _insert_sale(db, company_a, admin_a, datetime(2026, 3, 10, 1, 0, tzinfo=timezone.utc))
    h = auth_headers(admin_a)

    _freeze_today(monkeypatch, date(2026, 3, 9))
    assert len(client.get("/api/sales/today", headers=h).json()) == 1
    cierre = client.get("/api/sales/cierre", headers=h).json()
    assert cierre["total_ventas"] == 1 and cierre["fecha"] == "2026-03-09"
    assert cierre["detalle"][0]["hora"] == "20:00"
    assert client.get("/api/inventory/dashboard", headers=h).json()["total_sales_today"] == 50.0

    _freeze_today(monkeypatch, date(2026, 3, 10))
    assert client.get("/api/sales/today", headers=h).json() == []
    assert client.get("/api/sales/cierre", headers=h).json()["total_ventas"] == 0
    assert client.get("/api/inventory/dashboard", headers=h).json()["total_sales_today"] == 0.0


def test_venta_fin_de_mes_lima_cuenta_para_ese_mes(
        client, auth_headers, db, monkeypatch, admin_a, company_a):
    # 2026-04-01 03:00 UTC == 2026-03-31 22:00 Lima
    _insert_sale(db, company_a, admin_a, datetime(2026, 4, 1, 3, 0, tzinfo=timezone.utc), total=80)
    h = auth_headers(admin_a)
    _freeze_today(monkeypatch, date(2026, 3, 31))
    assert client.get("/api/inventory/dashboard", headers=h).json()["total_sales_month"] == 80.0
    _freeze_today(monkeypatch, date(2026, 4, 1))
    assert client.get("/api/inventory/dashboard", headers=h).json()["total_sales_month"] == 0.0


# ─── T13 ──────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("content,mime", [(PNG, "image/png"), (JPEG, "image/jpeg"),
                                          (GIF, "image/gif"), (WEBP, "image/webp")])
def test_avatar_acepta_formatos_validos(client, auth_headers, admin_a, content, mime):
    r = client.post("/api/auth/avatar", files={"file": ("a.bin", content)}, headers=auth_headers(admin_a))
    assert r.status_code == 200, r.text
    assert r.json()["avatar_url"].startswith(f"data:{mime};base64,")


def test_avatar_rechaza_no_imagen(client, auth_headers, admin_a):
    r = client.post("/api/auth/avatar", files={"file": ("a.png", b"no soy una imagen")},
                    headers=auth_headers(admin_a))
    assert r.status_code == 400


def test_logo_empresa(client, auth_headers, superadmin, company_a):
    h = auth_headers(superadmin)
    ok = client.post(f"/api/admin/companies/{company_a.id}/logo", files={"file": ("l.png", PNG)}, headers=h)
    assert ok.status_code == 200, ok.text
    bad = client.post(f"/api/admin/companies/{company_a.id}/logo", files={"file": ("l.png", b"texto")}, headers=h)
    assert bad.status_code == 400
