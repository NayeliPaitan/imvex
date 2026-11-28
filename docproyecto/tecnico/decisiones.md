# Decisiones de implementación

Registro de las decisiones que la Tesis no fija de manera explícita y que se tomaron durante el desarrollo. Cada entrada indica el motivo y dónde se aplica.

| N.° | Fecha | Decisión | Motivo | Aplicación |
|---|---|---|---|---|
| D-01 | 28/11/2026 | Rol nuevo `inventory_manager` para el Encargado de inventario; `company_user` sigue siendo el cajero del POS. | La Tesis distingue a la Administradora y al Encargado de inventario (Tabla 13). imvex ya tenía un rol de cajero. Lo decidieron los autores. | Sprint 0 |
| D-02 | 28/11/2026 | Recuperación de contraseña por correo (SMTP) con token de un solo uso y vencimiento. Sin SMTP configurado, el enlace se escribe en el log del backend. | HU-003 exige restablecer el acceso «sin depender del área técnica». Lo decidieron los autores. | Sprint 6 |
| D-03 | 28/11/2026 | Migraciones con Alembic. `init.sql` se conserva para crear los datos demo en un volumen nuevo. | `create_all` no modifica tablas existentes, y el modelo crece en cada Sprint. | Sprint 0 |
| D-04 | 28/11/2026 | La demanda de los algoritmos se calcula con las ventas registradas (`sale_items` de ventas completadas) más el historial importado. El historial importado no mueve stock. | La Tesis calcula la demanda a partir del historial de ventas (apartado 4.4.3). Importar ventas pasadas no debe alterar el stock actual. | Sprints 2 a 5 |
| D-05 | 28/11/2026 | Valores por defecto configurables por empresa: nivel de servicio 95 %, ventana de demanda de 180 días, mínimo de 30 días de historial y umbral de stock muerto de 90 días. | La Tesis no fija esos valores, salvo el umbral de 90 días (apartado 3.2.5). La ventana configurable responde al riesgo HR-004. | Sprints 4 y 5 |
| D-06 | 28/11/2026 | Factor Z con `statistics.NormalDist().inv_cdf` de la biblioteca estándar de Python. | Evita agregar dependencias para un único cálculo. | Sprint 4 |
| D-07 | 28/11/2026 | Recálculo periódico del ABC: botón «Recalcular» y un job mensual con APScheduler. | Tabla 5: «recálculo periódico mensual». | Sprint 3 |
| D-08 | 28/11/2026 | Reportes generados en el backend: Excel con `openpyxl` y PDF con `reportlab`. | Tabla 5: exportación en PDF y Excel. | Sprints 3 y 6 |
| D-09 | 28/11/2026 | Detección de capital inmovilizado: si un producto no tiene entradas registradas, se usa como referencia de antigüedad la fecha de su primera venta. | El pseudocódigo (Tabla 37) solo contempla la primera entrada. Los productos con historial importado pueden no tener entradas. | Sprint 5 |
| D-10 | 28/11/2026 | Sprint 0 de estabilización antes de las historias de la Tesis. | Los errores de integridad (cantidades negativas, sobreventa, mezcla de datos entre empresas) afectarían los cálculos de los algoritmos. Lo decidieron los autores. | Sprint 0 |
