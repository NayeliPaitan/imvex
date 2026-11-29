# Manual de usuario: imvex

imvex es el sistema web de gestión de inventario con módulos de análisis (clasificación ABC, stock de seguridad, punto de reorden y capital inmovilizado) desarrollado para Importaciones Akemi y Johari E.I.R.L. Funciona en cualquier navegador actual (Chrome, Edge o Firefox), en computadora, tablet o celular.

**Acceso:** abrir la dirección del sistema (en el entorno local, `http://localhost:5173`), escribir el usuario y la contraseña y pulsar «Ingresar». Cada rol entra a su pantalla de inicio.

| Rol | Quién es | Pantalla de inicio |
|---|---|---|
| Administradora (`company_admin`) | Gerencia de la empresa | Dashboard |
| Encargado de inventario (`inventory_manager`) | Personal de almacén | Inventario |
| Cajero (`company_user`) | Punto de venta | POS |
| Superadmin (`superadmin`) | Proveedor del sistema | Panel de empresas |

En el celular o la tablet (pantallas de menos de 900 px), el menú lateral se abre con el botón ☰ de la esquina superior izquierda y se cierra al elegir una opción.

## Matriz de permisos

✔ = puede usarlo · 👁 = solo consulta · — = sin acceso

| Módulo | Administradora | Encargado | Cajero | Superadmin |
|---|---|---|---|---|
| Dashboard de indicadores | ✔ | — | — | — |
| Productos y categorías | ✔ | ✔ | 👁 (en el POS) | — |
| Proveedores | ✔ | 👁 | — | — |
| Entradas, salidas y ajustes (Inventario) | ✔ | ✔ | — | — |
| Kardex | ✔ | ✔ | — | — |
| Ventas (historial) | ✔ | — | 👁 (ventas del día y cierre de caja, en el POS) | — |
| POS (registrar ventas) | — | — | ✔ | — |
| Importar historial de ventas | ✔ | — | — | — |
| Clasificación ABC | ✔ | — | — | — |
| Stock de seguridad y punto de reorden | ✔ (ajusta y recalcula) | 👁 | — | — |
| Alertas | ✔ (reposición y stock muerto) | ✔ (solo reposición) | — | — |
| Capital inmovilizado | ✔ | — | — | — |
| Reportes Excel y PDF | ✔ | — | — | — |
| Usuarios de la empresa | ✔ | — | — | — |
| Empresas y sus usuarios | — | — | — | ✔ |
| Perfil propio y recuperación de contraseña | ✔ | ✔ | ✔ | ✔ |

## Recuperar la contraseña (todos los roles)
1. En el login, pulsar «¿Olvidaste tu contraseña?».
2. Escribir el usuario o el correo y enviar. El mensaje es siempre el mismo, exista o no la cuenta.
3. Abrir el enlace que llega al correo registrado. Vence a los 60 minutos y sirve una sola vez. Si no llega, revisar la carpeta de spam.
4. Escribir la contraseña nueva dos veces (de 8 a 72 caracteres) y pulsar «Cambiar contraseña». El sistema vuelve al login con el aviso «Contraseña actualizada».

Se permiten 3 solicitudes por hora. Si el correo del servidor (SMTP) no está configurado, el enlace queda en el log del servidor y lo entrega el responsable técnico (ver `tecnico/despliegue.md`). La administradora también puede asignar una contraseña nueva desde «Usuarios».

## Administradora

### Dashboard
- **Fila superior: los cuatro indicadores de la Tabla 3.** Cada tarjeta muestra el valor, el cálculo (numerador ÷ denominador) y la fórmula. Si falta información, muestra «Sin datos».
  - **Rotación de inventario:** costo de ventas del mes ÷ inventario promedio.
  - **Exactitud ABC:** coincidencia entre la clasificación automática y la manual. Requiere registrar la clasificación manual en los productos.
  - **Capital inmovilizado:** % del valor del inventario sin rotación.
  - **Quiebres de stock:** veces que un producto quedó en 0 ÷ ventas del mes.
- **Selector «Mes de los indicadores»:** consulta meses anteriores, hasta 24. La exactitud ABC y el capital inmovilizado muestran siempre el estado actual.
- **Paneles:** distribución ABC (productos y % del valor de cada categoría) y alertas de reposición (productos con stock ≤ punto de reorden).
- **Debajo:** los KPI de ventas, la evolución de los indicadores en los últimos 6 meses, los productos más vendidos y las ventas recientes.

### Catálogo
- **Productos:**
  - Se crean y editan con código, nombre, categoría, proveedor, costo, precio, stock mínimo y clasificación manual ABC (opcional).
  - El stock no se edita aquí: cambia solo con movimientos o ventas.
  - Un producto se desactiva y se puede reactivar.
