# Sprint 3: Proveedores, kardex y clasificación ABC

**Inicio:** 28/11/2026 · **Rama:** `feature/modulos-tesis`

**Historias (Tabla 11, Incremento 3):** HU-006, HU-010, HU-011, HU-012 y HU-013. Se agregan la relación producto → proveedor (trasladada del Sprint 1) y la reactivación de productos (pendiente del Sprint 1).

**Objetivo del Sprint:**
- registrar proveedores con tiempo de entrega;
- consultar la trazabilidad por producto (kardex);
- automatizar la clasificación dinámica ABC (primer objetivo específico, O.E.1) según el pseudocódigo de la Tabla 35 de la Tesis.

## Decisiones (se registran en `tecnico/decisiones.md`)
- **D-14. Periodo del ABC.** La ventana de cálculo es de 365 días hasta el día de hoy (hora de Lima). Se puede configurar por empresa en `company_settings.abc_window_days`. Los umbrales son los de la Tesis: A hasta el 80 % acumulado, B hasta el 95 % y C el resto.
- **D-15. Historial de ejecuciones.** Cada clasificación se guarda como una ejecución (`abc_runs`) con su detalle (`abc_classifications`). La clasificación vigente de cada producto es la de la última ejecución.
- **D-16. Exactitud de la clasificación ABC** (indicador de la Tabla 3). Fórmula: productos cuya categoría automática coincide con su `manual_abc` ÷ productos que tienen `manual_abc` registrada × 100. Si ningún producto tiene clasificación manual, el indicador se muestra como «sin datos».

## HU-006. Proveedores y tiempo de entrega (3 pts)
| Tarea | Detalle |
|---|---|
| T1 | Migración `0005`. Tabla `suppliers` con `id`, `company_id` (FK, CASCADE, indexado), `name` (razón social, obligatoria), `ruc` (opcional, 11 dígitos), `contact_name`, `phone`, `email`, `lead_time_days` (INT entre 1 y 365, obligatorio), `is_active` y `created_at`. La razón social es única por empresa sin distinguir mayúsculas (409). Se agrega `products.supplier_id` (FK nula). |
| T2 | `backend/routers/suppliers.py` en `/api/suppliers`. Lectura para `company_admin` e `inventory_manager`; escritura (crear, editar, desactivar o reactivar) solo para `company_admin`. Un proveedor con productos activos no se elimina físicamente: se desactiva. Aislado por empresa. |
| T3 | Productos: `supplier_id` en la creación y la edición, validado contra la empresa y contra proveedores activos (400 si no cumple). El listado incluye el nombre y el tiempo de entrega del proveedor. |
| T4 | Frontend: página `pages/company/Suppliers.jsx` (`/company/suppliers`, menú «Proveedores») con tabla, modal de creación y edición, y activar o desactivar. En `Products.jsx`, selector de proveedor en el formulario y columna «Proveedor». |

**Criterios de aceptación:**
- Al crear un proveedor con tiempo de entrega de 0 o mayor que 365 se obtiene 422.
- Un nombre duplicado devuelve 409.
- El proveedor de otra empresa no se ve y no puede asignarse a un producto.
- `inventory_manager` lee pero no escribe (403).
- Un producto muestra su proveedor.

## HU-010. Kardex por producto (5 pts)
| Tarea | Detalle |
|---|---|
| T5 | `GET /api/inventory/kardex/{product_id}?date_from&date_to` (días de Lima, opcionales), para `company_admin` e `inventory_manager`. Responde con los datos del producto, el `saldo_inicial`, las filas en orden cronológico ascendente y el `saldo_final`. Cada fila trae fecha, tipo, motivo, documento o referencia (id de venta), entrada, salida, saldo, usuario y nota. El saldo inicial es el `previous_stock` del primer movimiento del rango. Si no hay movimientos en el rango, es el `new_stock` del último movimiento anterior. Si el producto no tiene movimientos, es su stock actual. |
| T6 | Frontend: página `pages/company/Kardex.jsx` (`/company/kardex`, menú «Kardex», para la administradora y el encargado), con selector de producto, rango de fechas y una tabla de entradas, salidas y saldo. Desde la tabla de productos se puede abrir el kardex del producto. |

