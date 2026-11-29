# Sprint 6: Dashboard, reportes, acceso multiplataforma y cierre

**Inicio:** 29/11/2026 · **Rama:** `feature/modulos-tesis`

**Historias (Tabla 11, Incremento 6):** HU-003, HU-020, HU-021 y HU-022. A estas se suman las tareas de cierre: documentación, la matriz ISO/IEC 25010, la verificación de desempeño y los pendientes de las retrospectivas.

**Objetivo del Sprint:**
- Dashboard con los cuatro indicadores operacionalizados en la Tabla 3.
- Reportes exportables.
- Recuperación de contraseña sin intervención técnica.
- Acceso desde cualquier dispositivo.
- Entrega del sistema completo y documentado.

## Decisiones (se registran en `tecnico/decisiones.md`)
- **D-25. Indicadores de la Tabla 3.** Se calculan por mes calendario en hora de Lima. Por defecto se usa el mes en curso, hasta hoy.
  - **Índice de rotación** = costo de ventas del periodo ÷ inventario promedio del periodo.
    - Costo de ventas: Σ cantidad vendida × costo unitario vigente de cada producto, en ventas `completed` de cualquier origen.
    - Inventario promedio: (valor al inicio + valor al final) ÷ 2. El valor es el stock de los productos activos multiplicado por su costo vigente.
    - El stock en una fecha pasada se reconstruye a partir del stock actual, restando el efecto neto de los movimientos posteriores a esa fecha.
    - Si el inventario promedio es 0, el indicador queda en nulo.
  - **Exactitud de la clasificación ABC:** se toma de la última ejecución (D-16).
  - **Porcentaje de capital inmovilizado:** análisis en vivo con el umbral `dead_stock_days` de la empresa (HU-019).
  - **Porcentaje de quiebres de stock** = N.º de eventos de quiebre ÷ N.º total de pedidos del periodo × 100.
    - Un evento de quiebre es un movimiento del periodo con `previous_stock > 0` y `new_stock = 0`.
    - Los pedidos son las ventas `completed` del periodo con origen `pos` o `inventory`. El historial importado no mueve stock, así que no puede registrar quiebres y no se cuenta.
    - Si no hay pedidos, el indicador queda en nulo.
- **D-26. Recuperación de contraseña.**
  - Token aleatorio de un solo uso. Se guarda solo su hash SHA-256 y vence a los 60 minutos.
  - La respuesta a la solicitud es siempre la misma, exista o no el usuario, para no revelar cuentas.
  - Máximo 3 solicitudes por usuario por hora.
  - Sin SMTP configurado, el enlace se escribe en el log del backend (D-02).

## HU-003. Recuperación de contraseña (3 pts)

| Tarea | Detalle |
|---|---|
| T1 | Migración `0008`. Tabla `password_reset_tokens` con los campos `id`, `user_id` (FK con CASCADE), `token_hash` (único), `expires_at`, `used_at` y `created_at`. |
| T2 | `POST /api/auth/forgot-password` recibe `{identifier}` (correo o usuario).<br>• Si el usuario existe, está activo y tiene correo, se crea un token y se envía un correo con `smtplib` (variables `SMTP_*` y `FRONTEND_URL`). El correo incluye el enlace `FRONTEND_URL/reset-password?token=...`.<br>• Si no hay `SMTP_HOST`, el enlace se registra con `logger.warning`.<br>• La respuesta siempre es 200 con el mensaje: «Si la cuenta existe, se enviaron instrucciones al correo registrado».<br>• Con más de 3 solicitudes en una hora no se crea otro token, pero la respuesta es la misma. |
| T3 | `POST /api/auth/reset-password` recibe `{token, new_password}`. La contraseña debe tener entre 8 y 72 caracteres.<br>• Un token inexistente, vencido o usado devuelve 400 «Enlace inválido o vencido».<br>• Si el token es válido, se cambia la contraseña, se marca el token como usado y se invalidan los demás tokens del usuario. |
| T4 | Frontend: `pages/ForgotPassword.jsx` (`/forgot-password`, pública), enlazada desde el login, y `pages/ResetPassword.jsx` (`/reset-password`, pública). Esta última lee el token de la URL, pide la contraseña nueva dos veces y, al terminar, redirige al login con un mensaje de éxito. |

**Criterios de aceptación:**
- La respuesta no revela si el usuario existe.
- El token funciona una sola vez.
- Un token vencido se rechaza.
- Después del cambio, la contraseña nueva funciona y la anterior no.
- Sin SMTP, el enlace aparece en el log.
- La cuarta solicitud dentro de la hora no crea token.
- Un usuario inactivo no recibe token.

## HU-020. Dashboard de indicadores (8 pts)

| Tarea | Detalle |
|---|---|
| T5 | `backend/services/indicators.py` con `compute_indicators(db, company_id, year, month)`, según D-25. Devuelve, para cada indicador, el valor, el numerador, el denominador, la fórmula en texto y el estado («sin datos» cuando corresponde). |
| T6 | `GET /api/dashboard/indicators?month=AAAA-MM`, solo para `company_admin`. Un mes futuro o mal formado devuelve 422. La respuesta incluye los 4 indicadores, la distribución ABC de la última ejecución (por categoría: número de productos y % del valor) y la lista de productos por reponer (stock ≤ ROP, con stock, ROP, proveedor y tiempo de entrega). Se agrega `GET /api/dashboard/indicators/history?months=6`, que devuelve los 4 indicadores de los últimos N meses (máximo 12). |
| T7 | Frontend `pages/company/Dashboard.jsx`, según el prototipo de la Figura 23.<br>• Fila superior: 4 tarjetas de indicadores con su valor, la fórmula al pasar el cursor o en un texto pequeño, y «Sin datos» cuando corresponde.<br>• Selector de mes.<br>• Panel izquierdo: distribución ABC con productos y % del valor.<br>• Panel derecho: alertas de reposición, con los productos por reponer.<br>• Debajo se mantienen los KPI de ventas existentes y se agrega un gráfico simple con la evolución de los indicadores en 6 meses. |

