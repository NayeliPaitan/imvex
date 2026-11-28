# Sprint 0: Revisión (Sprint Review)

**Fecha:** 28/11/2026 · **Rama:** `feature/modulos-tesis`

**Objetivo:** base confiable para construir los módulos de la Tesis. Se cumplió.

## Resultado por tarea

| Tarea | Resultado | Evidencia |
|---|---|---|
| T1. Alembic | Cumplida | Migraciones `0001_baseline` y `0002_inventory_manager_role`. `imvex_test` se migra desde cero en cada sesión de pruebas. `alembic check` no detecta diferencias entre el modelo y la base. |
| T2. Arranque | Cumplida | `backend/entrypoint.sh`: si la base viene de `init.sql`, ejecuta `stamp 0001_baseline` y luego `upgrade head`. Probado con un volumen nuevo y con reinicio. Se eliminó `create_all`. |
| T3. Pruebas | Cumplida | 159 pruebas con pytest contra la base `imvex_test`, que se limpia tras cada prueba. Una verificación impide ejecutarlas contra la base de desarrollo. |
| T4. Configuración | Cumplida | `.env.example` sin secretos. El README ya indica la base `inventory_system`. |
| T5. Rol nuevo | Cumplida | Rol `inventory_manager` en el enum y en `init.sql`. Usuario demo `demo_almacen`. |
| T6. Guardas | Cumplida | `require_roles(...)` y `get_company_id` comunes. Matriz de 15 endpoints por 4 roles probada. El superadmin no accede a los endpoints de empresa. |
| T7. Frontend del rol | Cumplida | Verificada en el navegador: el Encargado de inventario entra a Inventario, ve solo Inventario, Productos y Categorías, y al abrir `/company/sales` se le redirige. |
| T8. Validaciones | Cumplida | Cantidades ≤ 0 y precios, costos o descuentos negativos devuelven 422. |
| T9. Ventas | Cumplida | El precio lo fija el servidor. Las líneas duplicadas se agrupan. Bloqueo de fila: en la prueba de concurrencia una venta pasa, la otra se rechaza y el stock nunca queda negativo. El descuento no puede superar el subtotal. |
| T10. Movimientos | Cumplida | Una salida mayor que el stock devuelve 400. Se registran el stock anterior y el nuevo. |
| T11. Productos | Cumplida | Se rechaza una categoría de otra empresa. Un producto inactivo devuelve 404. |
| T12. Hora de Lima | Cumplida | Los límites 23:59 / 00:00 de Lima están probados en «hoy», en el cierre de caja y en el dashboard. |
| T13. Varios | Cumplida | Validación de imágenes por firma (magic bytes), APIs de fecha vigentes, roles validados al actualizar usuarios. |
| T14. Error de login | Cumplida | Verificada en el navegador: con una contraseña incorrecta se muestra «Usuario o contraseña incorrectos» sin recargar la página. |

## Control de calidad
- **Primera ronda de QA:** 156 pruebas aprobadas y 4 defectos.
  - D1: rol enviado como lista causaba un error 500.
  - D2: diferencia entre los modelos y las migraciones.
  - D3: un usuario inactivo recibía el código 400.
  - D4: el stock se podía editar desde el producto.
- **Corregidos en el Sprint:** D1, D2 y D3. D3 ahora devuelve 403.
- **Trasladado al Sprint 1:** D4, porque corresponde a HU-004.
- **Resultado final:** `159 passed` y `alembic check` sin diferencias. El frontend compila con `npm run build`.

## Incremento entregado
- Migraciones versionadas.
- Pruebas automáticas.
- Rol de Encargado de inventario.
- Ventas y movimientos íntegros, aislados por empresa.
- Fechas en hora de Lima.

## Cuentas demo (entorno local)
`superadmin`, `demo_admin`, `demo_userpos` y la nueva `demo_almacen` (Encargado de inventario). Las credenciales están en el README.
