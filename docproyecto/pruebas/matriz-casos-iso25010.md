# Matriz de casos de prueba según ISO/IEC 25010

**Referencia:** Tesis, apartado 3.3.3 (cada característica tiene su métrica, su caso de prueba y su responsable), Tabla 6 (Definition of Done) y Tabla 11 (entregable «Matriz de casos de prueba ISO/IEC 25010»).

**Fecha de ejecución:** 29/11/2026 · **Rama:** `feature/modulos-tesis` · **Entorno:** Docker Compose local (PostgreSQL 15, base de pruebas `imvex_test`).

**Responsables**
- **Desarrollo:** subagente desarrollador.
- **QA:** subagente QA.
- **Líder:** verificación independiente y pruebas en el navegador.
- **Usuarios finales:** la administradora y el personal de la empresa, en las pruebas de aceptación.

## Resumen por característica

| Característica | Métrica (apartado 3.3.3) | Meta | Resultado obtenido | Estado |
|---|---|---|---|---|
| Adecuación funcional | % de casos de prueba aprobados (unitarias y de integración) | 100 % | **846 de 846 pruebas aprobadas** (`pytest` completo, 9 min 51 s) | Aprobado |
| Confiabilidad | Casos límite procesados sin errores no controlados | 0 errores no controlados | Todos los casos límite de la tabla de abajo pasan. QA encontró un error 500 con el mes `0001-01`; se corrigió (D-27) | Aprobado |
| Eficiencia de desempeño | Tiempo de respuesta de los endpoints | < 3 s | **Máximo de 0.335 s** en 19 endpoints × 5 repeticiones (`scripts/perf_check.py`) | Aprobado con datos de prueba (ver la nota) |
| Mantenibilidad | Documentación técnica y cobertura de pruebas automatizadas | Documentación completa y cobertura medida | Documentación en `docproyecto/`. **Cobertura del código de la aplicación: 96 %** (3,253 sentencias, 127 sin cubrir). Los algoritmos tienen 100 % | Aprobado |
| Usabilidad | Cuestionario breve de satisfacción tras la interacción con el sistema | Aplicado a los usuarios finales | **No aplicado todavía.** Requiere la sesión de aceptación con la administradora y el personal (Fase 4, Tabla 8) | Pendiente (autores) |
| Seguridad (complementaria, Ley 29733) | Control de acceso por rol, aislamiento entre empresas y protección de credenciales | Sin fugas de datos | Pruebas de 401 y 403 por rol y de aislamiento entre dos empresas en todos los módulos, más la recuperación de contraseña segura (D-26 y D-28) | Aprobado |
| Portabilidad y compatibilidad (HU-022) | Uso en móvil (375 × 812) y tablet (768 × 1024) sin desplazamiento horizontal | Todas las pantallas | 14 rutas de empresa, POS, login y panel del superadmin sin desbordamiento. Menú tipo hamburguesa verificado | Aprobado (verificación manual) |

**Nota sobre el desempeño:** la Tesis pide medir con «el volumen de datos real de la empresa». El entorno de desarrollo tiene la empresa demo, con 4 productos y 244 ventas de prueba importadas. La medición debe repetirse con los datos reales cuando se carguen, con el mismo script: `docker compose exec -T backend python scripts/perf_check.py`.

## Adecuación funcional: módulos de la Tesis

Para cada algoritmo, los resultados se compararon con valores calculados a mano.

