# Sprint 5: Retrospectiva

**Fecha:** 29/11/2026

## Qué funcionó
- **Las decisiones de interpretación quedaron fijadas antes de programar** (D-21 a D-24). Se definieron qué cuenta como «última salida», qué pasa con los productos de stock 0, cómo evitar alertas duplicadas y qué umbral de antigüedad usar. Gracias a eso, el desarrollo, QA y el líder llegaron a los mismos resultados.
- **QA recalculó a mano un escenario de 9 productos de punta a punta** con todos los casos límite: la antigüedad exacta de 90 días, la referencia a la primera venta (D-09), la frontera horaria de Lima, el stock 0 y un producto sin movimientos. Coincidió hasta el último decimal.
- **El líder verificó en el navegador el ciclo completo con los datos de prueba:** cálculo manual de MED-001 (152 días, S/ 540.00, 21.77 % del inventario), cambio de umbral, registro de la detección, alerta generada, segunda ejecución sin duplicar la alerta y contador de la campana.

## Qué mejorar
- **La regla para resolver alertas debía considerar el umbral de la ejecución.** Una detección manual con un umbral más alto no debe cerrar alertas que siguen vigentes con el umbral de la empresa. QA lo detectó y se corrigió en el mismo Sprint.
- **Una prueba existente tenía una verificación que siempre se cumplía.** Se reforzó. En las revisiones de QA se seguirá buscando este tipo de verificación débil.

## Pendientes registrados

| Ítem | Origen | Destino |
|---|---|---|
| `dead_stock_records.product_id` sin borrado en cascada. Hoy no tiene efecto, porque los productos se desactivan y no se eliminan. | QA (baja) | Aceptado; se documenta en el modelo de datos |
| Pruebas automáticas del frontend (campana, alertas, capital inmovilizado) | Retros anteriores | Sprint 6 |
