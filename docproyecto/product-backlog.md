# Product Backlog

Fuente: `Tesis.docx`, Tabla 26 (backlog ajustado a riesgos, orden por valor asignado), Tabla 28/29 (puntos) y Tabla 11 (Sprint de entrega). El Sprint 0 es una adición del plan de desarrollo (estabilización del código existente) y no consume puntos del backlog de la Tesis.

Estado: **Pendiente** · **En curso** · **Hecho** (cumple la Definition of Done de la Tabla 6).

## Historias de usuario

| ID | Historia | Puntos | Sprint (Tabla 11) | Sprint de ejecución | Estado |
|---|---|---|---|---|---|
| HU-001 | Inicio de sesión con token JWT | 5 | 1 | 1 | Hecho |
| HU-002 | Registro de usuarios y asignación de roles | 5 | 1 | 1 | Hecho |
| HU-003 | Recuperación de contraseña | 3 | 6 | 6 | Pendiente |
| HU-004 | Registro y edición de productos (proveedor: Sprint 3) | 5 | 1 | 1 | Hecho |
| HU-005 | Organización por categoría y línea | 3 | 1 | 1 | Hecho |
| HU-006 | Registro de proveedores y tiempo de entrega | 3 | 3 | 3 | Pendiente |
| HU-007 | Importación del historial de ventas (Excel/CSV) | 8 | 2 | 2 | Pendiente |
| HU-008 | Registro de entradas de mercadería | 5 | 2 | 2 | Pendiente |
| HU-009 | Registro de salidas por venta | 5 | 2 | 2 | Pendiente |
| HU-010 | Consulta del kardex por producto | 5 | 3 | 3 | Pendiente |
| HU-011 | Clasificación automática ABC | 8 | 3 | 3 | Pendiente |
| HU-012 | Recálculo periódico de la clasificación ABC | 5 | 3 | 3 | Pendiente |
| HU-013 | Reporte exportable de clasificación ABC | 5 | 3 | 3 | Pendiente |
| HU-014 | Configuración de nivel de servicio y lead time | 5 | 4 | 4 | Pendiente |
| HU-015 | Cálculo del stock de seguridad | 8 | 4 | 4 | Pendiente |
| HU-016 | Cálculo del punto de reorden | 8 | 4 | 4 | Pendiente |
| HU-017 | Alertas de punto de reorden | 5 | 5 | 5 | Pendiente |
| HU-018 | Detección de productos sin rotación | 8 | 5 | 5 | Pendiente |
| HU-019 | Valorización del capital inmovilizado | 5 | 5 | 5 | Pendiente |
| HU-020 | Dashboard de indicadores de inventario | 8 | 6 | 6 | Pendiente |
| HU-021 | Generación y exportación de reportes | 5 | 6 | 6 | Pendiente |
| HU-022 | Acceso web multiplataforma | 5 | 6 | 6 | Pendiente |
| | **Total historias de usuario** | **122** | | | |

## Historias de riesgo

| ID | Riesgo | Puntos | Respuesta (Tabla 25) | Cómo se atiende en el desarrollo |
|---|---|---|---|---|
| HR-001 | Disponibilidad limitada del equipo | 8 | Mitigar | Trabajo por Sprints con alcance cerrado y revisión al cierre de cada uno |
| HR-002 | Datos históricos incompletos o inconsistentes | 8 | Mitigar | Validaciones de la importación con reporte de filas rechazadas (Sprint 2); productos sin historial suficiente se reportan como «no calculables» |
| HR-003 | Baja disponibilidad de la administradora | 5 | Mitigar | Entorno de demostración reproducible con Docker para revisión asíncrona |
| HR-004 | Estacionalidad de la demanda | 5 | Mitigar | Ventana de cálculo de la demanda configurable y recálculo bajo demanda (Sprint 4) |
| HR-005 | Fallas de conectividad o del entorno | 0 | Aceptar | Entorno reproducible con Docker Compose |
| HR-006 | Cambios en los requerimientos | 3 | Mitigar | Las solicitudes de cambio se registran y se llevan al siguiente Sprint |
| | **Total historias de riesgo** | **29** | | |

**Total del backlog: 151 puntos** (Tabla 26).

## Sprint 0 (adición del plan de desarrollo)

| ID | Ítem | Estado |
|---|---|---|
| S0-01 | Rama de trabajo, Alembic con línea base, infraestructura de pruebas (pytest) y `.env.example` | Hecho |
| S0-02 | Rol `inventory_manager` (Encargado de inventario) y guardas por rol | Hecho |
| S0-03 | Correcciones de integridad de datos y aislamiento entre empresas | Hecho |
