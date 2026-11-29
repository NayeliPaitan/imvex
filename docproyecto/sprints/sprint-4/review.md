# Sprint 4: Revisión (Sprint Review)

**Fecha:** 28/11/2026 · **Rama:** `feature/modulos-tesis`

**Incremento 4 (Tabla 11):** HU-014, HU-015 y HU-016 completadas (21 puntos). Con este incremento queda cubierto el **segundo objetivo específico (O.E.2)**: el cálculo dinámico del stock de seguridad y del punto de reorden.

## Resultado por historia

| Historia | Resultado | Evidencia principal |
|---|---|---|
| HU-014. Nivel de servicio y tiempo de entrega | Hecha | Parámetros generales de la empresa: nivel de servicio (0.50 a 0.999), ventana de demanda y mínimo de días de historial, con recálculo al guardar. Por producto se pueden fijar el proveedor, un tiempo de entrega propio (prevalece sobre el del proveedor, D-19) y un nivel de servicio propio. Las escrituras son solo de la administradora; el encargado tiene acceso de lectura. |
| HU-015. Stock de seguridad | Hecha | `services/reorder.py` implementa la Tabla 36 al pie de la letra: valida historial y tiempo de entrega, calcula la media y la desviación estándar muestral (D-17), obtiene z con `inv_cdf` y aplica SS = z × σ × √L. Los productos sin historial suficiente o sin tiempo de entrega quedan como «no calculables», sin valores. |
| HU-016. Punto de reorden | Hecha | ROP = d̄ × L + SS. Se recalcula automáticamente en cada venta (POS), salida, ajuste, importación o reversión, y al cambiar el proveedor o su tiempo de entrega, según el diagrama de la Figura 21. Una falla del recálculo no interrumpe la operación principal. La pantalla «Stock y reorden» (Figura 27) muestra las expresiones numéricas. Los productos con stock ≤ ROP se destacan en la tabla de productos (Figura 24). |

## Verificación independiente con los datos de prueba
El líder recalculó **BRA-001** fuera del sistema, con una consulta de solo lectura a la base y las fórmulas de la Tabla 36:

| Dato | Cálculo independiente | Sistema |
|---|---|---|
| Días de historial | 180 (con tope en la ventana) | 180 |
| Demanda promedio diaria | 1.9556 | 1.96 |
| Desviación estándar muestral | 3.1549 | 3.15 |
| z (95 %) | 1.6449 | 1.6449 |
| SS = 1.6449 × 3.1549 × √7 | 13.73 | 13.73 |
| ROP = 1.9556 × 7 + 13.73 | 27.42 | 27.42 |

QA verificó además, de punta a punta por la API, dos escenarios calculados a mano. Coincidieron todos los valores, incluidos el tiempo de entrega propio, el límite de historial igual al mínimo y el cambio del nivel de servicio de la empresa.

## Control de calidad
- **Pruebas del Sprint:** 75 del desarrollo (18 unitarias de `compute_reorder` con valores calculados a mano) y 25 de QA.
- **Defectos:** no hubo de severidad alta ni media. Hubo una observación cosmética: la expresión del ROP muestra 4 decimales en la demanda. Se mantiene así a propósito, porque es la precisión con la que se guarda y la expresión resulta coherente con el valor mostrado.
- **Resultado final:**
  - `630 passed`.
  - `alembic check` sin diferencias (migración `0006_reorder_params`).
  - `npm run build` correcto.

## Datos de prueba en el entorno de desarrollo
Para verificar la pantalla, el desarrollador creó en la empresa demo el proveedor **«Textiles del Sur S.A.C.»** (7 días) y lo asignó a los 4 productos demo. Junto con el lote `DATOS_DE_PRUEBA_demo.csv`, son datos de prueba del entorno local.

## Cambios de modelo (migración 0006)
- `inventory_parameters`: una fila por producto, con los parámetros propios y los valores calculados.