**Criterios de aceptación:**
- La suma de entradas menos salidas sobre el saldo inicial da el saldo final.
- Un ajuste aparece con el saldo que fija.
- El rango de fechas se aplica en hora de Lima.
- Un producto de otra empresa devuelve 404.

## Pendiente del Sprint 1: reactivación de productos
| Tarea | Detalle |
|---|---|
| T7 | `GET /api/products?include_inactive=true` (solo `company_admin`) incluye los eliminados con `is_active`. `POST /api/products/{id}/reactivate` (`company_admin` e `inventory_manager`) los reactiva. En `Products.jsx`, un interruptor «Ver eliminados» muestra los inactivos con el botón «Reactivar». |

## HU-011. Clasificación automática ABC (8 pts)
| Tarea | Detalle |
|---|---|
| T8 | Migración `0005`. Tabla `company_settings` con `company_id` (PK y FK), `abc_window_days` (365), `service_level` (0.95), `demand_window_days` (180), `min_history_days` (30) y `dead_stock_days` (90). Estos últimos se usarán en los Sprints 4 y 5. Se crea con los valores por defecto cuando no existe. Tablas `abc_runs` (`id`, `company_id`, `user_id` nulo, `trigger` con los valores `manual` o `scheduled`, `executed_at`, `date_from`, `date_to`, `products_count`, `total_consumption_value`) y `abc_classifications` (`id`, `run_id` FK con CASCADE, `company_id`, `product_id`, `units_sold`, `unit_cost`, `consumption_value`, `percentage`, `cumulative_percentage`, `category` CHAR(1), `no_history` BOOL). Índices por `company_id` y por `run_id`. |
| T9 | `backend/services/abc.py`: función pura `classify_abc(items)` con Pandas, que implementa **literalmente la Tabla 35**. (1) valor de consumo = cantidad vendida × costo unitario. (2) Separa los productos con valor > 0 de los productos con valor = 0. (3) Los productos sin historial reciben porcentaje acumulado 0, categoría C y la marca `no_history`. (4) Si ninguno tiene ventas, devuelve todos en C con la marca y una incidencia. (5) Ordena de forma descendente por valor. (6) Calcula el total. (7–8) Acumula y asigna A si el acumulado es ≤ 80, B si es ≤ 95 y C en otro caso. Además calcula el porcentaje individual. Sin acceso a base de datos. |
| T10 | Ejecución: `services/abc_runner.py` con `run_abc(db, company_id, trigger, user_id)`. Toma los productos **activos** de la empresa, las unidades vendidas en la ventana (`sale_items` de ventas `completed` de cualquier origen, por día de Lima) y el costo unitario actual. Llama a `classify_abc` y guarda la ejecución y su detalle en una sola transacción. |
| T11 | Endpoints `/api/abc`. `POST /run`: ejecución manual, solo `company_admin`. `GET /latest`: la última ejecución con su resumen por categoría (cantidad de productos, valor y % del valor), la exactitud según D-16 y el detalle ordenado; para `company_admin`. `GET /runs`: historial de ejecuciones. `GET /runs/{id}`: el detalle de una ejecución. |
| T12 | Productos: `GET /api/products` incluye `abc_category` (de la última ejecución, o nulo). En `Products.jsx` se agrega la columna «ABC» con un badge, como en el prototipo de la Figura 24. |

