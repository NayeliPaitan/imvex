"""Stock de seguridad y punto de reorden: funcion pura segun la Tabla 36 de la Tesis (decision D-17).

No accede a la base de datos. El redondeo a 2 decimales se hace al guardar, no aqui.
"""
import math
import statistics
from dataclasses import dataclass
from statistics import NormalDist
from typing import Optional, Sequence

OK = "ok"
INSUFFICIENT_HISTORY = "insufficient_history"
NO_LEAD_TIME = "no_lead_time"


@dataclass(frozen=True)
class ReorderResult:
    status: str
    history_days: int
    avg_daily_demand: Optional[float] = None
    demand_std: Optional[float] = None
    z_value: Optional[float] = None
    safety_stock: Optional[float] = None
    reorder_point: Optional[float] = None


def compute_reorder(daily_demand: Sequence[float], lead_time_days: Optional[float],
                    service_level: float, min_history_days: int) -> ReorderResult:
    """Calcula SS y ROP de un producto.

    1. Sin historial, con menos de 2 dias (D-17) o con menos dias que `min_history_days`: `insufficient_history`.
    2-3. Tiempo de entrega nulo o <= 0: `no_lead_time`.
    4-5. Media y desviacion estandar muestral (n - 1) de la demanda diaria.
    6. z = inv_cdf(nivel de servicio).  7. SS = z x sigma x sqrt(L).  8. ROP = media x L + SS.
    """
    n = len(daily_demand)
    if n < 2 or n < min_history_days:
        return ReorderResult(status=INSUFFICIENT_HISTORY, history_days=n)
    if lead_time_days is None or lead_time_days <= 0:
        return ReorderResult(status=NO_LEAD_TIME, history_days=n)
    mean = statistics.fmean(daily_demand)
    std = statistics.stdev(daily_demand)
    z = NormalDist().inv_cdf(service_level)
    safety_stock = z * std * math.sqrt(lead_time_days)
    reorder_point = mean * lead_time_days + safety_stock
    return ReorderResult(status=OK, history_days=n, avg_daily_demand=mean, demand_std=std,
                         z_value=z, safety_stock=safety_stock, reorder_point=reorder_point)
