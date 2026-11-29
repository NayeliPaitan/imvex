"""Sprint 3 - HU-011: classify_abc (Tabla 35 de la Tesis) con resultados calculados a mano.

La categoría se asigna por el porcentaje acumulado del propio producto, incluido su valor
(<= 80 A, <= 95 B, en otro caso C). Los casos límite documentados abajo resultan de seguir el
pseudocódigo literalmente y se registran como observación para los autores en review.md.
"""
from decimal import Decimal

from services.abc import NO_SALES_INCIDENT, classify_abc


def items(*triples):
    """(id, unidades, costo) -> entradas de classify_abc."""
    return [{"product_id": i, "units": u, "unit_cost": c} for i, u, c in triples]


def cats(result):
    return [(r["product_id"], r["category"]) for r in result.rows]


def test_valor_de_consumo_es_unidades_por_costo_y_porcentajes_exactos():
    # valores: p1 10 x 2.50 = 25.00; p2 4 x 5.00 = 20.00; p3 2 x 27.50 = 55.00; total 100.00
    res = classify_abc(items((1, 10, "2.50"), (2, 4, "5.00"), (3, 2, "27.50")))
    assert res.total_value == Decimal("100.00")
    assert [r["product_id"] for r in res.rows] == [3, 1, 2]
    assert [r["consumption_value"] for r in res.rows] == [Decimal("55.00"), Decimal("25.00"), Decimal("20.00")]
    assert [r["percentage"] for r in res.rows] == [Decimal("55"), Decimal("25"), Decimal("20")]
    assert [r["cumulative_percentage"] for r in res.rows] == [Decimal("55"), Decimal("80"), Decimal("100")]
    # acumulado 55 -> A; acumulado exactamente 80 -> A; acumulado 100 -> C
    assert cats(res) == [(3, "A"), (1, "A"), (2, "C")]
    assert [r["position"] for r in res.rows] == [1, 2, 3]
    assert res.incidents == []


def test_corte_exacto_en_80_es_a_y_en_95_es_b():
    # valores 80, 15, 5: acumulados 80, 95, 100
    res = classify_abc(items((1, 80, 1), (2, 15, 1), (3, 5, 1)))
    assert [r["cumulative_percentage"] for r in res.rows] == [Decimal("80"), Decimal("95"), Decimal("100")]
    assert cats(res) == [(1, "A"), (2, "B"), (3, "C")]


def test_pasar_de_80_es_b():
    # valores 81, 14, 5: acumulados 81, 95, 100 -> el primero ya pasa de 80
    res = classify_abc(items((1, 81, 1), (2, 14, 1), (3, 5, 1)))
    assert cats(res) == [(1, "B"), (2, "B"), (3, "C")]


def test_pasar_de_95_es_c():
    # valores 80, 16, 4: acumulados 80, 96, 100
    res = classify_abc(items((1, 80, 1), (2, 16, 1), (3, 4, 1)))
    assert cats(res) == [(1, "A"), (2, "C"), (3, "C")]


def test_justo_debajo_de_80_es_a():
    # valores 79, 16, 5: acumulados 79, 95, 100
    res = classify_abc(items((1, 79, 1), (2, 16, 1), (3, 5, 1)))
    assert cats(res) == [(1, "A"), (2, "B"), (3, "C")]


def test_cortes_con_decimales_no_sufren_error_de_punto_flotante():
    # costo 0.1: valores 0.8 y 0.2 (total 1.0): el primero acumula exactamente 80 %
    res = classify_abc(items((1, 8, "0.1"), (2, 2, "0.1")))
    assert res.rows[0]["cumulative_percentage"] == Decimal("80")
    assert cats(res) == [(1, "A"), (2, "C")]


def test_cinco_productos_distribucion_completa():
    # valores 50, 30, 10, 6, 4 (total 100): acumulados 50, 80, 90, 96, 100
    res = classify_abc(items((1, 50, 1), (2, 30, 1), (3, 10, 1), (4, 6, 1), (5, 4, 1)))
    assert [r["cumulative_percentage"] for r in res.rows] == [Decimal(x) for x in (50, 80, 90, 96, 100)]
    assert cats(res) == [(1, "A"), (2, "A"), (3, "B"), (4, "C"), (5, "C")]


def test_productos_sin_ventas_van_a_c_con_marca_y_acumulado_cero():
    # p9 y p4 sin ventas; p1, p2, p3 con 60, 30, 10 (acumulados 60, 90, 100)
    res = classify_abc(items((9, 0, 5), (1, 60, 1), (4, 0, 7), (2, 30, 1), (3, 10, 1)))
    assert cats(res) == [(1, "A"), (2, "B"), (3, "C"), (4, "C"), (9, "C")]
    assert [r["no_history"] for r in res.rows] == [False, False, False, True, True]
    for r in res.rows[3:]:
        assert r["percentage"] == 0 and r["cumulative_percentage"] == 0 and r["consumption_value"] == 0
    # los sin historial no entran en el total
    assert res.total_value == Decimal("100")


def test_unidades_con_costo_cero_cuentan_como_sin_historial():
    res = classify_abc(items((1, 10, 0), (2, 5, 2)))
    assert [r["no_history"] for r in res.rows] == [False, True]
    assert res.rows[1]["product_id"] == 1 and res.rows[1]["category"] == "C"


def test_si_ninguno_tiene_ventas_todos_son_c_con_incidencia():
    res = classify_abc(items((2, 0, 3), (1, 0, 4), (3, 0, 5)))
    assert cats(res) == [(1, "C"), (2, "C"), (3, "C")]
    assert all(r["no_history"] for r in res.rows)
    assert res.total_value == 0
    assert res.incidents == [NO_SALES_INCIDENT]


def test_un_solo_producto_con_ventas_queda_en_c_por_su_acumulado_de_100():
    # Caso límite del pseudocódigo literal: acumulado 100 > 95
    res = classify_abc(items((1, 7, 3)))
    assert res.rows[0]["cumulative_percentage"] == Decimal("100")
    assert res.rows[0]["percentage"] == Decimal("100")
    assert cats(res) == [(1, "C")]


def test_dos_productos_90_10_el_primero_es_b():
    # Caso límite del pseudocódigo literal: el primero acumula 90 > 80 -> B; el segundo 100 -> C
    res = classify_abc(items((1, 90, 1), (2, 10, 1)))
    assert [r["cumulative_percentage"] for r in res.rows] == [Decimal("90"), Decimal("100")]
    assert cats(res) == [(1, "B"), (2, "C")]


def test_empates_de_valor_se_ordenan_por_id():
    # tres productos de valor 10 (ids 7, 3, 5): orden 3, 5, 7; acumulados 33.3333, 66.6667, 100
    res = classify_abc(items((7, 10, 1), (3, 10, 1), (5, 10, 1)))
    assert [r["product_id"] for r in res.rows] == [3, 5, 7]
    assert [r["cumulative_percentage"] for r in res.rows] == [Decimal("33.3333"), Decimal("66.6667"), Decimal("100")]
    assert cats(res) == [(3, "A"), (5, "A"), (7, "C")]


def test_empate_con_mayor_valor_primero():
    # ids 2 y 1 con el mismo valor 40, id 3 con 20: el orden es 1, 2, 3
    res = classify_abc(items((2, 40, 1), (3, 20, 1), (1, 40, 1)))
    assert [r["product_id"] for r in res.rows] == [1, 2, 3]
    assert cats(res) == [(1, "A"), (2, "A"), (3, "C")]  # acumulados 40, 80, 100


def test_lista_vacia():
    res = classify_abc([])
    assert res.rows == [] and res.total_value == 0 and res.incidents == []
