# Arquitectura del sistema

imvex usa la arquitectura cliente-servidor de tres capas descrita en la Tesis (apartados 3.2.6 y 3.5, Figura 4). Se despliega con Docker Compose.

```
Navegador (React + Vite) ──HTTP/JSON + JWT──▶ API REST (FastAPI + SQLAlchemy) ──SQL──▶ PostgreSQL 15
        capa de presentación                    capa de lógica de negocio            capa de datos
```

## Componentes

| Capa | Tecnología | Ubicación | Responsabilidad |
|---|---|---|---|
| Presentación | React 18, Vite 5, React Router 6, Recharts, lucide-react | `frontend/src` | Pantallas por rol, gráficos (Pareto, indicadores) y descarga de reportes |
| Lógica de negocio | Python 3.11, FastAPI, SQLAlchemy 2, Pandas, APScheduler, openpyxl, reportlab | `backend/` | API REST, autenticación JWT, permisos por rol, algoritmos de inventario, tareas programadas y exportaciones |
| Datos | PostgreSQL 15 | servicio `db` | Persistencia multiempresa. Esquema versionado con Alembic (`backend/migrations`) |
| Despliegue | Docker y Docker Compose | `docker-compose.yml` | Servicios `db`, `backend` y `frontend` |

## Organización del backend

| Carpeta o archivo | Contenido |
|---|---|
| `main.py` | Creación de la aplicación, CORS, registro de routers y arranque y parada del planificador |
| `auth.py` | Tokens JWT, contraseñas con bcrypt, `get_current_user`, `require_roles(...)` y `get_company_id` (aislamiento por empresa) |
| `models.py` y `schemas.py` | Modelos ORM y esquemas Pydantic, con validaciones de rangos y de caracteres |
| `routers/` | Endpoints por módulo: auth, companies (superadmin), users, products, inventory (movimientos, categorías, kardex, dashboard), sales, imports, suppliers, abc, settings, parameters, alerts, dead_stock, dashboard (indicadores) y reports |
| `services/` | Lógica independiente de HTTP. Los algoritmos de la Tesis son **funciones puras** con pruebas unitarias; cada uno tiene un *runner* que lee y guarda en la base de datos |
| `scripts/` | Datos de prueba opcionales (`seed_demo_sales.py`) y medición de desempeño (`perf_check.py`) |
| `migrations/` | Migraciones de Alembic, de `0001` a `0008` |
| `tests/` | Pruebas con pytest sobre la base `imvex_test` |

## Algoritmos de la Tesis

| Tesis | Función pura | Ejecución | Disparadores |
|---|---|---|---|
| Tabla 35, clasificación ABC | `services/abc.py` → `classify_abc` | `abc_runner.run_abc` | Botón «Recalcular» y tarea mensual (día 1, 02:00, hora de Lima) |
| Tabla 36, stock de seguridad y punto de reorden | `services/reorder.py` → `compute_reorder` | `reorder_runner.recalculate_product` y `recalculate_company` | Cada venta, salida, ajuste o importación; cambio de proveedor; recálculo nocturno (02:30) |
| Tabla 37, capital inmovilizado | `services/dead_stock.py` → `detect_dead_stock` | `dead_stock_runner.analyze` y `run_detection` | Análisis en vivo, botón «Registrar detección» y tarea diaria (02:30) |

**Demanda:** `services/demand.py` produce la serie diaria por día de Lima a partir de las ventas completadas de los tres orígenes: punto de venta, salida por venta e historial importado (D-11).

## Seguridad
- **Autenticación:** JWT con HS256 y 8 horas de vigencia. En cada petición se valida que el usuario exista y esté activo, y se toma su rol vigente desde la base de datos.
- **Roles:** `superadmin`, `company_admin` (Administradora), `inventory_manager` (Encargado de inventario) y `company_user` (cajero del POS). La matriz de permisos está en `manual-usuario.md`.
- **Aislamiento multiempresa:** la empresa siempre se obtiene del token y nunca del cuerpo de la petición. Todas las consultas se filtran por `company_id`.
- **Integridad:** validaciones de rangos (cantidades, importes, fechas) y bloqueo de fila al actualizar el stock. Las salidas no pueden dejar stock negativo.
- **Exportaciones:** los textos se escriben siempre como texto, para evitar la inyección de fórmulas en Excel, y se eliminan los caracteres de control.
- **Recuperación de contraseña:** token de un solo uso guardado como hash, con vencimiento de 60 minutos y una respuesta que no revela si la cuenta existe (D-26).

## Tareas programadas (APScheduler, zona America/Lima)

| Tarea | Horario | Acción |
|---|---|---|
| `abc_monthly` | Día 1 de cada mes, 02:00 | Clasificación ABC de cada empresa activa |
| Tarea diaria | Todos los días, 02:30 | Detección de capital inmovilizado con el umbral de la empresa, y recálculo de SS, ROP y alertas |

El planificador se activa con `ENABLE_SCHEDULER=true` y corre dentro del proceso del backend, con un solo worker.
