# Sprint 3: Revisión (Sprint Review)

**Fecha:** 28/11/2026 · **Rama:** `feature/modulos-tesis`

**Incremento 3 (Tabla 11):** HU-006, HU-010, HU-011, HU-012 y HU-013, completadas. Suman 26 puntos. Se incluyeron la relación producto → proveedor (trasladada del Sprint 1) y la reactivación de productos (pendiente del Sprint 1). Con este incremento queda cubierto el **primer objetivo específico (O.E.1)**: la clasificación dinámica ABC.

## Resultado por historia

| Historia | Resultado | Evidencia principal |
|---|---|---|
| HU-006. Proveedores y tiempo de entrega | Hecha | Pantalla Proveedores. El tiempo de entrega va de 1 a 365 días. La razón social es única por empresa y el RUC tiene 11 dígitos. Un proveedor con productos se desactiva en lugar de eliminarse. El producto muestra su proveedor y su tiempo de entrega. El encargado solo tiene lectura. |
| HU-010. Kardex por producto | Hecha | Pantalla Kardex: muestra el saldo inicial, las entradas, las salidas y el saldo de cada fila, y el saldo final en hora de Lima. Se accede desde la tabla de productos. La regla del saldo inicial se corrigió (QA-3) para cualquier combinación de fechas. |
| Reactivación de productos | Hecha | Opción «Ver eliminados» (solo para la administradora) y botón «Reactivar». |
| HU-011. Clasificación ABC | Hecha | `services/abc.py` implementa la Tabla 35 al pie de la letra: valor de consumo, productos sin historial en C, orden descendente, porcentaje acumulado y cortes en 80 % y 95 %. Usa una ventana de 365 días, solo productos activos, ventas de cualquier origen y el costo vigente al momento del cálculo. La categoría vigente aparece en la tabla de productos. La exactitud se calcula frente a la clasificación manual (D-16). |
| HU-012. Recálculo periódico | Hecha | Botón «Recalcular» y una tarea mensual (APScheduler, el día 1 a las 02:00, hora de Lima) para cada empresa activa. Cada ejecución queda en el historial como manual o automática. |
| HU-013. Reporte exportable | Hecha | Pantalla Clasificación ABC: tarjetas por categoría, tarjeta de exactitud, curva de Pareto con cortes en 80 % y 95 %, detalle con los productos «Sin historial: revisar» e historial de ejecuciones. Exporta a Excel (hojas Resumen y Detalle) y a PDF (A4, paginado). |

## Verificación con datos de prueba (navegador y API)
Se cargó el lote `DATOS_DE_PRUEBA_demo.csv` (244 ventas en 12 meses, identificadas como datos de prueba y reversibles) y se ejecutó «Recalcular». La aritmética se verificó a mano:

| Producto | Unidades × costo | Valor de consumo | % acumulado | Categoría |
|---|---|---|---|---|
| BRA-001 | 731 × 12.00 | 8,772.00 | 57.00 | A |
| FAJ-001 | 96 × 35.00 | 3,360.00 | 78.84 | A |
| TRU-001 | 357 × 8.00 | 2,856.00 | 97.40 | C |
| MED-001 | 89 × 4.50 | 400.50 | 100.00 | C |

El valor total es S/ 15,388.50. Las exportaciones a Excel y PDF se descargaron correctamente.

**Observación para los autores:** según el pseudocódigo literal de la Tabla 35, TRU-001 queda en C porque su propio acumulado (97.40 %) supera el 95 %. Con la lectura habitual del método ABC, que usa el acumulado previo al producto (78.84 %), quedaría en B. La implementación sigue la Tesis. El detalle está en `retro.md`.

## Control de calidad
- **Desarrollo:** 90 pruebas nuevas, entre ellas pruebas unitarias de `classify_abc` con resultados calculados a mano.
- **QA:** 46 pruebas adicionales. Recalculó a mano, a través de la API, los escenarios 500/300/100/60/40 (resultado A, A, B, C, C) y 70/30 con un producto sin ventas. Encontró 3 defectos, todos corregidos:
  - **QA-1:** inyección de fórmulas en el Excel. Ahora los textos se escriben siempre como texto.
  - **QA-2:** los caracteres de control provocaban un error 500 al exportar. Ahora se rechazan al ingresar los datos y se limpian al exportar.
  - **QA-3:** el saldo inicial del kardex era incorrecto cuando solo se indicaba la fecha final.
- **Resultado final:**
  - `530 passed`.
  - `alembic check` no encuentra diferencias (migración `0005_suppliers_abc`).
  - `npm run build` termina correctamente.

## Cambios de modelo (migración 0005)
- `suppliers`.
- `products.supplier_id`.
- `company_settings`, con los parámetros por empresa para los Sprints 4 y 5.
- `abc_runs`.
- `abc_classifications`.
