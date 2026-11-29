# Sprint 2: Movimientos e importación del historial

**Inicio:** 28/11/2026 · **Rama:** `feature/modulos-tesis`

**Historias (Tabla 11, Incremento 2):** HU-007, HU-008 y HU-009. Atiende también el riesgo HR-002 (datos históricos incompletos o inconsistentes).

**Objetivo del Sprint:** que la empresa pueda cargar su historial de ventas sin digitarlo y registrar entradas y salidas con trazabilidad, de modo que la demanda quede disponible para los algoritmos de los Sprints 3 a 5.

## Decisiones de diseño (registradas en `tecnico/decisiones.md`)
- **D-11. Demanda.** La demanda de los algoritmos se calcula con `sale_items` de ventas `completed`. Una venta puede venir de tres orígenes (`sales.source`):
  - `pos`: punto de venta o pantalla de ventas, como hasta ahora.
  - `inventory`: salida por venta registrada en Inventario.
  - `import`: historial importado.
- **D-12. Salidas manuales.** Una salida desde Inventario lleva un motivo (`reason_code`).
  - Con el motivo `venta`, se crea además una venta (`source='inventory'`) con el precio de venta del producto, y el movimiento queda ligado a ella (`reference_id`).
  - Con los motivos `merma`, `uso_interno`, `devolucion_proveedor` u `otro`, solo se descuenta el stock y no cuenta como demanda.
- **D-13. Historial importado.** Se guarda como ventas `source='import'`, sin mover el stock y sin crear movimientos. Se excluye del cierre de caja, de «ventas de hoy» y de los indicadores de ventas del dashboard, porque no es dinero del día. Cada importación queda registrada como un lote que se puede revertir.

## HU-007. Importación del historial de ventas (8 pts)
*Como administradora quiero importar el historial de ventas desde un archivo Excel o CSV para cargar la información previa de la empresa sin digitarla manualmente.*

| Tarea | Detalle |
|---|---|
| T1. Modelo | Migración `0004`. Tabla `sales_imports` con los campos `id`, `company_id`, `user_id`, `filename`, `file_hash` (SHA-256), `rows_total`, `rows_imported`, `rows_rejected`, `status` (`completed` o `reverted`) y `created_at`, con índice por `company_id`. A `sales` se le agregan `source` (VARCHAR(20), NOT NULL, default `'pos'`) e `import_id` (FK a `sales_imports`, nulo). |
| T2. Formato | Columnas, sin distinguir mayúsculas y aceptando con o sin tilde: `fecha` (obligatoria; formatos `dd/mm/aaaa`, `aaaa-mm-dd` o fecha nativa de Excel), `codigo` (obligatoria; código del producto), `cantidad` (obligatoria; entero > 0), `precio_unitario` (opcional; ≥ 0; si falta se usa el precio de venta actual del producto) y `documento` (opcional; número de boleta o nota). Formatos de archivo: `.csv` (UTF-8, separador coma o punto y coma) y `.xlsx`, con un máximo de 5 MB y 20 000 filas. Se agrega `openpyxl` a `requirements.txt`. |
| T3. Validación | Fila por fila, con el número de fila del archivo y el motivo del rechazo: fecha vacía o inválida; fecha futura (según el día de Lima); código vacío o inexistente en la empresa (sin distinguir mayúsculas; producto activo o inactivo); cantidad vacía, no entera o ≤ 0; precio negativo o no numérico; fila duplicada exacta dentro del archivo (la segunda aparición se rechaza). |
| T4. Vista previa | `POST /api/imports/sales/preview` (multipart) devuelve los totales, las primeras 50 filas válidas y todas las rechazadas con su motivo. No guarda nada. |
| T5. Confirmación | `POST /api/imports/sales` (multipart, el mismo archivo) importa solo las filas válidas en una única transacción. Agrupa por (`fecha`, `documento`): las filas con el mismo documento y la misma fecha forman una sola venta, y si no hay documento cada fila es una venta. La fecha de la venta se toma a las 12:00 hora de Lima. Registra el lote. Si el mismo archivo (igual `file_hash`) ya se importó y no se revirtió, responde 409. |
| T6. Lotes | `GET /api/imports/sales` lista los lotes de la empresa. `DELETE /api/imports/sales/{id}` revierte un lote: borra sus ventas importadas y marca el lote como `reverted`. Las ventas `pos` e `inventory` nunca se tocan. |
| T7. Plantilla | `GET /api/imports/sales/template?format=csv` y `?format=xlsx` devuelven una plantilla con los encabezados y una fila de ejemplo. |
| T8. Permisos | Todo lo anterior es exclusivo de `company_admin` y está aislado por empresa. |
| T9. Frontend | Página `pages/company/Import.jsx` en la ruta `/company/import`, con el enlace «Importar historial» en el menú de la administradora. Flujo: descargar la plantilla → elegir el archivo → ver la vista previa (totales y tabla de rechazos con número de fila y motivo) → confirmar → ver el resultado. Debajo, el historial de lotes con la opción «Revertir», que pide confirmación. |