**Pruebas obligatorias de `classify_abc`, con resultados calculados a mano:**
- Los cortes exactos en el 80 % y en el 95 %: un producto que llega justo al 80 % acumulado es A, y uno que pasa de 80 es B.
- Los productos sin ventas van a C con la marca `no_history`.
- Si ningún producto tiene ventas, todos van a C.
- Casos límite que resultan de **seguir literalmente el pseudocódigo de la Tabla 35**. La categoría se asigna por el porcentaje acumulado del propio producto, incluido su valor.
  - Con un solo producto con ventas, su acumulado es 100 %, así que queda en C.
  - Con dos productos que concentran el 90 % y el 10 %, el primero queda en B, porque su acumulado de 90 supera 80.

  Se implementa tal como lo especifica la Tesis. Cada prueba documenta este comportamiento y la `review.md` lo registra como observación para los autores.
- Con empates de valor, el orden debe ser estable, desempatando por id.

## HU-012. Recálculo periódico (5 pts)
| Tarea | Detalle |
|---|---|
| T13 | APScheduler (`BackgroundScheduler`, zona `America/Lima`): un job mensual el día 1 a las 02:00 ejecuta `run_abc(..., trigger='scheduled')` para cada empresa activa. Se activa con la variable `ENABLE_SCHEDULER` (true en `docker-compose`, false en las pruebas). Se inicia en el evento de arranque de FastAPI y se detiene al apagar. Una función `run_scheduled_abc(db)` se puede probar sin el planificador. |
| T14 | El reporte indica la fecha de la última ejecución y si fue manual o automática. |

**Criterios de aceptación:**
- `run_scheduled_abc` crea una ejecución `scheduled` por cada empresa activa y ninguna para las inactivas.
- El job queda registrado con su disparador mensual (se prueba inspeccionando el planificador en una prueba).

## HU-013. Reporte exportable de clasificación ABC (5 pts)
| Tarea | Detalle |
|---|---|
| T15 | `GET /api/abc/runs/{id}/export?format=xlsx\|pdf` (solo `company_admin`). El Excel, hecho con `openpyxl`, tiene la hoja «Resumen» (empresa, fecha, ventana, totales por categoría y exactitud) y la hoja «Detalle» (posición, código, producto, unidades, costo, valor de consumo, % individual, % acumulado, categoría, clasificación manual y si coincide). El PDF, hecho con `reportlab` (se agrega a `requirements.txt`), contiene lo mismo en A4: título, resumen y tabla de detalle paginada. |
| T16 | Frontend: página `pages/company/AbcReport.jsx` (`/company/abc`, menú «Clasificación ABC», solo para la administradora), según el prototipo de la Figura 25. Incluye: tarjetas por categoría (productos y % del valor), tarjeta de exactitud, **curva de Pareto** con Recharts (barras del valor de consumo y una línea del % acumulado, con líneas de referencia en 80 % y 95 %), tabla de detalle con las filas sin historial marcadas «Sin historial: revisar», botón «Recalcular», botones «Exportar Excel» y «Exportar PDF», e historial de ejecuciones. |

**Criterios de aceptación:**
- El Excel y el PDF se descargan y contienen el resumen y el detalle de la ejecución pedida.
- Una ejecución de otra empresa devuelve 404.
- `inventory_manager` recibe 403 en el reporte y la exportación.

## Datos de demostración
- **T17.** Script `backend/scripts/seed_demo_sales.py` que, solo en la empresa demo y si se ejecuta a mano, crea un **lote importado de ventas de prueba** con 12 meses de historial para los 4 productos demo, con demanda variada y un producto sin ventas recientes. Usa el mismo mecanismo de importación por lotes, así que se puede revertir desde la pantalla «Importar historial». El nombre del archivo es `DATOS_DE_PRUEBA_demo.csv`, y así queda identificado como dato de prueba. Documentar en el README cómo ejecutarlo. **No se ejecuta automáticamente.**

## Definition of Done
- Pruebas de cada criterio de aceptación, y pruebas unitarias de `classify_abc` con resultados calculados a mano.
- `pytest` al 100 %.
- `alembic check` sin diferencias.
- `npm run build` correcto.
- Verificación en el navegador de Proveedores, Kardex y Clasificación ABC (con datos de prueba).
- El líder hace el commit tras la revisión.
