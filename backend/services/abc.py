"""Clasificacion ABC (Tabla 35 de la Tesis). Funcion pura, sin acceso a base de datos.

Se sigue el pseudocodigo de la Tesis de forma literal:
  1. valor de consumo = cantidad vendida x costo unitario;
  2. se separan los productos con valor > 0 de los de valor = 0;
  3. los de valor 0 reciben porcentaje acumulado 0, categoria C y la marca `no_history`;
  4. si ninguno tiene ventas, todos van a C con la marca y se informa una incidencia;
  5. se ordena de forma descendente por valor (empates: por id, de menor a mayor);
  6. se calcula el total;
  7-8. se acumula el porcentaje y se asigna A si el acumulado es <= 80, B si es <= 95 y C en otro caso.

Observacion: la categoria depende del acumulado del propio producto, incluido su valor. Por eso un
unico producto con ventas (acumulado 100 %) queda en C, y si dos productos concentran 90 % y 10 %,
el primero (acumulado 90 %) queda en B.
"""
from decimal import Decimal
from typing import Any, Dict, List, Sequence

import pandas as pd

CUT_A = Decimal(80)
CUT_B = Decimal(95)
HUNDRED = Decimal(100)
PCT_PLACES = Decimal("0.0001")

NO_SALES_INCIDENT = "Ningún producto tiene ventas en el periodo: todos se clasifican en C."


class ClassificationResult:
    def __init__(self, rows: List[Dict[str, Any]], total_value: Decimal, incidents: List[str]):
        self.rows = rows
        self.total_value = total_value
        self.incidents = incidents


def _category(cum: Decimal, total: Decimal) -> str:
    # Comparacion exacta (sin dividir): cum/total*100 <= 80  <=>  cum*100 <= 80*total
    if cum * HUNDRED <= CUT_A * total:
        return "A"
    if cum * HUNDRED <= CUT_B * total:
        return "B"
    return "C"


def classify_abc(items: Sequence[Dict[str, Any]]) -> ClassificationResult:
    """`items`: [{'product_id', 'units', 'unit_cost'}]. Devuelve las filas ordenadas (valor descendente;
    luego los productos sin historial por id) con `position`, `consumption_value`, `percentage`,
    `cumulative_percentage` (en %, 4 decimales), `category` y `no_history`."""
    if not items:
        return ClassificationResult([], Decimal(0), [])
    df = pd.DataFrame(
        {
            "product_id": [i["product_id"] for i in items],
            "units": [int(i["units"] or 0) for i in items],
            "unit_cost": [Decimal(str(i["unit_cost"] or 0)) for i in items],
        },
        dtype=object,
    )
    df["value"] = pd.Series([Decimal(u) * c for u, c in zip(df["units"], df["unit_cost"])], dtype=object)
    with_value = df[df["value"] > 0].copy()
    without = df[df["value"] <= 0].copy()

    incidents: List[str] = []
    rows: List[Dict[str, Any]] = []
    total = Decimal(0)

    if len(with_value):
        with_value = with_value.sort_values(
            by=["value", "product_id"], ascending=[False, True], kind="mergesort")
        total = sum(with_value["value"], Decimal(0))
        with_value["cum"] = with_value["value"].cumsum()
        for _, r in with_value.iterrows():
            rows.append({
                "product_id": int(r["product_id"]),
                "units": int(r["units"]),
                "unit_cost": r["unit_cost"],
                "consumption_value": r["value"],
                "percentage": (r["value"] * HUNDRED / total).quantize(PCT_PLACES),
                "cumulative_percentage": (r["cum"] * HUNDRED / total).quantize(PCT_PLACES),
                "category": _category(r["cum"], total),
                "no_history": False,
            })
    else:
        incidents.append(NO_SALES_INCIDENT)

    without = without.sort_values(by=["product_id"], kind="mergesort")
    for _, r in without.iterrows():
        rows.append({
            "product_id": int(r["product_id"]),
            "units": int(r["units"]),
            "unit_cost": r["unit_cost"],
            "consumption_value": Decimal(0),
            "percentage": Decimal(0).quantize(PCT_PLACES),
            "cumulative_percentage": Decimal(0).quantize(PCT_PLACES),
            "category": "C",
            "no_history": True,
        })
    for pos, row in enumerate(rows, start=1):
        row["position"] = pos
    return ClassificationResult(rows, total, incidents)
