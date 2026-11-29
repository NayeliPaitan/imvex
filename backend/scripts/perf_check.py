"""Verificacion de desempeno (ISO/IEC 25010, eficiencia; Sprint 6, T13).

Mide el tiempo de respuesta de los endpoints principales contra el entorno levantado (con los datos de prueba):
5 repeticiones por endpoint y mediana / maximo. La meta es menos de 3 s.

Solo lee, salvo `POST /api/abc/run`, el recalculo del ABC (guarda una ejecucion nueva por repeticion; su efecto sobre
la clasificacion vigente es idempotente con los mismos datos). Desde la carpeta backend, o dentro del contenedor:

    docker compose exec -T backend python scripts/perf_check.py
    docker compose exec -T backend python scripts/perf_check.py --base-url http://localhost:8000 --reps 5

Termina con codigo 1 si algun maximo supera la meta o algun endpoint responde con error.
"""
import argparse
import statistics
import sys
import time
from datetime import timedelta
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from timeutils import today_lima  # noqa: E402

GOAL_SECONDS = 3.0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-url", default="http://localhost:8000")
    ap.add_argument("--username", default="demo_admin")
    ap.add_argument("--password", default="empresa123")
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--goal", type=float, default=GOAL_SECONDS, help="meta en segundos (por defecto 3)")
    args = ap.parse_args()

    client = httpx.Client(base_url=args.base_url, timeout=60)
    today = today_lima()
    month_start = today.replace(day=1)

    def login():
        return client.post("/api/auth/login", json={"username": args.username, "password": args.password})

    first = login()
    if first.status_code != 200:
        print(f"No se pudo iniciar sesion ({first.status_code}): {first.text}")
        return 2
    headers = {"Authorization": f"Bearer {first.json()['access_token']}"}
    products = client.get("/api/products", headers=headers).json()
    if not products:
        print("La empresa no tiene productos: carga los datos de prueba antes de medir.")
        return 2
    pid = products[0]["id"]

    checks = [
        ("login", "POST", "/api/auth/login", dict(json={"username": args.username, "password": args.password})),
        ("productos", "GET", "/api/products", {}),
        ("movimientos", "GET", "/api/inventory/movements", dict(params={"limit": 50})),
        ("kardex", "GET", f"/api/inventory/kardex/{pid}", {}),
        ("ABC: calculo", "POST", "/api/abc/run", {}),
        ("ABC: reporte (ultima)", "GET", "/api/abc/latest", {}),
        ("parametros SS/ROP", "GET", "/api/parameters", {}),
        ("capital inmovilizado", "GET", "/api/dead-stock", {}),
        ("indicadores", "GET", "/api/dashboard/indicators", {}),
        ("indicadores: historial 12 m", "GET", "/api/dashboard/indicators/history", dict(params={"months": 12})),
        ("reporte inventory xlsx", "GET", "/api/reports/inventory", dict(params={"format": "xlsx"})),
        ("reporte inventory pdf", "GET", "/api/reports/inventory", dict(params={"format": "pdf"})),
        ("reporte reorder xlsx", "GET", "/api/reports/reorder", dict(params={"format": "xlsx"})),
        ("reporte dead-stock xlsx", "GET", "/api/reports/dead-stock", dict(params={"format": "xlsx"})),
        ("reporte indicators pdf", "GET", "/api/reports/indicators", dict(params={"format": "pdf"})),
        ("reporte movements xlsx (366 d)", "GET", "/api/reports/movements", dict(params={
            "format": "xlsx", "date_from": (today - timedelta(days=365)).isoformat(), "date_to": today.isoformat()})),
        ("reporte movements pdf (mes)", "GET", "/api/reports/movements", dict(params={
            "format": "pdf", "date_from": month_start.isoformat(), "date_to": today.isoformat()})),
        ("reporte ABC xlsx", "GET", "/api/abc/latest", None),  # se resuelve con el id de la ultima ejecucion
    ]
    abc_latest = client.get("/api/abc/latest", headers=headers).json()
    if abc_latest:
        run_id = abc_latest["run"]["id"]
        checks[-1] = ("reporte ABC xlsx", "GET", f"/api/abc/runs/{run_id}/export", dict(params={"format": "xlsx"}))
        checks.append(("reporte ABC pdf", "GET", f"/api/abc/runs/{run_id}/export", dict(params={"format": "pdf"})))
    else:
        checks.pop()

    rows, failed = [], False
    for name, method, path, kwargs in checks:
        times, status_ok, size = [], True, 0
        for _ in range(args.reps):
            t0 = time.perf_counter()
            r = client.request(method, path, headers=headers, **kwargs)
            times.append(time.perf_counter() - t0)
            size = len(r.content)
            if r.status_code >= 400:
                status_ok = False
                print(f"  ! {name}: HTTP {r.status_code} {r.text[:200]}")
        med, mx = statistics.median(times), max(times)
        ok = status_ok and mx < args.goal
        failed = failed or not ok
        rows.append((name, f"{method} {path}", med, mx, size, "OK" if ok else "FALLA"))

    w = max(len(r[0]) for r in rows)
    print(f"\nMeta: < {args.goal:g} s | repeticiones: {args.reps} | {args.base_url} | usuario {args.username}")
    print(f"{'Endpoint'.ljust(w)}  {'Mediana (s)':>11}  {'Maximo (s)':>10}  {'Bytes':>9}  Estado")
    print("-" * (w + 45))
    for name, _, med, mx, size, state in rows:
        print(f"{name.ljust(w)}  {med:>11.3f}  {mx:>10.3f}  {size:>9}  {state}")
    print("-" * (w + 45))
    print(f"Maximo global: {max(r[3] for r in rows):.3f} s -> {'CUMPLE la meta' if not failed else 'NO CUMPLE la meta'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
