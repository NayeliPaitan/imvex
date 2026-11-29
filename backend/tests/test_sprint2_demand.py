"""Sprint 2 - T15: services/demand.py."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

import models
from services.demand import daily_demand

LIMA = timezone(timedelta(hours=-5))


@pytest.fixture
def add_sale(db, company_a):
    def _add(product, qty, when, source="pos", status="completed", company=None):
        s = models.Sale(company_id=(company or company_a).id, sale_date=when, total_amount=Decimal("1"),
                        source=source, status=status)
        db.add(s)
        db.flush()
        db.add(models.SaleItem(sale_id=s.id, product_id=product.id, quantity=qty,
                               unit_price=Decimal("1"), subtotal=Decimal("1")))
        db.commit()
        return s
    return _add


def test_serie_con_dias_vacios_en_cero_y_todos_los_origenes(db, company_a, product_a, add_sale):
    add_sale(product_a, 3, datetime(2026, 3, 1, 10, 0, tzinfo=LIMA), "pos")
    add_sale(product_a, 2, datetime(2026, 3, 1, 15, 0, tzinfo=LIMA), "inventory")
    add_sale(product_a, 5, datetime(2026, 3, 3, 12, 0, tzinfo=LIMA), "import")
    s = daily_demand(db, company_a.id, product_a.id, date(2026, 3, 1), date(2026, 3, 5))
    assert s == [(date(2026, 3, 1), 5), (date(2026, 3, 2), 0), (date(2026, 3, 3), 5),
                 (date(2026, 3, 4), 0), (date(2026, 3, 5), 0)]


def test_dia_de_lima_en_el_borde(db, company_a, product_a, add_sale):
    # 23:30 Lima del 01/03 es 04:30 UTC del 02/03: pertenece al 01/03.
    add_sale(product_a, 4, datetime(2026, 3, 2, 4, 30, tzinfo=timezone.utc))
    # 00:30 Lima del 02/03 es 05:30 UTC del 02/03.
    add_sale(product_a, 1, datetime(2026, 3, 2, 5, 30, tzinfo=timezone.utc))
    s = dict(daily_demand(db, company_a.id, product_a.id, date(2026, 3, 1), date(2026, 3, 2)))
    assert s == {date(2026, 3, 1): 4, date(2026, 3, 2): 1}


def test_excluye_anuladas_otros_productos_y_otras_empresas(db, company_a, company_b, product_a, make_product, add_sale):
    other = make_product(company_a, "Otro", code="O1")
    prod_b = make_product(company_b, "B", code="B1")
    when = datetime(2026, 3, 1, 10, 0, tzinfo=LIMA)
    add_sale(product_a, 1, when)
    add_sale(product_a, 9, when, status="cancelled")
    add_sale(other, 7, when)
    add_sale(prod_b, 6, when, company=company_b)
    assert daily_demand(db, company_a.id, product_a.id, date(2026, 3, 1), date(2026, 3, 1)) == [(date(2026, 3, 1), 1)]
    assert daily_demand(db, company_b.id, product_a.id, date(2026, 3, 1), date(2026, 3, 1)) == [(date(2026, 3, 1), 0)]


def test_sin_ventas_y_rango_invalido(db, company_a, product_a):
    s = daily_demand(db, company_a.id, product_a.id, date(2026, 3, 1), date(2026, 3, 3))
    assert s == [(date(2026, 3, 1), 0), (date(2026, 3, 2), 0), (date(2026, 3, 3), 0)]
    assert daily_demand(db, company_a.id, product_a.id, date(2026, 3, 3), date(2026, 3, 1)) == []


def test_ventas_importadas_por_el_endpoint_alimentan_la_demanda(db, company_a, product_a, add_sale):
    add_sale(product_a, 2, datetime(2026, 3, 1, 12, 0, tzinfo=LIMA), "import")
    assert daily_demand(db, company_a.id, product_a.id, date(2026, 3, 1), date(2026, 3, 1)) == [(date(2026, 3, 1), 2)]
