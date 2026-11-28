# Sprint 1: Revisión (Sprint Review)

**Fecha:** 28/11/2026 · **Rama:** `feature/modulos-tesis`

**Incremento 1 (Tabla 11):** HU-001, HU-002, HU-004 y HU-005, completadas: 18 puntos. La relación producto → proveedor se trasladó al Sprint 3, junto con HU-006.

## Resultado por historia

| Historia | Resultado | Evidencia principal |
|---|---|---|
| HU-001. Inicio de sesión con JWT | Hecha | El token incluye `sub`, `role`, `company_id` y `exp`, con duración de 480 min. En cada petición, el rol vigente en la base de datos prevalece sobre el del token. Un usuario desactivado pierde el acceso en la siguiente petición. El cambio de contraseña exige la actual y una nueva de 8 a 72 caracteres. El frontend valida la sesión con `/api/auth/me` al cargar. Se corrigió `useToast`, y ahora se ven los mensajes del perfil. |
| HU-002. Usuarios y roles | Hecha | `/api/company/users`, exclusivo de la administradora: listar, crear, editar y restablecer contraseña. No hay borrado físico, solo desactivación. No se puede asignar el rol superadmin, ni desactivarse o degradarse a sí misma. Usuario y correo únicos sin distinguir mayúsculas. Hay aislamiento entre empresas. Pantalla `Usuarios`. |
| HU-004. Productos | Hecha | Código obligatorio y único por empresa, sin distinguir mayúsculas. Campo `manual_abc` (A, B, C o vacío), base del indicador de exactitud ABC. El stock ya no se edita desde el producto: un PUT con `stock` devuelve 422. El stock inicial genera un movimiento «Stock inicial». Búsqueda por nombre o código. |
| HU-005. Categorías y línea | Hecha | Campo `line` y edición. Nombre único por empresa. No se elimina una categoría con productos activos (409). Filtro de productos por línea. Conteo de productos activos por categoría. |
| Menú (pendiente del Sprint 0) | Hecho | Solo rutas existentes. |

## Control de calidad
- **Desarrollo:** 95 pruebas nuevas.
- **QA:** 23 pruebas adicionales y 4 observaciones de severidad baja.
  - Se corrigieron 3: los códigos de producto y los nombres de usuario ahora no distinguen mayúsculas, y el mensaje que aparece cuando el código pertenece a un producto eliminado ahora lo dice.
  - La reactivación de productos eliminados se traslada al Sprint 3.
- **Resultado final:**
  - `282 passed`.
  - `alembic check` sin diferencias, con la migración `0003_catalog_line_manual_abc` aplicada.
  - `npm run build` correcto.
- **Verificación en el navegador como administradora:**
  - Pantalla Usuarios con roles en español y sin opción de desactivarse a sí misma.
  - Edición de producto con el stock en solo lectura y la clasificación manual.
  - Categorías con conteo de productos y botón de edición.
  - Menú limpio.

## Cambios de modelo (migración 0003)
- `categories.line` VARCHAR(100).
- `products.manual_abc` CHAR(1), con una restricción CHECK que solo admite A, B o C.
- Unicidad de `(company_id, name)` en `categories`.
