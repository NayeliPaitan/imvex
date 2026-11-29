# Sprint 6: Retrospectiva

**Fecha:** 29/11/2026

## Qué funcionó
- **D-25 se fijó antes de programar.** Ahí quedó definido cómo obtener cada término de los indicadores de la Tabla 3: cómo reconstruir el stock inicial, qué cuenta como quiebre y qué se considera un pedido. Por eso el desarrollo, QA y el líder llegaron al mismo valor (0.41 de rotación en el entorno de desarrollo, recalculado con SQL).
- **QA revisó también la seguridad, además de la funcionalidad.** Detectó que el tiempo de respuesta podía revelar si una cuenta existe y que el token quedaba expuesto en la URL. Ambos problemas se corrigieron en el mismo Sprint.
- **La cobertura se midió por fin con una herramienta.** El resultado fue 96 % en el código de la aplicación y 100 % en los algoritmos. Así queda respaldada la métrica de mantenibilidad del apartado 3.3.3.

## Qué mejorar
- **El desarrollador lanzó dos suites completas al mismo tiempo** y se bloquearon en la base `imvex_test`. Se recuperó sin tocar la base de desarrollo. En adelante, antes de cada ejecución se verifica que no haya otra en curso. Como `ps` no existe en el contenedor, se usa `/proc`.
- **Vite volvió a servir código antiguo** después de los cambios del frontend. Por eso la primera verificación de la corrección del token falló, hasta reiniciar el servicio `frontend`. Se mantiene la regla de reiniciarlo antes de verificar en el navegador.
- **La primera medición de cobertura incluía los archivos de prueba** (97 %). El líder la recalculó solo sobre el código de la aplicación (96 %), y ese es el valor que se reporta.
- **Las pruebas automáticas del frontend, pendientes desde retros anteriores, no se implementaron.** Se cubrieron con la verificación manual del líder en el navegador en cada Sprint. Quedan recomendadas para una versión futura (por ejemplo, Vitest con Testing Library, o Playwright).

## Pendientes registrados

| Ítem | Origen | Destino |
|---|---|---|
| Pruebas automáticas del frontend | Retros de los Sprints 3 a 6 | Versión futura (fuera del alcance de la Tesis) |
| Límite de solicitudes por IP y revocación de los JWT al cambiar la contraseña | QA (baja), D-28 | Versión futura |
| Medición de desempeño con los datos reales de la empresa | Matriz ISO 25010 | Autores, en la Fase 4 |
| Cuestionario de usabilidad | Apartado 3.3.3 | Autores, en la Fase 4 |
| SMTP real | D-02 | Autores, en el despliegue |
