# API REST

Esta lista se generó desde `http://localhost:8000/openapi.json`, con **75 operaciones** (29/11/2026). Los roles se tomaron de las guardas `require_roles(...)` y `require_superadmin` de cada router.

- **Documentación interactiva:** `http://localhost:8000/docs` (Swagger), con los esquemas completos de entrada y salida.
- **Autenticación:** encabezado `Authorization: Bearer <token>`. El token se obtiene con `POST /api/auth/login`.
- **Aislamiento:** la empresa se toma del token, así que ningún endpoint de empresa recibe `company_id`.
- **Errores comunes:** 401 (sin token o token inválido), 403 (rol sin permiso), 404 (no existe o es de otra empresa) y 422 (validación).

**Abreviaturas de roles**

| Abreviatura | Rol |
|---|---|
| SA | `superadmin` |
| AD | `company_admin` (Administradora) |
| EI | `inventory_manager` (Encargado de inventario) |
| CJ | `company_user` (cajero del POS) |
| Todos | Cualquier usuario autenticado |
| Público | Sin token |

## Autenticación (`/api/auth`)

| Método | Ruta | Roles | Descripción |
|---|---|---|---|
| POST | `/api/auth/login` | Público | Inicio de sesión. Devuelve el JWT, el rol y la empresa (HU-001) |
| GET | `/api/auth/me` | Todos | Datos del usuario actual |
| PUT | `/api/auth/profile` | Todos | Actualiza el perfil propio |
| POST | `/api/auth/avatar` | Todos | Sube la foto de perfil |
| POST | `/api/auth/forgot-password` | Público | Solicita un enlace de recuperación. La respuesta es siempre genérica (HU-003, D-26) |
| POST | `/api/auth/reset-password` | Público | Cambia la contraseña con el token del enlace (HU-003) |

## Panel del superadmin (`/api/admin/companies`)

| Método | Ruta | Roles | Descripción |
|---|---|---|---|
| GET, POST | `/api/admin/companies` | SA | Lista y crea empresas |
| GET, PUT, DELETE | `/api/admin/companies/{company_id}` | SA | Consulta, edita y desactiva una empresa |
| GET, POST | `/api/admin/companies/{company_id}/users` | SA | Usuarios de una empresa |
| PUT, DELETE | `/api/admin/companies/{company_id}/users/{user_id}` | SA | Edita y desactiva un usuario |
| POST | `/api/admin/companies/{company_id}/logo` | SA | Logo de la empresa |
| GET | `/api/admin/companies/stats/summary` | SA | Resumen global |

## Usuarios de la empresa (`/api/company/users`), HU-002

| Método | Ruta | Roles | Descripción |
|---|---|---|---|
| GET, POST | `/api/company/users` | AD | Lista y crea usuarios con rol AD, EI o CJ |
| PUT | `/api/company/users/{user_id}` | AD | Cambia los datos, el rol o el estado |
| POST | `/api/company/users/{user_id}/reset-password` | AD | La administradora asigna una contraseña nueva |

## Catálogo

| Método | Ruta | Roles | Descripción |
|---|---|---|---|
| GET | `/api/products`, `/api/products/{id}` | AD, EI, CJ | Productos |
| POST, PUT, DELETE | `/api/products`, `/api/products/{id}` | AD, EI | Crea y edita productos y los desactiva. El stock no se edita aquí (HU-004) |
| POST | `/api/products/{id}/reactivate` | AD, EI | Reactiva un producto |
| GET | `/api/inventory/categories` | AD, EI, CJ | Categorías y líneas |
| POST, PUT, DELETE | `/api/inventory/categories[/{id}]` | AD, EI | Gestión de categorías (HU-005) |
| GET | `/api/suppliers`, `/api/suppliers/{id}` | AD, EI | Proveedores |
| POST, PUT, DELETE | `/api/suppliers[/{id}]` | AD | Gestión de proveedores y su tiempo de entrega (HU-006) |

