# Sprint 5: Alertas y capital inmovilizado

**Inicio:** 28/11/2026 · **Rama:** `feature/modulos-tesis`

**Historias (Tabla 11, Incremento 5):** HU-017, HU-018 y HU-019. También incluye el pendiente del Sprint 4: recálculo nocturno de SS y ROP.

**Objetivo del Sprint:**
- generar las alertas de reposición (paso 10 de la Tabla 36);
- detectar y valorizar el capital inmovilizado según el pseudocódigo de la Tabla 37 de la Tesis. Corresponde al tercer objetivo específico (O.E.3).

## Decisiones (se registran en `tecnico/decisiones.md`)
- **D-21. Última salida.** Corresponde a la última **venta** completada del producto, de cualquier origen. Las mermas, los usos internos y los ajustes no cuentan como rotación.
- **D-22. Productos con stock 0.** No se consideran capital inmovilizado, porque no tienen valor detenido. El apartado 3.2.5 calcula el valor como stock × costo unitario. Se excluyen del análisis.
- **D-23. Alertas sin duplicados.** Mientras un producto tenga una alerta **abierta** (`resolved_at` nulo) del mismo tipo, no se crea otra. La alerta de reposición se resuelve sola cuando el stock vuelve a superar el ROP. La de stock muerto se resuelve sola cuando el producto vuelve a venderse o cuando su stock llega a 0.
- **D-24. Umbral de antigüedad.** Se mantiene el valor fijo de **90 días** de antigüedad mínima de la Tabla 37, independiente del umbral de rotación elegido.

## HU-017. Alertas de punto de reorden (5 pts)

| Tarea | Detalle |
|---|---|
| T1 | Migración `0007`. Tabla `alerts` con los campos: `id`; `company_id` (indexado); `product_id` (FK, CASCADE); `alert_type` (`reorder` o `dead_stock`, con CHECK); `message`; `stock_at_alert`; `reorder_point_at_alert` (nulo); `days_without_rotation` (nulo); `immobilized_value` (nulo); `created_at`; `is_read` (por defecto falso); `read_at`; `read_by` (FK a usuarios, nulo); `resolved_at` (nulo). Índice por (`company_id`, `is_read`). |
| T2 | Generación (paso 10 de la Tabla 36). Al final de `recalculate_product` y en cada reevaluación de `needs_reorder` (también después de una entrada): si `status = ok` y stock ≤ ROP, y no hay una alerta `reorder` abierta para el producto, se crea una con un mensaje del tipo «BRA-001 Brasier Push Up T34: stock 12 ≤ punto de reorden 27.42». Si stock > ROP y hay una alerta abierta, se marca como resuelta (`resolved_at`). Igual que en el recálculo, una falla aquí no debe interrumpir la operación principal. |
| T3 | Endpoints `/api/alerts`. `GET /` lista las alertas, con filtros `type`, `status` (`unread`, `read` o `all`) y `include_resolved` (por defecto falso), y paginación. `GET /summary` devuelve `{unread_total, unread_reorder, unread_dead_stock}`. `PUT /{id}/read` marca una alerta como leída. `POST /read-all` acepta un `type` opcional. Permisos: la administradora ve todas las alertas; el **encargado** solo ve las `reorder` (las de stock muerto le devuelven 404 y no se cuentan en su resumen). El cajero recibe 403. Aislado por empresa. |
| T4 | Frontend. Una **campana** en el encabezado o en la barra lateral muestra el contador de alertas no leídas (consulta `/summary` cada 60 s y al navegar), para la administradora y el encargado. Página `pages/company/Alerts.jsx` (`/company/alerts`, menú «Alertas»): pestañas Reposición y Stock muerto (esta última solo para la administradora); filtros «No leídas» y «Todas»; botones «Marcar como leída» y «Marcar todas»; un enlace al producto o al kardex; y una indicación visual de las alertas resueltas. |

**Criterios de aceptación:**
- Una venta que deja el stock en el ROP o por debajo genera **una** alerta de reposición. Una segunda venta mientras la alerta sigue abierta no genera otra.
- Una entrada que deja el stock por encima del ROP resuelve la alerta abierta.
- Los productos no calculables no generan alertas.
- Marcar una alerta como leída registra el usuario y la fecha.
- El encargado no ve las alertas de stock muerto.
- El resumen cuenta solo las alertas no leídas y no resueltas.

## HU-018. Detección de productos sin rotación (8 pts)

