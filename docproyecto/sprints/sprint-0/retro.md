# Sprint 0: Retrospectiva

**Fecha:** 28/11/2026

## Qué funcionó
- Escribir el Sprint Backlog con criterios de aceptación verificables permitió que el desarrollador y QA trabajaran sobre la misma referencia.
- QA revisó la calidad de las pruebas, y no solo si pasaban: agregó 47 pruebas con verificación de efectos (movimientos, stock, aislamiento entre empresas) y detectó una diferencia entre el modelo y las migraciones que las pruebas no cubrían.
- La verificación en el navegador de los criterios de frontend (T7 y T14), que las pruebas automáticas no cubren.

## Qué mejorar
- Los criterios de frontend no tienen pruebas automáticas. En adelante se verificarán en el navegador al cierre de cada Sprint.
- La prueba de QA del usuario inactivo acepta los códigos 400, 401 y 403. Debe exigir 403, que es el comportamiento acordado.
- En el entorno de trabajo, los permisos bloquearon instrucciones que mencionaban borrar volúmenes. Se evita esa operación: las pruebas de migración desde cero usan la base `imvex_test`.

## Pendientes registrados (no bloquean)

| Ítem | Origen | Destino |
|---|---|---|
| El stock se edita directamente desde el producto, sin pasar por los movimientos (D4) | QA | Sprint 1 (HU-004) |
| La prueba del usuario inactivo debe exigir 403 | Líder | Sprint 1 |
| El menú de la empresa tiene enlaces a pantallas inexistentes (Compras, Clientes, etc.) | Revisión del frontend | Sprint 1: se limpian y se agregan los módulos de la Tesis |
| Se muestran las credenciales demo en la pantalla de login | Revisión del frontend | Sprint 6: ocultarlas fuera del entorno de desarrollo |
| `useToast` recrea su contenedor en cada render y los mensajes del perfil no se muestran | Revisión del frontend | Sprint 1 |
| La imagen del backend instala las herramientas de prueba (imagen de desarrollo) | Desarrollador | Sprint 6 (despliegue) |
| Advertencia de tamaño del paquete JS (> 500 kB) | Build | Sprint 6 |