**Criterios de aceptación** (con datos construidos en las pruebas y verificados a mano):
- La rotación coincide con el cálculo manual, incluida la reconstrucción del stock inicial.
- La exactitud coincide con la de la última ejecución del ABC.
- El porcentaje inmovilizado coincide con el de `/api/dead-stock`.
- Los quiebres cuentan solo las transiciones a 0 dentro del mes y dividen entre las ventas `pos` + `inventory` del mes.
- Los casos sin datos devuelven nulo.
- `inventory_manager` recibe 403.
- Las empresas están aisladas entre sí.

## HU-021. Generación y exportación de reportes (5 pts)

| Tarea | Detalle |
|---|---|
| T8 | `GET /api/reports/{report}?format=xlsx\|pdf`, solo para `company_admin`, reutilizando la escritura segura de `abc_export.py` (textos como texto y sin caracteres ilegales). Reportes disponibles:<br>• `inventory`: inventario valorizado, con código, producto, categoría, proveedor, stock, costo, valor, ABC, SS, ROP, estado y totales.<br>• `reorder`: productos por reponer, con stock, ROP, faltante (ROP − stock), proveedor y tiempo de entrega.<br>• `dead-stock`: capital inmovilizado; acepta `threshold=90\|180\|365`.<br>• `indicators`: los 4 indicadores del mes, con numeradores, denominadores y fórmulas; acepta `month=AAAA-MM`.<br>• `movements`: movimientos del periodo; acepta `date_from` y `date_to`, con un máximo de 366 días.<br>Cada archivo incluye la empresa, la fecha de emisión y los parámetros. Un reporte desconocido devuelve 404 y los parámetros inválidos devuelven 422. |
| T9 | Frontend `pages/company/Reports.jsx` (`/company/reports`, menú «Reportes», solo administradora): una tarjeta por reporte con su descripción, sus filtros y los botones «Excel» y «PDF». La pantalla también enlaza al reporte ABC existente. |

**Criterios de aceptación:**
- Cada reporte se descarga en los dos formatos, con el contenido esperado. El XLSX se verifica abriéndolo y el PDF por su firma y su tamaño.
- Los valores coinciden con los de los endpoints de origen.
- `inventory_manager` recibe 403.
- Las empresas están aisladas entre sí.

## HU-022. Acceso web multiplataforma (5 pts)

| Tarea | Detalle |
|---|---|
| T10 | Diseño adaptable en `index.css` y en `Layout.jsx`:<br>• Con menos de 900 px, la barra lateral se oculta y se abre con un botón de menú (hamburguesa), y se cierra al navegar.<br>• Las tablas tienen desplazamiento horizontal dentro de su tarjeta.<br>• Las grillas de tarjetas pasan a una columna.<br>• Los modales ocupan el ancho disponible.<br>• El login y el POS se ven bien a 375 px.<br>• La aplicación funciona en los navegadores de uso común: Chrome, Edge y Firefox. |

**Criterio de aceptación:** a 375 × 812 (móvil) y 768 × 1024 (tablet), todas las pantallas se pueden usar sin desplazamiento horizontal de la página. Lo verifica el líder en el navegador.

## Cierre del proyecto

| Tarea | Detalle |
|---|---|
| T11 | Credenciales demo del login: se muestran solo si `VITE_SHOW_DEMO_ACCOUNTS=true`, que se define en `docker-compose.yml` para el entorno de desarrollo. Sin esa variable no aparecen. |
| T12 | Imagen del backend: el argumento de build `INSTALL_DEV` (por defecto `true`) controla si se instalan las herramientas de prueba. Se documenta cómo construir sin ellas. |
| T13 | **Desempeño (ISO/IEC 25010, eficiencia):** script `backend/scripts/perf_check.py` que mide el tiempo de respuesta de los endpoints principales contra el entorno levantado con los datos de prueba: login, productos, movimientos, kardex, ABC (cálculo y reporte), parámetros, capital inmovilizado, indicadores y reportes. Mide 5 repeticiones por endpoint y muestra la mediana y el máximo. La meta es menos de 3 s. **No escribe datos**, salvo el recálculo del ABC, que es idempotente en su efecto. |
| T14 | README: actualizar con los módulos, las variables (`SMTP_*`, `VITE_SHOW_DEMO_ACCOUNTS`, `INSTALL_DEV`), la suite rápida y la completa, y el script de desempeño. |

**Documentación a cargo del líder** (en `docproyecto/`): `manual-usuario.md` (por rol), `tecnico/arquitectura.md`, `tecnico/modelo-datos.md`, `tecnico/api.md` (generado desde OpenAPI), `tecnico/despliegue.md` y `pruebas/matriz-casos-iso25010.md`.

## Definition of Done
- Pruebas de cada criterio de aceptación.
- `pytest` completo al 100 %.
- `alembic check` sin diferencias.
- `npm run build` correcto.
- Script de desempeño con todos los endpoints por debajo de 3 s.
- Verificación en el navegador del dashboard, los reportes, la recuperación de contraseña y la vista móvil y tablet.
- Documentación completa.
- El líder hace el commit tras la revisión.