## Movimientos, ventas e importación

| Método | Ruta | Roles | Descripción |
|---|---|---|---|
| GET, POST | `/api/inventory/movements` | AD, EI | Lista y registra entradas, salidas y ajustes (HU-008, HU-009) |
| GET | `/api/inventory/kardex/{product_id}` | AD, EI | Kardex con saldo inicial y filtros de fecha (HU-010) |
| GET | `/api/inventory/dashboard` | AD | KPI de ventas del dashboard |
| GET | `/api/inventory/company-info` | AD, EI, CJ | Datos de la empresa del usuario |
| GET, POST | `/api/sales` | AD, CJ | Lista y registra ventas del POS |
| GET | `/api/sales/today`, `/api/sales/cierre`, `/api/sales/{id}` | AD, CJ | Ventas del día, cierre de caja y detalle |
| GET | `/api/imports/sales/template` | AD | Plantilla del historial de ventas |
| POST | `/api/imports/sales/preview` | AD | Valida el archivo y muestra las filas rechazadas (HU-007) |
| GET, POST | `/api/imports/sales` | AD | Lista los lotes y confirma una importación |
| DELETE | `/api/imports/sales/{batch_id}` | AD | Revierte un lote importado |

## Algoritmos de la Tesis

| Método | Ruta | Roles | Descripción |
|---|---|---|---|
| POST | `/api/abc/run` | AD | Recalcula la clasificación ABC (Tabla 35, HU-011 y HU-012) |
| GET | `/api/abc/latest`, `/api/abc/runs`, `/api/abc/runs/{id}` | AD | Última ejecución, historial y detalle con Pareto y exactitud |
| GET | `/api/abc/runs/{id}/export?format=xlsx\|pdf` | AD | Reporte ABC (HU-013) |
| GET, PUT | `/api/settings` | AD | Nivel de servicio, ventana de demanda, historial mínimo y umbral de stock muerto |
| GET | `/api/parameters`, `/api/parameters/{product_id}` | AD, EI | SS y ROP con su expresión numérica (Tabla 36, HU-014 a HU-016) |
| PUT | `/api/parameters/{product_id}` | AD | Ajusta el nivel de servicio del producto |
| POST | `/api/parameters/recalculate` | AD | Recalcula SS y ROP de toda la empresa |
| GET | `/api/alerts`, `/api/alerts/summary` | AD, EI | Alertas y contador de no leídas. EI solo ve las de reposición (HU-017) |
| PUT | `/api/alerts/{id}/read` | AD, EI | Marca una alerta como leída |
| POST | `/api/alerts/read-all` | AD, EI | Marca todas las alertas como leídas |
| GET | `/api/dead-stock?threshold=90\|180\|365` | AD | Análisis en vivo del capital inmovilizado (Tabla 37, HU-018 y HU-019) |
| POST | `/api/dead-stock/run` | AD | Registra una detección y genera las alertas |
| GET | `/api/dead-stock/runs`, `/api/dead-stock/runs/{id}` | AD | Historial de detecciones |

## Dashboard y reportes (Sprint 6)

| Método | Ruta | Roles | Descripción |
|---|---|---|---|
| GET | `/api/dashboard/indicators?month=AAAA-MM` | AD | Los 4 indicadores de la Tabla 3 (D-25), la distribución ABC y los productos por reponer (HU-020) |
| GET | `/api/dashboard/indicators/history?months=1..12` | AD | Evolución mensual de los indicadores |
| GET | `/api/reports/{report}?format=xlsx\|pdf` | AD | Reportes `inventory`, `reorder`, `dead-stock` (`threshold`), `indicators` (`month`) y `movements` (`date_from`, `date_to`, hasta 366 días) (HU-021) |

## Otros

| Método | Ruta | Roles | Descripción |
|---|---|---|---|
| GET | `/` | Público | Mensaje de bienvenida |
| GET | `/health` | Público | Estado del servicio |
