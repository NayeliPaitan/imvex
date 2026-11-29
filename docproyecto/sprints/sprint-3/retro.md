# Sprint 3: Retrospectiva

**Fecha:** 28/11/2026

## Qué funcionó
- **Especificar el algoritmo con referencia literal a la Tabla 35 y con casos calculados a mano.** El desarrollador, QA y el líder llegaron a los mismos resultados por caminos independientes:
  - función pura;
  - flujo completo por la API;
  - verificación aritmética en el navegador con los datos de prueba.
- **Usar datos de prueba identificados como tales y reversibles** (lote `DATOS_DE_PRUEBA_demo.csv`). Permitió ver el ABC, la curva de Pareto y las exportaciones con datos de 12 meses sin mezclarlos con datos reales.
- **QA buscó riesgos de seguridad en los archivos exportados.** Encontró dos defectos:
  - inyección de fórmulas en Excel;
  - caracteres de control.

  Las pruebas funcionales no los habrían detectado.

## Qué mejorar
- Los campos de texto deben tener desde el backlog una regla de caracteres permitidos. Se agrega un validador común en el backend.
- Después de cambios grandes del frontend hay que reiniciar el servidor de Vite (`docker compose restart frontend`). En Windows, el montaje de carpetas no avisa de los cambios. Se documentará en la guía de despliegue.
- La suite completa ya tarda unos 5 minutos. Para el Sprint 4 se evaluará marcar como `slow` las pruebas de volumen y ejecutarlas al cierre del Sprint.

## Observación para los autores de la Tesis
El pseudocódigo de la Tabla 35 asigna la categoría según el porcentaje acumulado del propio producto, incluido su valor. Con los datos de prueba, TRU-001 pasa de 78.84 % a 97.40 % acumulado y queda en C sin pasar por B. Con la lectura habitual del método ABC, donde se clasifica según el acumulado anterior al producto, sería B. La implementación sigue la Tesis al pie de la letra. Si los autores deciden cambiar el criterio, el ajuste en el código es puntual (`services/abc.py`) y las pruebas que documentan este comportamiento ya están identificadas.

## Pendientes registrados

| Ítem | Origen | Destino |
|---|---|---|
| Fuente del PDF con soporte completo de Unicode (hoy Helvetica, suficiente para el español) | QA | Sprint 6 |
| Separar las pruebas lentas (`slow`) | Líder | Sprint 4 |
