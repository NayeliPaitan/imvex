# Sprint 2: Revisión (Sprint Review)

**Fecha:** 28/11/2026 · **Rama:** `feature/modulos-tesis`

**Incremento 2 (Tabla 11):** HU-007, HU-008 y HU-009 completadas, 18 puntos. Se atendió el riesgo HR-002.

## Resultado por historia

| Historia | Resultado | Evidencia principal |
|---|---|---|
| HU-007. Importación del historial de ventas | Hecha | Admite CSV (separados por coma o por punto y coma) y XLSX, con un máximo de 5 MB y 20 000 filas. La vista previa no guarda nada y reporta cada fila rechazada con su número y motivo: fecha inválida, futura o anterior al 2000; código inexistente; cantidad no válida; precio no válido; fila duplicada; importe demasiado grande. Las filas con el mismo documento y fecha forman una sola venta. La importación no modifica el stock. Cada carga queda como un lote reversible, y no se permite importar dos veces el mismo archivo (se verifica por su contenido). Hay plantillas CSV y XLSX. La funcionalidad es exclusiva de la administradora. |
| HU-008. Entradas de mercadería | Hecha | Cada entrada lleva un motivo (compra, devolución de cliente, stock inicial u otro) y una nota libre. El historial de movimientos tiene filtros por producto, tipo, motivo y rango de fechas en hora de Lima, y paginación. Cada movimiento muestra el usuario y el producto. |
| HU-009. Salidas por venta | Hecha | Una salida con motivo «venta» crea la venta ligada (`source='inventory'`), así que cuenta como demanda. La merma, el uso interno y la devolución al proveedor solo descuentan stock. Una salida mayor que el stock se rechaza sin efectos parciales. Los movimientos del POS se registran con el motivo «venta». |
| T15. Demanda diaria | Hecha | `backend/services/demand.py` devuelve la serie diaria por día de Lima, con 0 en los días sin venta, a partir de las ventas del POS, de las salidas por venta y del historial importado. Será la base de los Sprints 3 a 5. |

## Control de calidad
- **Desarrollo:** 55 pruebas nuevas.
- **QA:** agregó 33 pruebas y encontró 3 defectos, todos corregidos:
  - DEF-1: el desborde del importe en la importación.
  - DEF-2: cantidades sin límite superior.
  - DEF-3: el desborde del stock.
- **Revisión del líder:**
  - Una salida por venta exige que el producto esté activo.
  - La lista de ventas excluye por defecto el historial importado.
- **Resultado final:** `374 passed`. `alembic check` sin diferencias, con la migración `0004_reason_code_sales_import`. `npm run build` correcto.
- **Verificación en el navegador como administradora:** se probó un archivo de 7 filas (4 válidas y 3 inválidas).
  - La vista previa mostró las 3 filas rechazadas con su número y motivo, y agrupó las ventas por documento. Una fila sin precio tomó el precio actual del producto.
  - La confirmación creó 3 ventas con totales correctos (S/ 150, S/ 36 y S/ 50), sin cambios de stock y sin movimientos.
  - La reversión dejó la base demo como estaba.
  - El modal de Inventario mostró los tipos de movimiento y los motivos.

## Cambios de modelo (migración 0004)
- Nueva tabla `sales_imports` (lotes de importación).
- `sales.source` y `sales.import_id`.
- `inventory_movements.reason_code`, con rellenado de los motivos en los movimientos anteriores.
