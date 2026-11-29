# Sprint 4: Stock de seguridad y punto de reorden

**Inicio:** 28/11/2026 · **Rama:** `feature/modulos-tesis`

**Historias (Tabla 11, Incremento 4):** HU-014, HU-015 y HU-016. Atiende el riesgo HR-004 (estacionalidad), con la ventana de demanda configurable y el recálculo bajo demanda.

**Objetivo del Sprint:** automatizar el cálculo del stock de seguridad y del punto de reorden, que corresponde al segundo objetivo específico (O.E.2), según el pseudocódigo de la Tabla 36 de la Tesis.

## Decisiones (se registran en `tecnico/decisiones.md`)
- **D-17. Desviación estándar.** Se usa la desviación estándar **muestral** (n − 1) de la demanda diaria. Si hay menos de 2 días, el producto se considera con historial insuficiente.
- **D-18. Días cubiertos e historial.** `días_cubiertos` son los días transcurridos desde la primera venta registrada del producto (de cualquier origen) hasta hoy, en hora de Lima, inclusive, con un tope de `demand_window_days`. La serie de demanda abarca esos días, con valor 0 en los días sin venta. Si `días_cubiertos` < `min_history_days`, el producto es «no calculable: historial insuficiente».
- **D-19. Tiempo de entrega.** Si el producto tiene un tiempo de entrega propio (`lead_time_override_days`), se usa ese. Si no, se usa el `lead_time_days` de su proveedor. Si no hay ninguno, el producto es «no calculable: proveedor sin tiempo de entrega».
- **D-20. Paso 10 de la Tabla 36 (alerta).** En este Sprint solo se marca `needs_reorder` (stock actual ≤ punto de reorden). Los registros de alerta, con su estado de leída o no leída, se crean en el Sprint 5 (HU-017), que se conectará a este mismo punto.

## HU-014. Configuración de nivel de servicio y tiempo de entrega (5 pts)
| Tarea | Detalle |
|---|---|
| T1 | Migración `0006`. Tabla `inventory_parameters`, una fila por producto: `id`, `company_id` (indexado), `product_id` (único, FK con CASCADE), `service_level` (NUMERIC(4,3), nulo, que significa usar el de la empresa), `lead_time_override_days` (INT entre 1 y 365, nulo), y los valores calculados: `service_level_used`, `lead_time_used`, `z_value`, `avg_daily_demand`, `demand_std`, `history_days`, `safety_stock`, `reorder_point` (NUMERIC(12,2)), `status` (`ok`, `insufficient_history` o `no_lead_time`) y `calculated_at`. |
| T2 | `GET /api/settings` y `PUT /api/settings` (solo `company_admin`) leen y modifican `company_settings`. Rangos: `service_level` entre 0.50 y 0.999; `demand_window_days` entre 30 y 730; `min_history_days` entre 7 y 365, y no mayor que `demand_window_days`; `abc_window_days` entre 30 y 730; `dead_stock_days` debe ser 90, 180 o 365. Valores fuera de rango devuelven 422. Al cambiar `service_level`, `demand_window_days` o `min_history_days` se recalculan los parámetros de todos los productos activos. |
| T3 | `PUT /api/parameters/{product_id}` (solo `company_admin`) recibe `service_level` (0.50–0.999, o nulo para usar el de la empresa), `lead_time_override_days` (1–365 o nulo) y `supplier_id` (opcional; mismas validaciones que en productos). Recalcula el producto y devuelve el resultado. |

**Criterios de aceptación:**
- Un nivel de servicio de 0.4 o de 1.0 devuelve 422.
- Al cambiar el nivel de servicio de la empresa cambia el factor Z de los productos que no tienen un nivel propio.
- El tiempo de entrega propio del producto prevalece sobre el del proveedor.
- `inventory_manager` recibe 403 en las escrituras.
- Hay aislamiento entre empresas.

