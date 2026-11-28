# Sprint 1: Seguridad y catálogo

**Inicio:** 28/11/2026 · **Rama:** `feature/modulos-tesis`

**Historias (Tabla 11, Incremento 1):** HU-001, HU-002, HU-004, HU-005, más los pendientes del Sprint 0.

**Objetivo del Sprint:**
- acceso seguro y verificado por el servidor;
- gestión de usuarios por la administradora de cada empresa;
- catálogo de productos y categorías conforme a la Tesis, en el que el stock solo cambia mediante movimientos.

**Ajuste de planificación:** la relación producto → proveedor (`supplier_id`) se traslada al Sprint 3, junto con HU-006, porque la tabla de proveedores se crea en ese Sprint.

## HU-001. Inicio de sesión con token JWT (5 pts)
*Como administrador del sistema quiero iniciar sesión con usuario y contraseña mediante un token JWT para acceder de forma segura a las funcionalidades del sistema.*

| Tarea | Detalle |
|---|---|
| T1 | Unificar la duración del token. `ACCESS_TOKEN_EXPIRE_MINUTES` debe ser el mismo valor por defecto en el código y en `docker-compose.yml`: 480 minutos (una jornada). Documentarlo en `.env.example`. |
| T2 | El token incluye `sub` (username), `role`, `company_id` y `exp`. `get_current_user` sigue validando contra la base: el usuario debe existir y estar activo, y su rol actual manda sobre el del token. |
| T3 | `PUT /api/auth/profile` usa un esquema Pydantic en lugar de un `dict`. Para cambiar la contraseña exige la contraseña actual y una nueva de entre 8 y 72 caracteres. |
| T4 | Frontend: al cargar la aplicación con un token guardado, se verifica con `GET /api/auth/me`. Si el token es inválido o venció, se limpia la sesión y se va a `/login`. El rol que usan las rutas proviene de `/me`, no solo de `localStorage`. El token se guarda una sola vez, no dentro del JSON del usuario. |
| T5 | Corregir `useToast`: el contenedor no debe recrearse en cada render, y los mensajes del modal de perfil deben mostrarse. |

**Criterios de aceptación:**
- Las credenciales válidas devuelven un token con rol y empresa.
- Las credenciales inválidas devuelven 401.
- Un usuario inactivo recibe 403 «Usuario inactivo». La prueba debe exigir exactamente 403.
- Un token vencido o manipulado devuelve 401 y el frontend vuelve al login.
- Cambiar la contraseña sin la contraseña actual correcta devuelve 400, y una contraseña nueva de menos de 8 caracteres devuelve 422.

## HU-002. Registro de usuarios y asignación de roles (5 pts)
*Como administrador del sistema quiero registrar usuarios y asignarles un rol para controlar qué funciones puede utilizar cada persona dentro del sistema.*

El superadmin ya gestiona usuarios por empresa. Se agrega la gestión propia de la Administradora para su empresa.

| Tarea | Detalle |
|---|---|
| T6 | Nuevo `backend/routers/users.py` en `/api/company/users`, solo para `company_admin`. Operaciones: listar, crear, editar (nombre, correo, rol, activo) y restablecer la contraseña de un usuario de su empresa. Roles asignables: `company_admin`, `inventory_manager` y `company_user`, nunca `superadmin`. La empresa sale siempre del token. |
| T7 | Reglas: el username y el correo son únicos (409 si se repiten). La administradora no puede desactivarse a sí misma ni quitarse su propio rol de administradora. No hay borrado físico: se desactiva con `is_active = false`, para conservar la trazabilidad de movimientos y ventas. Las contraseñas tienen entre 8 y 72 caracteres. |
| T8 | Frontend: página `pages/company/Users.jsx` en la ruta `/company/users`, solo para `company_admin`, con enlace «Usuarios» en el menú. Tabla con nombre, usuario, correo, rol (con etiqueta en español) y estado; modal de creación y edición; botones para activar y desactivar. |

**Criterios de aceptación:**
- La administradora de la empresa A no ve, no edita y no crea usuarios en la empresa B (404 o 403).
- Asignar el rol `superadmin` devuelve 422.
- Desactivarse a sí misma devuelve 400.
- Un usuario desactivado no puede iniciar sesión (403).
- `inventory_manager` y `company_user` reciben 403 en estos endpoints.

## HU-004. Registro y edición de productos (5 pts)
*Como encargado de inventario quiero registrar y editar los productos con su código, descripción, costo unitario y precio de venta para mantener actualizado el catálogo de la empresa.*

| Tarea | Detalle |
|---|---|
| T9 | El código es obligatorio y único por empresa (409 si se repite). Se agrega `products.manual_abc` (CHAR(1), A, B, C o nulo), que guarda la clasificación manual previa de la empresa y es la base del indicador de exactitud ABC (Tabla 3). Migración `0003`. |
| T10 | El stock deja de editarse en `PUT /api/products/{id}` (defecto D4 del Sprint 0). Si el cuerpo trae `stock`, se rechaza con 422 o se ignora; documentar la elección. Al crear un producto con stock inicial mayor que 0, se registra automáticamente un movimiento `in` con motivo «Stock inicial», el stock anterior en 0 y el usuario creador. Los productos inactivos no se pueden editar (404). |
| T11 | La búsqueda (`search`) compara con el nombre y con el código. |
| T12 | Frontend `Products.jsx`: código obligatorio; campo «Clasificación manual (A/B/C)»; el stock solo es editable al crear y se muestra en solo lectura al editar, con una indicación de usar Inventario para ajustarlo; búsqueda con debounce de unos 300 ms; manejo de errores con toast al eliminar. |

**Criterios de aceptación:**
- Un código duplicado en la misma empresa devuelve 409. El mismo código en otra empresa está permitido.
- Al crear un producto con stock 10 se genera un movimiento `in` de 10.
- Editar no cambia el stock.
- `manual_abc` solo acepta A, B, C o nulo.
- La búsqueda encuentra por código.

## HU-005. Organización por categoría y línea (3 pts)
*Como encargado de inventario quiero organizar los productos por categoría y línea para agruparlos e identificar su ubicación dentro del almacén.*

| Tarea | Detalle |
|---|---|
| T13 | Se agrega `categories.line` (VARCHAR(100), opcional) en la migración `0003`. Nuevo `PUT /api/inventory/categories/{id}` para nombre, descripción y línea. Nombre único por empresa (409). |
| T14 | No se puede eliminar una categoría que tenga productos activos (409 con un mensaje claro). |
| T15 | `GET /api/products` permite filtrar por línea (`line`). |
| T16 | Frontend `Categories.jsx`: campo línea, edición en un modal y número de productos por categoría. `Products.jsx`: filtro por categoría y por línea. |

**Criterios de aceptación:**
- Editar una categoría de otra empresa devuelve 404.
- Un nombre duplicado devuelve 409.
- Eliminar una categoría con productos activos devuelve 409.
- El filtro por línea devuelve solo los productos de esa línea.

## Pendientes del Sprint 0 incluidos
- **T17. Menú:** quitar de `Layout.jsx` los enlaces a pantallas que no existen (Compras, Clientes, Equipo, Configuración, Control de caja, POS de la empresa y los enlaces sin página del superadmin). Se dejan solo las rutas reales. Los módulos de la Tesis se agregarán al menú cuando existan.

## Definition of Done
- Pruebas automáticas de cada criterio de aceptación.
- `pytest` al 100 %.
- `alembic check` sin diferencias.
- `npm run build` correcto.
- Verificación en el navegador de las pantallas modificadas.
- Sin commits del desarrollador: el líder hace el commit tras la revisión.
