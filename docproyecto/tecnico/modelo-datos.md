# Modelo de datos

Este documento describe el esquema real de PostgreSQL 15 tras la migración `0008_password_reset` (29/11/2026). Se obtuvo de `information_schema` de la base de desarrollo. La equivalencia con las nueve entidades de la Tabla 34 de la Tesis está en `mapeo-tesis-codigo.md`.

**Convenciones**
- Todas las tablas operativas tienen `company_id`, con FK a `companies` y `ON DELETE CASCADE`.
- Las fechas y horas se guardan como `timestamptz` y el día comercial se interpreta en hora de Lima.
- Los importes son `numeric`.
- Los productos y proveedores no se eliminan: se desactivan con `is_active`. Por eso varias FK hacia `products` usan `NO ACTION`.

## Diagrama de relaciones

```
companies ─┬─< users ──< password_reset_tokens
           ├─< categories ──< products >── suppliers >─┘(company)
           ├── company_settings (1:1)
           ├─< products ─┬─< inventory_movements
           │             ├─< sale_items >── sales >── sales_imports
           │             ├── inventory_parameters (1:1)
           │             ├─< abc_classifications >── abc_runs
           │             ├─< dead_stock_records >── dead_stock_runs
           │             └─< alerts
           └─< (todas las tablas operativas llevan company_id)
```

## Tablas

### Base del sistema (anteriores al proyecto, `init.sql` y migración 0001)

| Tabla | Columnas principales | Notas |
|---|---|---|
| `companies` | `id`, `name`, `ruc`, `address`, `phone`, `email`, `logo_url`, `is_active`, `plan`, `created_at`, `updated_at` | Empresas cliente |
| `users` | `id`, `company_id` (nulo solo para superadmin), `username`, `email`, `full_name`, `hashed_password` (bcrypt), `role` (enum `user_role`), `is_active`, `avatar_url`, `created_at` | `role`: `superadmin`, `company_admin`, `inventory_manager` (migración 0002) o `company_user`. El usuario y el correo no distinguen mayúsculas (Sprint 1) |
| `categories` | `id`, `company_id`, `name`, `description`, `line`, `created_at` | `line` se agregó en la migración 0003 (HU-005) |
| `products` | `id`, `company_id`, `category_id`, `supplier_id`, `code`, `name`, `description`, `unit_cost`, `sale_price`, `stock`, `stock_minimum`, `unit`, `manual_abc`, `is_active`, `created_at`, `updated_at` | `manual_abc` (A, B o C) viene de la migración 0003 y se usa para la exactitud del ABC. `supplier_id` viene de la migración 0005 |
| `inventory_movements` | `id`, `company_id`, `product_id`, `user_id`, `movement_type` (`in`, `out` o `adjustment`), `quantity`, `previous_stock`, `new_stock`, `reason`, `reason_code`, `reference_id`, `created_at` | `reason_code` viene de la migración 0004. `reference_id` es la venta, en las salidas por venta. Alimenta el kardex y la reconstrucción del stock de D-25 |
| `sales` | `id`, `company_id`, `user_id`, `sale_date`, `total_amount`, `discount`, `payment_method`, `notes`, `status`, `source` (`pos`, `inventory` o `import`), `import_id`, `created_at` | `source` e `import_id` vienen de la migración 0004. Las ventas `import` no mueven stock |
| `sale_items` | `id`, `sale_id` (CASCADE), `product_id`, `quantity`, `unit_price`, `subtotal` | Son la fuente de la demanda (D-11) |

### Agregadas por el proyecto

| Tabla | Migración | Columnas principales | Uso |
|---|---|---|---|
| `sales_imports` | 0004 | `id`, `company_id`, `user_id`, `filename`, `file_hash`, `rows_total`, `rows_imported`, `rows_rejected`, `status`, `created_at` | Lotes del historial importado (HU-007). Un lote se puede revertir |
| `suppliers` | 0005 | `id`, `company_id`, `name`, `ruc`, `contact_name`, `phone`, `email`, `lead_time_days`, `is_active`, `created_at` | Proveedores y su tiempo de entrega L (HU-006) |
| `company_settings` | 0005 | `company_id` (PK), `abc_window_days`, `service_level`, `demand_window_days`, `min_history_days`, `dead_stock_days` | Parámetros por empresa. Por defecto: 365 días, 95 %, 180, 30 y 90 |
| `abc_runs` | 0005 | `id`, `company_id`, `user_id`, `trigger` (`manual` o `scheduled`), `executed_at`, `date_from`, `date_to`, `products_count`, `total_consumption_value` | Cada ejecución de la Tabla 35 |
| `abc_classifications` | 0005 | `id`, `run_id` (CASCADE), `company_id`, `product_id`, `units_sold`, `unit_cost`, `consumption_value`, `percentage`, `cumulative_percentage`, `category`, `no_history` | Resultado por producto |
| `inventory_parameters` | 0006 | `id`, `company_id`, `product_id` (CASCADE, uno por producto), `service_level`, `lead_time_override_days`, `service_level_used`, `lead_time_used`, `z_value`, `avg_daily_demand`, `demand_std`, `history_days`, `safety_stock`, `reorder_point`, `status`, `calculated_at` | SS y ROP de la Tabla 36. Guarda los insumos para mostrar la expresión numérica. `status`: `ok`, `insufficient_history` o `no_lead_time` |
| `alerts` | 0007 | `id`, `company_id`, `product_id`, `alert_type` (`reorder` o `dead_stock`), `message`, `stock_at_alert`, `reorder_point_at_alert`, `days_without_rotation`, `immobilized_value`, `created_at`, `is_read`, `read_at`, `read_by`, `resolved_at` | HU-017 y HU-018. No se duplican mientras haya una alerta abierta (D-23) |
| `dead_stock_runs` | 0007 | `id`, `company_id`, `user_id`, `trigger`, `threshold_days`, `executed_at`, `products_count`, `total_immobilized_value`, `inventory_total_value` | Cada detección de la Tabla 37 |
| `dead_stock_records` | 0007 | `id`, `run_id` (CASCADE), `company_id`, `product_id`, `days_without_rotation`, `stock`, `unit_cost`, `immobilized_value`, `last_sale_date` | Productos detectados en cada ejecución |
| `password_reset_tokens` | 0008 | `id`, `user_id` (CASCADE), `token_hash` (único, SHA-256), `expires_at`, `used_at`, `created_at` | HU-003. El token en claro nunca se guarda (D-26) |

## Migraciones (Alembic)

| Revisión | Contenido |
|---|---|
| `0001_baseline` | Esquema base equivalente a `init.sql` |
| `0002_inventory_manager_role` | Valor `inventory_manager` en el enum `user_role` |
| `0003_catalog_line_manual_abc` | `categories.line` y `products.manual_abc` |
| `0004_reason_code_sales_import` | `inventory_movements.reason_code`, `sales.source` y `sales.import_id`, y la tabla `sales_imports` |
| `0005_suppliers_abc` | `suppliers`, `products.supplier_id`, `company_settings`, `abc_runs` y `abc_classifications` |
| `0006_reorder_params` | `inventory_parameters` |
| `0007_alerts_dead_stock` | `alerts`, `dead_stock_runs` y `dead_stock_records` |
| `0008_password_reset` | `password_reset_tokens` |

`alembic check` no reporta diferencias entre los modelos ORM (`backend/models.py`) y el esquema.
