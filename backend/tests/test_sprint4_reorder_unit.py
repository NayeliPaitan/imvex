"""Sprint 4 - T4: compute_reorder (Tabla 36), con resultados calculados a mano."""
import math

import pytest

from services.reorder import INSUFFICIENT_HISTORY, NO_LEAD_TIME, OK, compute_reorder

SERIES = [2, 4, 4, 4, 5, 5, 7, 9]  # media 5; suma de cuadrados 32; sigma muestral = sqrt(32/7) = 2.138


def test_serie_de_referencia_nivel_095_l4():
    r = compute_reorder(SERIES, 4, 0.95, min_history_days=8)
    assert r.status == OK and r.history_days == 8
    assert r.avg_daily_demand == pytest.approx(5.0)
    assert r.demand_std == pytest.approx(2.138, abs=1e-3)
    assert r.demand_std == pytest.approx(math.sqrt(32 / 7))  # muestral (n - 1), no poblacional
    assert r.z_value == pytest.approx(1.6449, abs=1e-3)
    assert r.safety_stock == pytest.approx(1.6449 * 2.138 * 2, abs=0.01)
    assert round(r.safety_stock, 2) == 7.03
    assert round(r.reorder_point, 2) == 27.03
    assert r.reorder_point == pytest.approx(5 * 4 + r.safety_stock)


def test_no_usa_desviacion_poblacional():
    r = compute_reorder(SERIES, 4, 0.95, 8)
    assert r.demand_std != pytest.approx(2.0, abs=1e-3)  # la poblacional vale exactamente 2


@pytest.mark.parametrize("level,z", [(0.90, 1.2816), (0.95, 1.6449), (0.99, 2.3263)])
def test_valores_z(level, z):
    assert compute_reorder(SERIES, 4, level, 8).z_value == pytest.approx(z, abs=1e-3)


def test_nivel_099_y_090_dan_ss_distintos():
    ss90 = compute_reorder(SERIES, 4, 0.90, 8).safety_stock
    ss99 = compute_reorder(SERIES, 4, 0.99, 8).safety_stock
    assert ss90 == pytest.approx(1.2816 * 2.138 * 2, abs=0.01)
    assert ss99 == pytest.approx(2.3263 * 2.138 * 2, abs=0.01)


def test_serie_constante_sigma_cero():
    r = compute_reorder([3] * 10, 5, 0.95, 7)
    assert r.status == OK
    assert r.demand_std == 0 and r.safety_stock == 0
    assert r.reorder_point == pytest.approx(3 * 5)


def test_historial_menor_que_el_minimo():
    r = compute_reorder(SERIES, 4, 0.95, min_history_days=9)
    assert r.status == INSUFFICIENT_HISTORY and r.history_days == 8
    assert r.safety_stock is None and r.reorder_point is None and r.avg_daily_demand is None


def test_sin_historial():
    assert compute_reorder([], 4, 0.95, 7).status == INSUFFICIENT_HISTORY


def test_un_solo_dia_es_historial_insuficiente_aun_con_minimo_1():
    r = compute_reorder([5], 4, 0.95, min_history_days=1)
    assert r.status == INSUFFICIENT_HISTORY and r.reorder_point is None


@pytest.mark.parametrize("lead", [None, 0, -3])
def test_sin_tiempo_de_entrega(lead):
    r = compute_reorder(SERIES, lead, 0.95, 8)
    assert r.status == NO_LEAD_TIME
    assert r.safety_stock is None and r.reorder_point is None and r.demand_std is None


def test_historial_insuficiente_prevalece_sobre_sin_tiempo_de_entrega():
    assert compute_reorder([5], None, 0.95, 1).status == INSUFFICIENT_HISTORY


def test_no_redondea_internamente():
    r = compute_reorder(SERIES, 4, 0.95, 8)
    assert r.safety_stock != round(r.safety_stock, 2)
