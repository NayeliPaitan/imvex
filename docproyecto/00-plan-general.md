# Plan: módulos de la Tesis en imvex (Sprints 0 a 6)

## Contexto
El sistema **imvex** (FastAPI + SQLAlchemy + PostgreSQL 15 + React 18/Vite + Docker; repositorio `NayeliPaitan/imvex`, rama `main`, sin cambios pendientes) ya tiene:
- el panel del superadmin (empresas y usuarios);
- ventas con POS;
- un inventario básico multiempresa: productos, categorías, movimientos de entrada, salida y ajuste, y un dashboard de ventas.

Falta todo lo que planifica `Tesis.docx`, Capítulo IV:
- 22 historias de usuario (Tabla 11);
- el modelo de datos de 9 entidades (Tabla 34);
- los 3 algoritmos (Tablas 35 a 37);
- los 6 prototipos (apartado 4.4.4);
- los 4 indicadores de la Tabla 3.

El objetivo es construirlo **por empresa** (multitenant, filtrado por `company_id` del JWT) siguiendo los incrementos de la Tabla 11, y documentarlo todo en `imvex/docproyecto/`.

**Decisiones confirmadas por el usuario:**
1. Rol nuevo `inventory_manager` (Encargado de inventario). `company_admin` es la Administradora y `company_user` sigue siendo el cajero del POS.
2. HU-003 se resuelve con correo SMTP y un token de un solo uso. Sin SMTP configurado, el enlace se escribe en el log del backend.
3. Rama `feature/modulos-tesis` con commits locales por historia o Sprint, **sin push**.
4. Sprint 0 de estabilización para corregir los errores que afectan la integridad de los datos.

## Equipo y flujo de trabajo
| Rol | Quién | Responsabilidad |
|---|---|---|
| Líder / PO técnico | Claude (Opus) | Planifica cada Sprint, redacta el Sprint Backlog, decide el diseño, revisa el diff de cada historia, aprueba o devuelve, redacta la review y la retrospectiva |
| Desarrollador | Subagente `general-purpose` con modelo **sonnet** | Implementa las historias del Sprint en el backend y el frontend según la especificación del líder |
| QA | Subagente `general-purpose` con modelo **sonnet** | Escribe y ejecuta las pruebas (pytest y API), verifica los criterios de aceptación y la DoD (Tabla 6), y reporta defectos con archivo:línea |
| Investigador | Subagente `Explore` con modelo **haiku** | Lee código y documentos (Tesis, archivos del repo) y responde preguntas puntuales del líder o del desarrollador |

**Ciclo de cada Sprint:**
1. El líder escribe `docproyecto/sprints/sprint-N/backlog.md`: historias, tareas, criterios de aceptación y archivos.
2. El desarrollador implementa.
3. QA prueba y reporta.
4. El desarrollador corrige.
5. El líder revisa el diff.
6. Se hace el commit en la rama.
7. El líder escribe `review.md` y `retro.md`.

Al cierre de cada Sprint aviso al usuario con un resumen antes de seguir con el siguiente.

## Decisiones técnicas del líder
- **Nombres:** se mantienen las tablas existentes en inglés (`products`, `categories`, `inventory_movements`, `users`, `sales`/`sale_items`). Las nuevas siguen el mismo estilo: `suppliers`, `abc_classifications`, `inventory_parameters`, `dead_stock_records`, `alerts`, `password_reset_tokens` y `company_settings`.
  - Todas llevan `company_id` con índice.
  - La equivalencia con la Tabla 34 se documenta en `docproyecto/tecnico/mapeo-tesis-codigo.md`.
- **Migraciones:** se introduce **Alembic**, con una línea base equivalente a `init.sql` y migraciones por Sprint. Hoy `create_all` no altera las tablas existentes. Se conservan `init.sql` (para volúmenes nuevos) y los datos demo.
- **Demanda para los algoritmos:** viene de las ventas reales (`sale_items` de ventas `completed`) más el historial importado.
  - El historial importado (HU-007) se guarda en `sales` con `source='import'` y **no** mueve stock ni crea movimientos.
  - La serie diaria rellena con 0 los días sin venta, dentro de una ventana configurable (riesgo HR-004).