| Módulo | Datos de entrada (caso) | Resultado esperado | Resultado obtenido | Archivo de prueba | Estado |
|---|---|---|---|---|---|
| ABC (Tabla 35) | 4 productos de prueba, con el valor de consumo de 365 días | BRA-001 A (57.00 %), FAJ-001 A (78.84 %), TRU-001 C (97.40 %), MED-001 C | Igual | `test_sprint3_abc_unit.py`, `test_sprint3_abc_api.py`, `test_qa_sprint3.py` | Aprobado |
| ABC, cortes | Acumulados de exactamente 80 % y 95 %, valor 0 y empates | ≤ 80 → A; ≤ 95 → B; resto → C; valor 0 → C con «sin historial» | Igual | `test_sprint3_abc_unit.py` | Aprobado |
| SS y ROP (Tabla 36) | BRA-001: demanda diaria del lote de prueba, L = 7, NS = 95 % (Z = 1.645) | SS = 13.73; ROP = 27.42 | 13.73; 27.42, recalculados de forma independiente desde la base | `test_sprint4_reorder_unit.py`, `test_sprint4_reorder_api.py` | Aprobado |
| SS y ROP, estados | Sin historial, < 30 días o L = 0 o nulo | `insufficient_history` o `no_lead_time`, sin error | Igual | `test_sprint4_reorder_unit.py`, `test_qa_sprint4.py` | Aprobado |
| Capital inmovilizado (Tabla 37) | MED-001: última venta el 30/06/2026, hoy 29/11/2026, 120 u × S/ 4.50 | 152 días, S/ 540.00, 21.77 % de S/ 2,480.00 | Igual | `test_sprint5_dead_stock.py`, `test_qa_sprint5.py` | Aprobado |
| Capital inmovilizado, escenario de QA | 9 productos con todos los casos límite | S/ 637.50 de S/ 817.50 (77.98 %), con un máximo de 400 días | Igual | `test_qa_sprint5.py` | Aprobado |
| Alertas (HU-017) | Stock ≤ ROP, segunda ejecución y reposición | 1 alerta, sin duplicados, que se resuelve sola | Igual | `test_sprint5_alerts.py` | Aprobado |
| Rotación (Tabla 3) | Stock inicial reconstruido de 500 y final de 660; costo de ventas 70 | 70 ÷ 580 = 0.12 | 0.12 | `test_sprint6_indicators.py` | Aprobado |
| Rotación, entorno de desarrollo | Noviembre de 2026: costo de ventas importado de S/ 1,014.00 y sin movimientos | 1,014.00 ÷ 2,480.00 = 0.41 | 0.41 (dashboard, verificado en el navegador) | Verificación manual del líder | Aprobado |
| Exactitud ABC | 2 de 3 productos coinciden con su clasificación manual | 66.67 %, igual a `/api/abc/latest` | Igual | `test_sprint6_indicators.py` | Aprobado |
| Quiebres de stock | 3 transiciones a 0 y 4 pedidos `pos` + `inventory` | 75.00 %. Una venta con varias líneas cuenta como 1 pedido | Igual | `test_sprint6_indicators.py`, `test_qa_sprint6.py` | Aprobado |
| Importación (HU-007) | Archivo con filas válidas e inválidas, más reversión del lote | Reporte de rechazadas; la reversión elimina el lote sin tocar el stock | Igual | `test_sprint2_import.py`, `test_qa_sprint2.py` | Aprobado |
| Kardex (HU-010) | Movimientos antes y dentro del rango | Saldo inicial más saldo por fila | Igual | `test_sprint3_kardex.py`, `test_qa_sprint3.py` | Aprobado |
| Reportes (HU-021) | 5 reportes × xlsx y pdf | Mismos valores que los endpoints de origen; firma del PDF y totales | Igual. El inventario suma S/ 2,480.00 y BRA-001 muestra SS 13.73 y ROP 27.42 | `test_sprint6_reports.py`, `test_qa_sprint6.py` | Aprobado |
| Recuperación de contraseña (HU-003) | Solicitud, enlace, cambio, reutilización del enlace | La nueva contraseña entra, la anterior da 401 y el reúso da 400 | Igual: probado en el navegador con un usuario de prueba y en pytest | `test_sprint6_password_reset.py`, `test_qa_sprint6.py` | Aprobado |

## Confiabilidad: casos límite