- **Categorías:** nombre, línea y descripción.
- **Proveedores:** datos de contacto y **tiempo de entrega en días**. El tiempo de entrega es necesario para calcular el punto de reorden.

### Movimientos
- **Inventario:** registrar entradas (compras), salidas (venta, merma, etc.) y ajustes. Una salida no puede dejar el stock negativo. Cada salida o ajuste recalcula el stock de seguridad y el punto de reorden del producto.
- **Kardex:** elegir un producto y un rango de fechas para ver sus movimientos con el saldo inicial y el saldo en cada fila.
- **Ventas:** historial de ventas, con su detalle.
- **Importar historial:**
  1. Descargar la plantilla.
  2. Subir el Excel o CSV con las ventas pasadas.
  3. Revisar la vista previa con las filas rechazadas y el motivo de cada una.
  4. Confirmar.

  Las ventas importadas sirven para los cálculos, pero no mueven el stock. Un lote se puede revertir.

### Análisis
- **Clasificación ABC:**
  - Muestra la última ejecución, con las tarjetas por categoría, la curva de Pareto, la tabla por producto y la exactitud.
  - «Recalcular» genera una nueva ejecución. Además, el sistema la recalcula solo el día 1 de cada mes.
  - «Exportar Excel» y «Exportar PDF» descargan el reporte.
- **Stock y reorden:**
  - Muestra el stock de seguridad y el punto de reorden de cada producto, con la expresión numérica (SS = Z·σ·√L; ROP = d̄·L + SS).
  - La administradora puede ajustar el nivel de servicio del producto y recalcular todo.
  - El estado «Historial insuficiente» o «Sin tiempo de entrega» indica qué dato falta.
  - En esa misma pantalla, la administradora define el nivel de servicio por defecto, la ventana de demanda, el historial mínimo y el umbral de stock muerto.
- **Alertas:**
  - La campana muestra las alertas no leídas.
  - Las alertas de reposición aparecen cuando stock ≤ punto de reorden y se resuelven solas al reponer.
  - Las de stock muerto vienen de la detección de capital inmovilizado.
  - Una alerta se puede marcar como leída, o todas a la vez.
- **Capital inmovilizado:**
  - Muestra el análisis en vivo con el umbral elegido (90, 180 o 365 días): el valor inmovilizado, el % del inventario y la tabla de productos con sus días sin rotación.
  - «Registrar detección» guarda la ejecución y genera las alertas. El sistema también la ejecuta cada día a las 02:30.
- **Reportes:** inventario valorizado, productos por reponer, capital inmovilizado (con umbral), indicadores del mes y movimientos de un periodo (hasta 366 días). Cada reporte se descarga en «Excel» o «PDF».

### Administración
- **Usuarios:**
  - Crear usuarios de la empresa con el rol de administradora, encargado de inventario o cajero.
  - Editar sus datos, cambiar el rol, desactivarlos o asignarles una contraseña nueva.

## Encargado de inventario
- Su menú tiene: Inventario, Productos, Categorías, Proveedores (consulta), Kardex, Stock y reorden (consulta) y Alertas.
- Su tarea diaria es registrar entradas y salidas, y atender las **alertas de reposición**: la campana avisa cuando un producto llega a su punto de reorden.

## Cajero (POS)
- Buscar productos, agregarlos al carrito, aplicar un descuento si corresponde, elegir el medio de pago y registrar la venta.
- Cada venta descuenta el stock y puede generar una alerta de reposición.
- También puede ver sus ventas del día y el cierre de caja.

## Superadmin
- Crea y edita empresas, con sus datos y su logo, y los usuarios de cada empresa.
- Ve el resumen global en su dashboard.
- No accede a los datos operativos de las empresas.

## Preguntas frecuentes

| Situación | Qué hacer |
|---|---|
| Un producto muestra «Historial insuficiente» | Necesita ventas en al menos el número mínimo de días configurado (30 por defecto). Se puede importar el historial |
| Un producto muestra «Sin tiempo de entrega» | Asignarle un proveedor con tiempo de entrega mayor a 0 |
| La exactitud ABC dice «Sin datos» | Registrar la clasificación manual (A, B o C) en los productos y recalcular el ABC |
| Los quiebres de stock dicen «Sin datos» | No hubo ventas del POS ni salidas por venta en ese mes |
| No llega el correo de recuperación | Revisar spam y confirmar que el usuario tenga un correo registrado. Si no hay SMTP configurado, pedir el enlace al responsable técnico |