**Criterios de aceptación:**
- Un archivo válido de N filas crea las ventas correspondientes sin cambiar el stock y sin crear movimientos.
- Las filas inválidas se reportan con su número de fila y su motivo, y no se importan.
- La vista previa no guarda nada.
- Importar el mismo archivo dos veces devuelve 409.
- Revertir un lote elimina solo sus ventas.
- Las ventas importadas no aparecen en el cierre de caja ni en «ventas de hoy».
- La administradora de la empresa B no ve ni revierte los lotes de la empresa A.
- Un CSV con punto y coma y un XLSX funcionan.

## HU-008. Registro de entradas de mercadería (5 pts)
*Como encargado de inventario quiero registrar las entradas de mercadería para mantener actualizado el stock disponible de cada producto.*

| Tarea | Detalle |
|---|---|
| T10 | Se agrega `inventory_movements.reason_code` (VARCHAR(30)) en la migración `0004`. Para las entradas, los motivos permitidos son `compra`, `devolucion_cliente`, `stock_inicial` y `otro`. El campo `reason` queda como nota libre opcional (por ejemplo, el número de guía). Los movimientos antiguos sin `reason_code` se muestran como «Sin motivo». El movimiento de stock inicial del Sprint 1 pasa a usar `stock_inicial`. |
| T11 | `GET /api/inventory/movements` admite filtros por `product_id`, `movement_type`, `reason_code`, `date_from` y `date_to` (días de Lima), con paginación (`limit`, por defecto 50 y máximo 200; `offset`). Devuelve `total` e `items`, y cada ítem incluye el nombre del usuario y el código y nombre del producto. Actualizar `Inventory.jsx` y cualquier otra pantalla que use este endpoint al nuevo formato de respuesta. |

**Criterios de aceptación:**
- Una entrada suma al stock y registra el stock anterior y el nuevo, el usuario y el motivo.
- Un motivo de entrada inválido devuelve 422.
- Los filtros y la paginación devuelven solo lo que corresponde, aislado por empresa.

## HU-009. Registro de salidas por venta (5 pts)
*Como encargado de inventario quiero registrar las salidas por venta para que el stock se descuente de forma automática y el historial quede disponible para los cálculos del sistema.*

| Tarea | Detalle |
|---|---|
| T12 | Motivos de salida: `venta`, `merma`, `uso_interno`, `devolucion_proveedor` y `otro`. Una salida con `venta`, en una sola transacción y con bloqueo de fila: valida el stock, crea la venta (`source='inventory'`, un ítem al precio de venta actual, `payment_method='efectivo'` y una nota «Salida por venta registrada en Inventario») y crea el movimiento `out` con `reference_id` igual al id de la venta. Las demás salidas solo crean el movimiento. Los ajustes (`adjustment`) usan el motivo `ajuste_conteo`. |
| T13 | Las ventas del POS siguen creando su movimiento `out`, ahora con `reason_code='venta'`. |
| T14 | Frontend `Inventory.jsx`: el modal de registro tiene pestañas o selector de tipo (Entrada, Salida, Ajuste) y el motivo correspondiente con etiquetas en español. El historial muestra filtros (producto, tipo, motivo y rango de fechas), paginación y las columnas fecha (hora de Lima), producto, tipo, motivo, cantidad, stock anterior, stock nuevo, usuario y nota. |

**Criterios de aceptación:**
- Una salida por venta descuenta el stock, crea la venta ligada y aparece como demanda (un ítem en `sale_items`).
- Una salida por merma descuenta el stock sin crear una venta.
- Una salida mayor que el stock devuelve 400 sin efectos parciales.
- Un motivo de salida inválido devuelve 422.
- El POS sigue funcionando y sus movimientos tienen `reason_code='venta'`.

## Utilidad para los Sprints siguientes
- **T15.** Crear `backend/services/demand.py` con `daily_demand(db, company_id, product_id, date_from, date_to)`, que devuelve la serie diaria de unidades vendidas por día de Lima, con los días sin venta en 0, a partir de `sale_items` de ventas `completed` de cualquier origen. Debe tener pruebas unitarias con ventas `pos`, `inventory` e `import` y con días vacíos. No se expone todavía en la API.

## Definition of Done
- Pruebas de cada criterio de aceptación.
- `pytest` al 100 %.
- `alembic check` sin diferencias.
- `npm run build` correcto.
- Verificación en el navegador de Importar historial y de Inventario.
- El líder hace el commit tras la revisión.
