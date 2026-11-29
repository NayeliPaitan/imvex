# Sprint 2: Retrospectiva

**Fecha:** 28/11/2026

## Qué funcionó
- **Decidir el diseño de la demanda antes de programar** (decisiones D-11 a D-13). Que el motivo «venta» de una salida cree la venta ligada evitó una inconsistencia entre el inventario y los datos que usarán los algoritmos.
- **Vista previa con lotes reversibles.** En el navegador se comprobó el ciclo completo con un archivo de prueba de 7 filas: 3 rechazadas con su número de fila y motivo, 3 ventas creadas con totales correctos, sin cambios de stock, y luego la reversión, que dejó la base demo como estaba. Esto materializa la mitigación del riesgo HR-002.
- **QA probó valores extremos** y encontró errores 500 que no aparecían con datos normales.

## Qué mejorar
- Cada campo numérico del backlog debe declarar su rango válido, incluido el máximo. Los defectos DEF-1 a DEF-3 se debieron a que solo se definían los mínimos.
- La confirmación de «Revertir» usa el diálogo nativo del navegador. Funciona para el usuario, pero no se puede automatizar en las pruebas de interfaz. Se evaluará un modal propio cuando se agreguen pruebas de frontend.
- La suite tarda unos 3 minutos, sobre todo por la prueba de 20 000 filas. Se mantiene porque verifica el límite del archivo.

## Pendientes registrados

| Ítem | Origen | Destino |
|---|---|---|
| Reactivar productos eliminados | Retro del Sprint 1 | Sprint 3 |
| La reversión de la migración 0004 deja las ventas importadas como ventas comunes (se pierde la marca de origen) | QA | Documentado; no se prevé revertir migraciones en producción |
| Confirmación de «Revertir» con modal propio | Líder | Sprint 6 |