## HU-015 y HU-016. Stock de seguridad y punto de reorden (8 + 8 pts)
| Tarea | Detalle |
|---|---|
| T4 | `backend/services/reorder.py`: función pura `compute_reorder(daily_demand: list[float], lead_time_days, service_level, min_history_days)`, que implementa **literalmente la Tabla 36**. (1) Si no hay historial o los días cubiertos son menos que el mínimo, devuelve el estado `insufficient_history` sin valores. (2–3) Si el tiempo de entrega es nulo o ≤ 0, devuelve `no_lead_time` sin valores. (4–5) Calcula la media y la desviación estándar muestral. (6) z = `NormalDist().inv_cdf(service_level)`. (7) SS = z × σ × √L. (8) ROP = d̄ × L + SS. Devuelve todos los valores, sin redondear internamente; el redondeo a 2 decimales se hace al guardar. No tiene acceso a la base de datos. |
| T5 | `services/reorder_runner.py` con `recalculate_product(db, product)` y `recalculate_company(db, company_id)`. Obtienen la serie con `services/demand.py`, según D-18; determinan el tiempo de entrega según D-19 y el nivel de servicio (el del producto o el de la empresa); llaman a `compute_reorder` y guardan el resultado en `inventory_parameters` con el estado y `needs_reorder`. Los productos no calculables guardan su estado y dejan los valores en nulo, sin estimar nada. |
| T6 | **Disparo automático** (diagrama de secuencia de la Figura 21): después de cada salida que reduce el stock se recalcula el producto afectado, en la misma petición y después de confirmar el movimiento. Esto incluye la venta del POS (cada producto de la venta), la salida por venta y las demás salidas en Inventario, y los ajustes. También se recalcula al importar o revertir un lote (todos los productos del lote) y al cambiar el proveedor de un producto. Si el recálculo falla, la operación principal no debe fallar: se registra el error en el log. |
| T7 | `GET /api/parameters` (`company_admin` e `inventory_manager`) lista los productos activos con código, nombre, proveedor, tiempo de entrega usado, nivel de servicio usado, demanda promedio, desviación, días de historial, SS, ROP, stock actual, `needs_reorder`, estado y fecha de cálculo. Filtros: `status` y `needs_reorder`. `GET /api/parameters/{product_id}` devuelve además las **expresiones numéricas**. Por ejemplo, `SS = 1.645 × 2.14 × √4 = 7.03` y `ROP = (5.00 × 4) + 7.03 = 27.03`. `POST /api/parameters/recalculate` (`company_admin`) recalcula toda la empresa. |
| T8 | Productos: `GET /api/products` incluye `reorder_point` y `needs_reorder`. En `Products.jsx` se agrega la columna «Punto de reorden», y las filas con stock ≤ ROP se destacan en color, según el prototipo de la Figura 24. |
| T9 | Frontend `pages/company/Parameters.jsx` (`/company/parameters`, menú «Stock y reorden»), según el prototipo de la Figura 27. **Sección «Parámetros generales»** (solo la administradora): nivel de servicio, ventana de demanda y mínimo de días, con un botón «Guardar y recalcular». **Tabla de productos** con estado (OK, «Historial insuficiente», «Sin tiempo de entrega»), SS, ROP, stock y un indicador de reposición. **Modal por producto** (solo la administradora): proveedor, tiempo de entrega propio y nivel de servicio propio; en solo lectura, la demanda promedio, la desviación y los días de historial; al guardar, el SS y el ROP con sus expresiones numéricas. El modal advierte cuando el producto no es calculable. El encargado ve la tabla en solo lectura. |

**Pruebas obligatorias de `compute_reorder`, calculadas a mano:**
- Serie [2, 4, 4, 4, 5, 5, 7, 9]: media 5 y desviación muestral 2.138. Con nivel de servicio 0.95 (z = 1.6449) y L = 4: SS = 1.6449 × 2.138 × 2 = 7.03 y ROP = 5 × 4 + 7.03 = 27.03. Ajustar `min_history_days` para que la serie de 8 días sea válida.
- z(0.90) = 1.2816 y z(0.99) = 2.3263, con tolerancia de 1e-3.
- Una serie constante (σ = 0) da SS = 0 y ROP = d̄ × L.
- Historial menor que el mínimo da `insufficient_history`; tiempo de entrega nulo o 0 da `no_lead_time`; una serie de un solo día da `insufficient_history`.

**Criterios de aceptación:**
- Una venta en el POS recalcula el SS y el ROP del producto vendido.
- Una entrada no recalcula, porque no cambia la demanda; pero si el stock vuelve a quedar sobre el ROP, `needs_reorder` cambia a falso. Para eso basta reevaluar `needs_reorder` al registrar cualquier movimiento.
- Los productos sin historial suficiente o sin tiempo de entrega aparecen como no calculables, sin valores inventados.
- El detalle muestra las expresiones numéricas coherentes con los valores guardados.

## Mantenimiento de las pruebas (pendiente de la retro del Sprint 3)
- **T10.** Marcar como `@pytest.mark.slow` las pruebas de volumen, como la importación de 20 000 filas, y declarar el marcador en `pytest.ini`. `pytest -m "not slow"` corre la suite rápida y `pytest` corre la completa. Documentarlo en el README.

## Definition of Done
- Pruebas de cada criterio y pruebas unitarias de `compute_reorder` con resultados calculados a mano.
- `pytest` completo al 100 %.
- `alembic check` sin diferencias.
- `npm run build` correcto.
- Verificación en el navegador de Stock y reorden con los datos de prueba.
- El líder hace el commit tras la revisión.
