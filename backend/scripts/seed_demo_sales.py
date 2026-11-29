"""Datos de demostración: lote importado de ventas de prueba (T17, Sprint 3).

Se ejecuta SOLO a mano, desde la carpeta backend (o dentro del contenedor):

    docker compose exec -T backend python scripts/seed_demo_sales.py

Crea, en la empresa del usuario `demo_admin`, un lote importado llamado `DATOS_DE_PRUEBA_demo.csv` con
12 meses de historial para los 4 productos demo (BRA-001, FAJ-001, TRU-001 y MED-001), con demanda
variada y un producto (MED-001) sin ventas recientes. Usa el mismo mecanismo de importación por lotes
que la pantalla «Importar historial», así que el lote se puede revertir desde esa pantalla.
No modifica el stock. Si el archivo del día ya fue importado, no hace nada.
"""
import csv
import io
import random
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import HTTPException  # noqa: E402

import models  # noqa: E402
from database import SessionLocal  # noqa: E402
from routers.imports import import_sales_file  # noqa: E402
from timeutils import today_lima  # noqa: E402

FILENAME = "DATOS_DE_PRUEBA_demo.csv"
DEMO_USER = "demo_admin"
DAYS = 360

# código -> (cada cuántos días vende, cantidad mínima, cantidad máxima, días sin vender hasta hoy)
PROFILE = {
    "BRA-001": (3, 4, 9, 0),     # alta rotación
    "FAJ-001": (7, 1, 3, 0),     # pocas unidades pero costo alto
    "TRU-001": (5, 3, 8, 0),     # rotación media
    "MED-001": (10, 2, 6, 150),  # sin ventas en los últimos 150 días
}


def build_csv(today=None) -> bytes:
    today = today or today_lima()
    rng = random.Random(2026)
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\r\n")
    w.writerow(["fecha", "codigo", "cantidad", "precio_unitario", "documento"])
    for code, (step, qmin, qmax, idle) in PROFILE.items():
        offset = rng.randint(0, step - 1)
        day = DAYS - offset
        while day > idle:
            d = today - timedelta(days=day)
            w.writerow([d.strftime("%d/%m/%Y"), code, rng.randint(qmin, qmax), "", ""])
            day -= step + rng.choice((0, 0, 1))
    return out.getvalue().encode("utf-8")


def seed(db) -> dict:
    user = db.query(models.User).filter(models.User.username == DEMO_USER).first()
    if user is None or user.company_id is None:
        raise SystemExit(f"No existe el usuario demo «{DEMO_USER}» con empresa: no se creó nada.")
    return import_sales_file(db, user.company_id, user.id, FILENAME, build_csv())


def main() -> int:
    db = SessionLocal()
    try:
        try:
            res = seed(db)
        except HTTPException as e:
            print(f"No se importó: {e.detail}")
            return 1
        print(f"Lote #{res['id']} «{res['filename']}»: {res['rows_imported']} fila(s) importadas, "
              f"{res['rows_rejected']} rechazada(s), {res['sales_count']} venta(s).")
        print("Se puede revertir desde «Importar historial».")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
