"""Utilidades de fecha/hora en la zona horaria de la aplicación (por defecto America/Lima)."""
import os
from datetime import date, datetime, timedelta, timezone
from typing import Optional, Tuple

import pytz


def _tz():
    return pytz.timezone(os.getenv("APP_TIMEZONE", "America/Lima"))


def today_lima() -> date:
    """Fecha de hoy en la zona horaria de la aplicación."""
    return datetime.now(timezone.utc).astimezone(_tz()).date()


def to_lima(dt: datetime) -> datetime:
    """Convierte un datetime (naive se asume UTC) a la zona horaria de la aplicación."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(_tz())


def _local_midnight_utc(d: date) -> datetime:
    return _tz().localize(datetime(d.year, d.month, d.day)).astimezone(timezone.utc)


def lima_day_bounds(d: Optional[date] = None) -> Tuple[datetime, datetime]:
    """Rango [inicio, fin) en UTC del día `d` (por defecto hoy) en hora de Lima."""
    d = d or today_lima()
    return _local_midnight_utc(d), _local_midnight_utc(d + timedelta(days=1))


def lima_month_bounds(d: Optional[date] = None) -> Tuple[datetime, datetime]:
    """Rango [inicio, fin) en UTC del mes de `d` (por defecto el actual) en hora de Lima."""
    d = d or today_lima()
    first = d.replace(day=1)
    nxt = (first.replace(year=first.year + 1, month=1) if first.month == 12
           else first.replace(month=first.month + 1))
    return _local_midnight_utc(first), _local_midnight_utc(nxt)
