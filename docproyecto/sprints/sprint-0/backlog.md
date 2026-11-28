# Sprint 0: Estabilización e infraestructura

**Inicio:** 28/11/2026 · **Rama:** `feature/modulos-tesis` · **Responsable de planificación:** Líder (Claude)

**Objetivo del Sprint:** dejar una base confiable para construir los módulos de la Tesis:
- migraciones versionadas;
- pruebas automáticas;
- el rol de Encargado de inventario;
- datos de inventario íntegros y aislados por empresa.

## S0-01. Infraestructura

| Tarea | Detalle | Criterio de aceptación |
|---|---|---|
| T1. Alembic | Agregar `alembic` a `requirements.txt`. Crear `backend/alembic.ini` y `backend/migrations/` con `env.py`, que lee `DATABASE_URL` y usa `models.Base.metadata`. Crear la migración `0001_baseline`, equivalente al esquema actual (7 tablas y el enum `user_role`). | En una base vacía, `alembic upgrade head` crea el esquema. En una base creada por `init.sql`, `alembic stamp 0001_baseline` la marca sin cambios. |
| T2. Arranque | Quitar `Base.metadata.create_all` de `main.py`. El contenedor del backend ejecuta `alembic upgrade head` antes de uvicorn, mediante un script `backend/entrypoint.sh` usado desde `docker-compose.yml`. Si la base viene de `init.sql` y no tiene `alembic_version`, el script hace `stamp 0001_baseline` antes del `upgrade`. | `docker compose up --build` desde un volumen nuevo y desde uno existente arranca sin errores. |
| T3. Pruebas | Agregar `pytest` y `httpx` a un nuevo `backend/requirements-dev.txt`. Crear `backend/tests/` con `conftest.py`. La configuración usa la base `imvex_test` en el mismo servidor PostgreSQL (`TEST_DATABASE_URL`), la crea si no existe y aplica las migraciones con Alembic. Debe proveer fixtures `client`, `db`, `company_a`, `company_b`, usuarios por rol y `auth_headers(user)`. Cada prueba deja la base limpia (TRUNCATE entre pruebas). | `docker compose exec backend pytest -q` corre y pasa. |
| T4. Configuración | Crear `.env.example` en la raíz con `DATABASE_URL`, `TEST_DATABASE_URL`, `SECRET_KEY`, `ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `APP_TIMEZONE=America/Lima` y las variables SMTP vacías (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `FRONTEND_URL`). Corregir en el README el nombre de la base (`inventory_system`). | El archivo existe y no contiene secretos reales. |

## S0-02. Rol Encargado de inventario

| Tarea | Detalle | Criterio de aceptación |
|---|---|---|
| T5. Enum | Agregar `inventory_manager` a `UserRole` (`models.py`) y al tipo `user_role` mediante la migración `0002` (`ALTER TYPE user_role ADD VALUE 'inventory_manager'`). Actualizar `init.sql` para volúmenes nuevos. | La migración aplica y se puede crear un usuario con ese rol desde el panel del superadmin. |
| T6. Guardas | En `auth.py`, crear `require_roles(*roles)`, que valida el rol y que el usuario tenga `company_id` (tenant). Reemplazar el `_get_company_id` triplicado por una dependencia común `get_company_id`. Aplicar estos permisos: **productos y categorías**, lectura para `company_admin`, `inventory_manager` y `company_user` (el POS los necesita) y escritura para `company_admin` e `inventory_manager`; **movimientos**, lectura y escritura para `company_admin` e `inventory_manager`; **ventas**, `company_admin` y `company_user`; **dashboard**, `company_admin`; **company-info**, todos los roles de empresa. El superadmin queda fuera de los endpoints de empresa. | Las pruebas por rol devuelven 403 donde corresponde y 200 donde está permitido. |
| T7. Frontend | Las rutas de `App.jsx` para `inventory_manager` son `/company/products`, `/company/categories` y `/company/inventory`. `HomeRedirect` lo envía a `/company/inventory`. `Layout.jsx` le muestra solo esos enlaces. En `Companies.jsx` se puede elegir el rol «Encargado de inventario». | Al iniciar sesión con ese rol se ve solo su menú y no se accede a las otras rutas. |

## S0-03. Integridad de datos y aislamiento

| Tarea | Detalle | Criterio de aceptación |
|---|---|---|
| T8. Validaciones | En `schemas.py`, con `Field(gt=0)`: cantidad de ítems de venta y de movimientos > 0; precios y costos ≥ 0; descuento ≥ 0. Un ajuste (`adjustment`) fija un stock final ≥ 0. | Los valores inválidos devuelven 422. |
| T9. Ventas | En `routers/sales.py`: el precio unitario lo toma el servidor de `product.sale_price`, ignorando el del cliente; las líneas duplicadas del mismo producto se agrupan; los productos se bloquean con `with_for_update()` antes de validar el stock; descuento ≤ subtotal; el producto debe pertenecer a la empresa y estar activo. | Las pruebas de sobreventa, de línea duplicada, de descuento excesivo y de producto de otra empresa son rechazadas, y el stock nunca queda negativo. |
| T10. Movimientos | Bloqueo de fila en `POST /api/inventory/movements`. Una salida no puede dejar stock negativo. El producto debe ser de la empresa. | Prueba: una salida mayor que el stock devuelve 400. |
| T11. Productos | `category_id` debe pertenecer a la empresa del usuario, al crear y al editar. `GET /{id}` devuelve 404 si el producto está inactivo. | Prueba: una categoría de otra empresa devuelve 400 o 404. |
| T12. Hora de Lima | Crear una utilidad `backend/timeutils.py` con `today_lima()` y `lima_day_bounds(date)` basada en `APP_TIMEZONE`. Usarla en `/api/sales/today`, `/api/sales/cierre` y `/api/inventory/dashboard` (ventas de hoy y del mes), filtrando por rango de fechas en UTC en lugar de `func.date`. | Prueba: una venta a las 20:00 hora de Lima (01:00 UTC del día siguiente) cuenta para el día de Lima. |
| T13. Varios | Reemplazar `imghdr` por validación de la firma del archivo (magic bytes de PNG, JPEG, GIF y WEBP) en `routers/auth.py` y `routers/companies.py`. Cambiar `datetime.utcnow()` por `datetime.now(timezone.utc)`. Importar `declarative_base` desde `sqlalchemy.orm`. Validar el `role` en la actualización de usuarios del superadmin (solo los roles de empresa). | Los endpoints de avatar y logo siguen funcionando y las pruebas pasan. |
| T14. Frontend 401 | En `src/api.js`, no redirigir ni recargar cuando la petición que falla con 401 es `/api/auth/login`, para que el error de credenciales se muestre. | En el login, una contraseña incorrecta muestra el mensaje sin recargar la página. |

## Fuera de alcance del Sprint 0
- Funcionalidades nuevas de la Tesis (HU-001 a HU-022).
- Rediseño visual.
- El resto de los hallazgos menores, que quedan registrados en `retro.md`.

## Definition of Done (Tabla 6 de la Tesis, aplicada al Sprint)
- El código está en la rama, sin conflictos.
- Las pruebas unitarias e integradas de lo modificado pasan.
- Funciona en el entorno de Docker Compose.
- Los criterios de aceptación están verificados por QA.
- La documentación está actualizada.
