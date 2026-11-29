# Mapeo entre la Tesis y el código

La Tesis (Tabla 34) describe un modelo de nueve entidades para una sola empresa. imvex es multiempresa: todas las tablas operativas llevan `company_id`, y el backend filtra por la empresa del usuario autenticado (JWT). Las tablas existentes conservan sus nombres en inglés. Las nuevas siguen el mismo estilo.

## Entidades

| Tabla 34 (Tesis) | Tabla en imvex | Estado | Observaciones |
|---|---|---|---|
| usuarios | `users` | Existente | `rol` se implementa con el enum `user_role`, que se describe más abajo. `estado` corresponde a `is_active`. `correo` corresponde a `email`; además existe `username`. |
| categorias | `categories` | Existente; se agregó `line` (línea) | Sprint 1 (HU-005), migración 0003 |
| proveedores | `suppliers` | Nueva (migración 0005) | Sprint 3 (HU-006). `tiempo_entrega_dias` corresponde a `lead_time_days`. |
| productos | `products` | Existente; se agregó `manual_abc` (Sprint 1, migración 0003); `supplier_id` en el Sprint 3 | `codigo` corresponde a `code`; `descripcion` a `name` y `description`; `costo_unitario` a `unit_cost`; `precio_venta` a `sale_price`; `stock_actual` a `stock`. |
| movimientos_inventario | `inventory_movements` | Existente | `tipo_movimiento` corresponde a `movement_type`, con los valores `in`, `out` y `adjustment`. Cada salida por venta se registra con `reference_id` igual al id de la venta. |
| clasificacion_abc | `abc_classifications` (detalle) y `abc_runs` (ejecuciones) | Nueva (migración 0005) | Sprint 3 (HU-011 a HU-013). `categoria_abc` corresponde a `category`; `porcentaje_acumulado` a `cumulative_percentage`; `fecha_calculo` a `abc_runs.executed_at`. |
| parametros_inventario | `inventory_parameters` | Nueva (migración 0006) | Sprint 4 (HU-014 a HU-016). `nivel_servicio_objetivo` corresponde a `service_level` (propio) y `service_level_used`; `demanda_promedio` a `avg_daily_demand`; `desviacion_estandar` a `demand_std`; `stock_seguridad` a `safety_stock`; `punto_reorden` a `reorder_point`; `fecha_actualizacion` a `calculated_at`. |
| capital_inmovilizado | `dead_stock_records` (detalle) y `dead_stock_runs` (ejecuciones) | Nueva (migración 0007) | Sprint 5 (HU-018 y HU-019). `dias_sin_rotacion` corresponde a `days_without_rotation`; `valor_inmovilizado` a `immobilized_value`; `fecha_deteccion` a `dead_stock_runs.executed_at`. |
| alertas | `alerts` | Nueva (migración 0007) | Sprint 5 (HU-017). `tipo_alerta` toma los valores `reorder` o `dead_stock`. `estado` es `is_read`. Se agregaron `resolved_at`, `read_at` y `read_by`. |

**Tablas propias de imvex que la Tesis no detalla:**
- `companies`: multiempresa.
- `sales` y `sale_items`: ventas y POS. Son la fuente de la demanda; `sales.source` distingue `pos`, `inventory` e `import` (Sprint 2).
- `sales_imports`: lotes de importación del historial (HU-007, Sprint 2).
- `password_reset_tokens`: HU-003 (Sprint 6, migración 0008). Guarda solo el hash SHA-256 del token, con vencimiento y fecha de uso (D-26).
- `company_settings`: parámetros por empresa.

## Roles

| Actor (Tabla 13) | Rol en imvex | Ámbito |
|---|---|---|
| Administrador del sistema (A003) | `superadmin` | Panel global: empresas y usuarios |
| Administradora (A001) | `company_admin` | Gestión completa de su empresa: configuración, ABC, capital inmovilizado, dashboard y reportes |
| Encargado de inventario (A002) | `inventory_manager` | Productos, categorías, entradas y salidas, kardex y alertas de reposición |
| (No descrito en la Tesis) | `company_user` | Cajero del punto de venta (POS) |

## Algoritmos

| Tesis | Implementación |
|---|---|
| Tabla 35, ClasificarABC | `backend/services/abc.py` (`classify_abc`) y `abc_runner.py` (Sprint 3, implementado) |
| Tabla 36, CalcularStockSeguridadYPuntoReorden | `backend/services/reorder.py` (`compute_reorder`) y `reorder_runner.py` (Sprint 4, implementado) |
| Tabla 37, DetectarCapitalInmovilizado | `backend/services/dead_stock.py` (`detect_dead_stock`) y `dead_stock_runner.py` (Sprint 5, implementado) |

## Indicadores de la Tabla 3 (Sprint 6, HU-020)

Se calculan en `backend/services/indicators.py` según la decisión D-25 y se exponen en `GET /api/dashboard/indicators`.

| Indicador (Tabla 3) | Función | Fórmula implementada |
|---|---|---|
| Índice de rotación de inventario | `rotation` | Costo de ventas del mes ÷ inventario promedio, es decir (valor inicial + valor final) ÷ 2. El stock inicial se reconstruye con los movimientos. |
| Exactitud de la clasificación ABC | `live_indicators` (última ejecución del ABC) | Productos cuya categoría automática coincide con `manual_abc` ÷ productos con clasificación manual × 100 |
| Porcentaje de capital inmovilizado | `live_indicators` (`dead_stock_runner.analyze`) | Valor sin rotación ÷ valor del inventario × 100, con el umbral de la empresa |
| Porcentaje de quiebres de stock | `stockouts` | Movimientos que dejan el stock en 0 ÷ ventas `pos` + `inventory` del mes × 100 |

**Reportes (HU-021):** `backend/services/reports.py`, `report_export.py` y `routers/reports.py`.

Este documento se actualiza al cierre de cada Sprint con las rutas reales.