| Tarea | Detalle |
|---|---|
| T5 | Migración `0007`. Tabla `dead_stock_runs` con `id`, `company_id`, `user_id` (nulo), `trigger` (`manual` o `scheduled`), `threshold_days`, `executed_at`, `products_count`, `total_immobilized_value` e `inventory_total_value`. Tabla `dead_stock_records` con `id`, `run_id` (CASCADE), `company_id`, `product_id`, `days_without_rotation`, `stock`, `unit_cost`, `immobilized_value` y `last_sale_date` (nulo). Índices por `company_id` y por `run_id`. |
| T6 | `backend/services/dead_stock.py`: función pura `detect_dead_stock(items, threshold_days, today)`, que implementa **literalmente la Tabla 37** con las decisiones D-09, D-21, D-22 y D-24. Cada ítem trae `product_id`, `stock`, `unit_cost`, `first_entry_date`, `first_sale_date` y `last_sale_date`. Pasos: (a) si el stock es ≤ 0, se excluye (D-22). (b) La primera entrada es `first_entry_date` o, si no existe, `first_sale_date` (D-09). Si no hay ninguna, se registra la incidencia «producto sin movimientos registrados» y se continúa. (c) Antigüedad = hoy − primera entrada; si es < 90, se omite. (d) Si no hay última venta, los días sin rotación son la antigüedad; si la hay, son hoy − última venta. (e) Si los días sin rotación son ≥ al umbral, el valor inmovilizado es stock × costo y el producto se agrega a la lista. Devuelve la lista y las incidencias. No accede a la base de datos. |
| T7 | `services/dead_stock_runner.py`. `analyze(db, company_id, threshold)` reúne los datos de los productos **activos** (primera entrada: el primer movimiento `in`; ventas: `sale_items` de ventas `completed`; fechas en día de Lima) y devuelve el análisis sin guardar nada. `run_detection(db, company_id, threshold, trigger, user_id)` guarda la ejecución y sus registros y genera las alertas `dead_stock` sin duplicar (D-23). También resuelve las alertas de los productos que ya no califican. |
| T8 | Endpoints `/api/dead-stock`, solo para `company_admin`. `GET /?threshold=90\|180\|365` devuelve el análisis en vivo (cualquier otro valor da 422; por defecto, `company_settings.dead_stock_days`). `POST /run` registra una detección manual con el umbral indicado. `GET /runs` devuelve el historial. `GET /runs/{id}` devuelve el detalle de una ejecución. |
| T9 | Planificador (APScheduler, el que ya existe): un job **diario a las 02:30 hora de Lima** que, para cada empresa activa, ejecuta `run_detection` con su `dead_stock_days` (`trigger = 'scheduled'`) y, a continuación, `recalculate_company` (el recálculo nocturno de SS, ROP y alertas que quedó pendiente del Sprint 4). Hay una función `run_scheduled_daily(db)` que se puede probar sin el planificador, y una falla en una empresa no detiene a las demás. |

**Pruebas obligatorias de `detect_dead_stock`, calculadas a mano** (con `today` fijo):
- Antigüedad de 89 días: se omite. Antigüedad de 90 días sin ventas y umbral de 90: se incluye con 90 días sin rotación.
- Última venta hace 100 días: entra con umbral 90 y no entra con umbral 180. Última venta hace 89 días: no entra con umbral 90.
- Producto sin entradas, con la primera venta hace 200 días y la última hace 120: se incluye con umbral 90 y 120 días sin rotación (D-09).
- Sin entradas y sin ventas: genera la incidencia y no da error.
- Stock 0: se excluye. El valor es stock × costo, por ejemplo 15 × 12.50 = 187.50.

## HU-019. Valorización del capital inmovilizado (5 pts)

| Tarea | Detalle |
|---|---|
| T10 | El análisis y cada ejecución devuelven `total_immobilized_value`, `inventory_total_value` (la suma de stock × costo de los productos activos con stock > 0), `immobilized_percentage` y `max_days_without_rotation`. El porcentaje es el indicador de la Tabla 3: valor del stock muerto ÷ valor total del inventario × 100. Si el inventario vale 0, el porcentaje es nulo. |
| T11 | Frontend `pages/company/DeadStock.jsx` (`/company/dead-stock`, menú «Capital inmovilizado», solo para la administradora), según el prototipo de la Figura 26. Incluye: tarjetas con el valor total inmovilizado, su porcentaje sobre el inventario y la antigüedad máxima sin rotación; un selector de umbral 90/180/365 que recarga el análisis en vivo; una tabla con código, producto, categoría ABC, días sin rotación, fecha de la última venta, stock, costo y valor inmovilizado; el botón «Registrar detección»; los datos de la última ejecución, indicando si fue manual o automática; y una nota con las incidencias, si las hay. |

**Criterios de aceptación:**
- El valor y el porcentaje coinciden con un cálculo manual.
- Al cambiar el umbral cambia la lista sin guardar nada.
- «Registrar detección» guarda la ejecución y genera alertas sin duplicarlas.
- `inventory_manager` recibe 403.
- Una ejecución de otra empresa devuelve 404.

## Definition of Done
- Pruebas de cada criterio de aceptación y pruebas unitarias de `detect_dead_stock` calculadas a mano.
- `pytest` completo al 100 %. Durante el desarrollo se pueden correr los módulos del Sprint por separado.
- `alembic check` sin diferencias.
- `npm run build` correcto.
- Verificación en el navegador de Alertas y Capital inmovilizado con los datos de prueba.
- El líder hace el commit tras la revisión.