| Caso | Resultado esperado | Archivo | Estado |
|---|---|---|---|
| Producto sin historial de ventas (ABC, SS y ROP, inmovilizado) | Categoría C «sin historial» o estado «no calculable», sin error | `test_sprint3_abc_unit.py`, `test_sprint4_reorder_unit.py`, `test_sprint5_dead_stock.py` | Aprobado |
| Valores nulos de stock o costo y movimientos con stock previo nulo | Se tratan como 0 o se excluyen, sin error | `test_qa_sprint6.py`, `test_qa_sprint3.py` | Aprobado |
| Cantidades negativas o excesivas, importes > 9,999,999.99 y fechas anteriores a 2000 | 422 | `test_qa_sprint0.py`, `test_qa_sprint2.py`, `test_validation.py`, `test_sprint2_import.py` | Aprobado |
| Salida mayor que el stock y ventas concurrentes sobre el mismo producto | 400, stock nunca negativo (bloqueo de fila) | `test_sales.py` (`test_ventas_concurrentes_no_dejan_stock_negativo`), `test_sprint2_movements.py` | Aprobado |
| Límites del día y del mes en hora de Lima (00:00 y 23:59:59) y cambio de año | Asignación correcta al día y al mes | `test_timezone_uploads.py`, `test_qa_sprint6.py` | Aprobado |
| Mes mal formado, futuro o anterior a 2000-01 | 422, nunca 500 | `test_qa_sprint6.py` | Aprobado (tras la corrección D-27) |
| Inyección de fórmulas y caracteres de control en Excel y PDF | Texto literal; el archivo se genera | `test_qa_sprint3.py`, `test_qa_sprint6.py` | Aprobado |
| Cinco canjes simultáneos del mismo token de recuperación | Exactamente 1 éxito y 4 rechazos | `test_qa_sprint6.py` | Aprobado |

## Eficiencia de desempeño: resultados de `perf_check.py`

Cinco repeticiones por endpoint, el 29/11/2026, en el entorno de desarrollo con los datos de prueba.

| Endpoint | Mediana (s) | Máximo (s) |
|---|---|---|
| Inicio de sesión | 0.327 | 0.335 |
| Productos | 0.018 | 0.029 |
| Movimientos | 0.013 | 0.024 |
| Kardex | 0.014 | 0.021 |
| ABC: cálculo | 0.045 | 0.071 |
| ABC: última ejecución | 0.017 | 0.022 |
| Parámetros SS y ROP | 0.017 | 0.028 |
| Capital inmovilizado | 0.022 | 0.029 |
| Indicadores del mes | 0.058 | 0.070 |
| Historial de indicadores (12 meses) | 0.158 | 0.325 |
| Reportes xlsx y pdf (8 combinaciones) y reporte ABC (2) | 0.020 – 0.049 | 0.023 – 0.182 |
| **Máximo global** | | **0.335 s → cumple la meta de < 3 s** |

El inicio de sesión es el más lento por diseño: bcrypt es costoso a propósito.

## Mantenibilidad: cobertura (pytest-cov 5.0.0)

Se midió solo el código de la aplicación, sin las pruebas, las migraciones ni los scripts.

| Componente | Cobertura |
|---|---|
| `services/abc.py`, `reorder.py`, `dead_stock.py`, `indicators.py`, `demand.py` y `abc_export.py` | 100 % |
| `services/abc_runner.py`, `reorder_runner.py` y `report_export.py` | 99 % |
| `services/reports.py`, `alerts.py`, `sales_import.py`, `password_reset.py` y `dead_stock_runner.py` | 95 – 98 % |
| `services/scheduler.py` | 91 %. Las tareas se prueban llamándolas directamente; no se espera al horario real |
| **Total de la aplicación** | **96 %** |

**Documentación técnica:**
- `tecnico/arquitectura.md`
- `tecnico/modelo-datos.md`
- `tecnico/api.md`
- `tecnico/despliegue.md`
- `tecnico/decisiones.md`
- `tecnico/mapeo-tesis-codigo.md`

**Manual:** `manual-usuario.md`.

## Usabilidad: pendiente de los autores

La Tesis prevé un cuestionario breve de satisfacción aplicado a la administradora y al personal después de usar el sistema (Fase 4). Este paso requiere a los usuarios reales y no se puede simular. Para registrarlo se sugiere esta tabla:

| Usuario (rol) | Fecha | Tareas realizadas | Puntaje de satisfacción | Observaciones | Responsable |
|---|---|---|---|---|---|
| | | | | | |

## Pruebas de aceptación por historia

Los criterios de aceptación de cada historia están en `sprints/sprint-N/backlog.md`. Su verificación se registra en `sprints/sprint-N/review.md`. Las 22 historias (122 puntos) quedaron en «Hecho», con sus pruebas automatizadas. La aprobación formal del Product Owner en el acta de Sprint Review (Tabla 6) corresponde a los autores.
