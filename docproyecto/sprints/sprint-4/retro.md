# Sprint 4: Retrospectiva

**Fecha:** 28/11/2026

## Qué funcionó
- **Las decisiones D-17 a D-20 se fijaron antes de programar.** Así no hubo ambigüedad sobre qué desviación usar, cómo contar los días cubiertos ni de dónde tomar el tiempo de entrega. El desarrollo, QA y la verificación del líder llegaron a los mismos números.
- **La triple verificación del algoritmo:**
  - pruebas unitarias con valores calculados a mano;
  - escenarios de punta a punta de QA;
  - un recálculo independiente del líder con los datos de prueba.
- **El recálculo protegido.** Una falla en el cálculo no detiene una venta ni un movimiento. Está probado.

## Qué mejorar
- Marcar como lenta la prueba de 20 000 filas no acortó de forma apreciable la suite rápida (de unos 6 min a unos 5,5 min). La duración viene de la cantidad de pruebas que reconstruyen datos en la base. Para el Sprint 5 se usará la ejecución por módulo durante el desarrollo y la suite completa al cierre.
- Los valores guardados solo se actualizan cuando ocurre un evento (venta, salida, importación, etc.). La ventana móvil de un producto sin ventas no se refresca sola. Se evaluará agregar un recálculo nocturno junto con la detección de capital inmovilizado del Sprint 5.

## Pendientes registrados

| Ítem | Origen | Destino |
|---|---|---|
| Recálculo periódico de SS y ROP (ventana móvil) | Desarrollador | Sprint 5 (junto con el job de capital inmovilizado) |
| Generar alertas de reposición (paso 10 de la Tabla 36) | D-20 | Sprint 5 (HU-017) |
