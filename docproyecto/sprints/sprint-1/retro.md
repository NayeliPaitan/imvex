# Sprint 1: Retrospectiva

**Fecha:** 28/11/2026

## Qué funcionó
- El backlog con criterios verificables por historia permitió escribir pruebas una a una: 95 del desarrollador y 23 de QA.
- La revisión de QA fue más allá del código de estado. Comprobó efectos concretos: que el usuario de otra empresa quede intacto, que la contraseña nueva funcione y la anterior no, y que un usuario desactivado pierda el acceso en la siguiente petición.
- La verificación en el navegador cubrió lo que las pruebas automáticas no alcanzan: la pantalla de usuarios, el stock en solo lectura al editar, el conteo de productos por categoría y el menú limpio.

## Qué mejorar
- Las reglas de unicidad deben definirse en el backlog indicando si distinguen mayúsculas y minúsculas. QA encontró que los códigos de producto y los nombres de usuario las distinguían, mientras que los nombres de categoría y los correos no. Se unificó: ninguna distingue mayúsculas y minúsculas.
- Al cambiar `docker-compose.yml` hay que recrear el contenedor (`docker compose up -d backend`) para que tome las variables nuevas. Se agregará a la guía de despliegue.
- La suite tarda unos 2 minutos. Si sigue creciendo, se evaluará agrupar las pruebas por módulo.

## Pendientes registrados

| Ítem | Origen | Destino |
|---|---|---|
| Reactivar productos eliminados. Hoy su código queda reservado, aunque el mensaje de error ya lo explica. | QA, defecto 2 | Sprint 3 |
| Pruebas automáticas del frontend (por ahora se verifica en el navegador) | Retro del Sprint 0 | Se evalúa en el Sprint 6 |
| Credenciales demo visibles en el login | Retro del Sprint 0 | Sprint 6 |
