# Sprint 6: Revisión (Sprint Review)

**Fecha:** 29/11/2026 · **Rama:** `feature/modulos-tesis`

**Incremento 6 (Tabla 11):** se completaron HU-003, HU-020, HU-021 y HU-022, que suman 21 puntos. Con este incremento el backlog de la Tesis queda completo: **22 de 22 historias y 122 de 122 puntos**. También se cerraron la documentación, la matriz ISO/IEC 25010 y la medición de desempeño.

## Resultado por historia

| Historia | Resultado | Evidencia principal |
|---|---|---|
| HU-003. Recuperación de contraseña | Hecha | Migración `0008` con `password_reset_tokens`, que guarda solo el hash SHA-256. La respuesta es siempre la misma, el token vence a los 60 minutos y es de un solo uso, y se permiten 3 solicitudes por hora (D-26). El correo se envía por SMTP en segundo plano; sin SMTP configurado, el enlace se escribe en el log (D-02 y D-28). |
| HU-020. Dashboard de indicadores | Hecha | `services/indicators.py` calcula los 4 indicadores de la Tabla 3 (D-25). El dashboard sigue la Figura 23 e incluye el selector de mes, las tarjetas con la fórmula y el cálculo, la distribución ABC, las alertas de reposición y la evolución de 6 meses. |
| HU-021. Reportes | Hecha | Cinco reportes en Excel y PDF: inventario valorizado, productos por reponer, capital inmovilizado, indicadores y movimientos. Más la pantalla «Reportes». |
| HU-022. Acceso multiplataforma | Hecha | Diseño adaptable con menú tipo hamburguesa por debajo de 900 px, tablas con desplazamiento dentro de su tarjeta y grillas de una columna. |

**Cierre técnico:**
- Las cuentas demo solo se muestran con `VITE_SHOW_DEMO_ACCOUNTS`.
- Imagen del backend sin herramientas de prueba con `INSTALL_DEV=false`.
- `scripts/perf_check.py`.
- README actualizado.
- `pytest-cov` para medir la cobertura.

## Verificación del líder (navegador y API)

| Prueba | Esperado | Obtenido |
|---|---|---|
| Rotación de noviembre de 2026 (entorno de desarrollo) | Costo de ventas S/ 1,014.00, recalculado con SQL ÷ S/ 2,480.00 = 0.41 | 0.41 |
| Capital inmovilizado en el dashboard | 21.77 % (igual que en el Sprint 5) | 21.77 % |
| Exactitud ABC y quiebres | «Sin datos»: no hay clasificación manual ni ventas del POS en el mes | «Sin datos» |
| 10 descargas de reportes | `%PDF-` o ZIP de xlsx, con status 200 | Todas correctas. El xlsx de inventario coincide con la pantalla: S/ 2,480.00 y BRA-001 con SS 13.73 y ROP 27.42 |
| Reporte desconocido o formato inválido | 404 o 422 | 404 / 422 |
| Recuperación de punta a punta con el usuario de prueba `prueba_reset` (creado y luego desactivado) | Mensaje genérico, enlace en el log, cambio con redirección y aviso | Correcto. La contraseña nueva da 200, la anterior 401 y el reúso del enlace 400 |
| El token sale de la URL al abrir el enlace (corrección de QA) | La barra queda en `/reset-password` y el formulario sigue funcionando | Correcto |
| Mes 1999-12, 2000-01 y 2026-11 | 422, 200 y 200 | 422, 200 y 200 |
| Vista móvil (375 × 812) y tablet (768 × 1024) | Ninguna ruta se desborda horizontalmente; el menú se abre y se cierra al navegar | 14 rutas de empresa sin desbordamiento; el menú funciona |

## Control de calidad
- **Pruebas del Sprint:** 65 del desarrollo más 83 de QA (`test_qa_sprint6.py`), con valores calculados a mano en los comentarios.
- **Defectos de QA:** no hubo defectos de severidad alta ni media que incumplieran un criterio de aceptación.
  - Se corrigieron:
    - el mes `0001-01`, que provocaba un error 500 (D-27);
    - la diferencia en el tiempo de respuesta de «olvidé mi contraseña», que permitía saber si una cuenta existe;
    - el token visible en la URL (D-28).
  - Se aceptaron y documentaron (D-28):
    - no hay un límite por IP;
    - los JWT siguen vigentes hasta que vencen después de un cambio de contraseña;
    - la rotación incluye en el costo de ventas lo vendido de productos ya inactivos, según D-25.
- **Resultado final:**
  - `846 passed`;
  - `alembic check` sin diferencias (`0008_password_reset`);
  - `npm run build` correcto;
  - cobertura del 96 % en el código de la aplicación;
  - desempeño con un máximo de 0.335 s.

## Datos generados en el entorno de desarrollo
- El usuario de prueba `prueba_reset`, de la EMPRESA DEMO, ahora **inactivo**.
- Cinco ejecuciones del ABC hechas por `perf_check.py`.
- No se modificaron las cuentas demo, el lote de prueba, las detecciones ni la alerta.

## Pendientes para los autores (no los puede hacer el equipo de desarrollo)
- Configurar el SMTP real (`tecnico/despliegue.md`).
- Cargar los datos reales de la empresa y repetir `perf_check.py`.
- Aplicar el cuestionario de usabilidad.
- Firmar las actas de Sprint Review, capacitación y conformidad.
- Decidir la observación sobre la regla literal de la Tabla 35. Con la regla tal como está escrita, TRU-001 queda en C.