- **Algoritmos:** se implementan **literalmente** según el pseudocódigo, en `backend/services/` (sin I/O, con pruebas unitarias):
  - ABC con Pandas: umbrales de 80 % y 95 %; los productos sin ventas van a C y quedan marcados para revisión.
  - SS = Z·σd·√L y ROP = d̄·L + SS. Z se obtiene con `statistics.NormalDist().inv_cdf`, de la biblioteca estándar. El cálculo se ejecuta al registrar cada salida y, si stock ≤ ROP, genera una alerta de reposición. Sin historial suficiente o sin lead time, el producto queda «no calculable».
  - Capital inmovilizado con umbrales de 90, 180 y 365 días. Excluye los productos con menos de 90 días de antigüedad. Si un producto no tiene salidas, se toma como referencia su primera entrada; si no tiene ninguna entrada, se usa como fallback la fecha de su primera venta importada (adaptación documentada). Genera una alerta de stock muerto.
- **Valores por defecto que no fija la Tesis:** se eligen para la implementación, son configurables por empresa en `company_settings` y quedan documentados como decisión de implementación.
  - Nivel de servicio: 95 %.
  - Ventana de demanda: 180 días.
  - Mínimo de días de historial: 30.
  - Umbral de stock muerto: 90 días.
- **Recálculo periódico del ABC (HU-012):** botón «Recalcular» más un job mensual con **APScheduler** dentro del backend.
- **Reportes (HU-013, HU-021):** se generan en el backend, en Excel con `openpyxl` y en PDF con `reportlab`.
- **Indicadores del dashboard (Tabla 3):**
  - Rotación de inventario.
  - Exactitud del ABC: compara con una clasificación manual previa, guardada en un nuevo campo `products.manual_abc` que llena la administradora.
  - Porcentaje de capital inmovilizado.
  - Porcentaje de quiebres: eventos en que el stock llega a 0 sobre el total de ventas del periodo.
- **Frontend:** reutiliza `Layout` con `theme-company`, las clases de `src/index.css`, `useToast` y `recharts`. Se agrega la capa `src/services/` solo para los módulos nuevos. HU-022 se cubre con media queries responsivas en `index.css` y el layout.
- **Pruebas:** pytest con FastAPI `TestClient` contra un PostgreSQL de prueba en Docker (base `imvex_test`).
  - Los algoritmos se prueban con datos de valores esperados conocidos.
  - Se mide la meta de menos de 3 s por endpoint (apartado 3.3.3 y Tabla 6).

## Sprints (orden de la Tabla 11, adaptado a lo que ya existe)
| Sprint | Contenido | Archivos principales |
|---|---|---|
| **0. Estabilización e infraestructura** | Rama; Alembic con línea base; infraestructura de pytest; `.env.example`. Correcciones: cantidades y precios > 0, sin descuento mayor al total, precio tomado del producto en el servidor, bloqueo de fila (`with_for_update`) y líneas duplicadas en las ventas, `category_id` validado por empresa, día en hora de Lima (`LIMA_TZ`), el login no redirige al recibir 401, `imghdr` reemplazado. Rol `inventory_manager` con guardas `require_roles(...)`. | `backend/auth.py`, `routers/sales.py`, `routers/products.py`, `routers/inventory.py`, `models.py`, `schemas.py`, `frontend/src/api.js`, `App.jsx` |
| **1. Seguridad y catálogo** | HU-001: verificación y endurecimiento del JWT. HU-002: la administradora gestiona usuarios y roles de su empresa. HU-004: producto con proveedor y `manual_abc`, sin editar el stock directamente. HU-005: categoría con «línea» y edición. | `routers/auth.py`, nuevo `routers/users.py`, `pages/company/Users.jsx`, `Products.jsx`, `Categories.jsx` |
| **2. Movimientos e importación** | HU-007: importación de Excel/CSV con reporte de filas rechazadas (HR-002). HU-008 y HU-009: entradas y salidas validadas, salida ligada a venta. | nuevo `services/import_service.py`, `routers/imports.py`, `pages/company/Import.jsx`, `Inventory.jsx` |
| **3. Proveedores, kardex y ABC** | HU-006: proveedores con lead time. HU-010: kardex por producto con saldo y filtros de fecha. HU-011 a HU-013: algoritmo ABC, recálculo manual y mensual, reporte con curva de Pareto y exportación. | `services/abc.py`, `routers/suppliers.py`, `routers/abc.py`, `pages/company/Suppliers.jsx`, `Kardex.jsx`, `AbcReport.jsx` |
| **4. Stock de seguridad y punto de reorden** | HU-014: parámetros por producto y por empresa. HU-015 y HU-016: SS y ROP, con el disparo al registrar salidas y la muestra de la expresión numérica (prototipo de la Figura 27). | `services/reorder.py`, `routers/parameters.py`, `pages/company/Parameters.jsx` |
| **5. Alertas y capital inmovilizado** | HU-017: alertas de reposición con estado leída o no leída y contador en el layout. HU-018 y HU-019: detección con umbral de 90, 180 o 365 días y valorización (prototipo de la Figura 26). | `services/dead_stock.py`, `routers/alerts.py`, `routers/dead_stock.py`, `pages/company/Alerts.jsx`, `DeadStock.jsx` |
| **6. Dashboard, reportes, acceso y cierre** | HU-003: recuperación por SMTP. HU-020: dashboard con los 4 indicadores, distribución ABC y alertas (Figura 23). HU-021: reportes PDF y Excel. HU-022: diseño responsivo. Docker Compose verificado. Matriz de pruebas ISO 25010, manual de usuario y documentación técnica. | `routers/reports.py`, `services/indicators.py`, `pages/company/Dashboard.jsx`, `ForgotPassword.jsx`, `ResetPassword.jsx`, `index.css` |

## Documentación en `imvex/docproyecto/`
- `README.md`: índice.
- `00-plan-general.md`: este plan.
- `product-backlog.md`: HU y HR con puntos, según la Tabla 26.
- `sprints/sprint-N/` con `backlog.md`, `review.md` y `retro.md`.
- `pruebas/matriz-casos-iso25010.md`.
- `tecnico/`:
  - `arquitectura.md`
  - `mapeo-tesis-codigo.md`
  - `modelo-datos.md`
  - `api.md`: endpoints, a partir de `/docs`.
  - `despliegue.md`
  - `decisiones.md`: valores por defecto y adaptaciones.
- `manual-usuario.md`: por rol.

No se redactarán actas firmadas ni se inventarán resultados. Las fechas registradas serán las reales de ejecución.

## Verificación
- Por Sprint:
  - `docker compose up --build` levanta los servicios y `alembic upgrade head` corre sin errores.
  - `pytest` pasa al 100 %.
  - QA ejecuta los criterios de aceptación contra la API con las cuentas demo, más un usuario `inventory_manager` de prueba.
  - Se revisa que no haya fugas entre empresas, con dos empresas de prueba.
- Algoritmos: casos con resultado conocido.
  - ABC: los cortes del 80 % y del 95 %, y los productos sin ventas en C.
  - SS y ROP: comparación contra un cálculo manual con Z = 1.645 al 95 %.
  - Stock muerto: los casos límite de antigüedad menor de 90 días, sin salidas y sin movimientos.
- Frontend: QA recorre las pantallas en el navegador (escritorio y móvil) y verifica que la compilación (`npm run build`) funcione.
- Al cerrar el Sprint 6: matriz ISO 25010 completa, tiempo de respuesta menor de 3 s con los datos demo y el manual actualizado.

## Riesgos y supuestos
- **Docker Desktop:** debe estar corriendo; lo verifico al empezar.
- **SMTP:** lo configuran ustedes en `.env`; mientras tanto se usa el fallback al log.
- **Datos reales:** no hay historial real de la empresa, así que se crearán datos demo de ventas para probar los algoritmos, identificados como datos de prueba.
- **Versiones locales:** Python 3.14 y Node 26 difieren de las imágenes de Docker (3.11 y 20). Todo se ejecuta dentro de Docker.
