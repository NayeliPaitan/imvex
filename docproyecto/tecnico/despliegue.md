# Guía de despliegue

## Requisitos
- Docker Desktop (o Docker Engine con Compose v2).
- Puertos libres: 5173 (frontend), 8000 (backend) y 5432 (PostgreSQL).

## Puesta en marcha (entorno de desarrollo o demostración)
1. Clonar el repositorio y entrar a la carpeta `imvex`.
2. Copiar `.env.example` a `.env` y ajustar los valores. Como mínimo, cambiar `SECRET_KEY` en un entorno real.
3. Levantar los servicios:
   ```
   docker compose up -d --build
   ```
4. Al arrancar, el backend ejecuta `backend/entrypoint.sh`:
   - si la base fue creada por `init.sql` y no tiene la tabla `alembic_version`, la marca con `alembic stamp 0001_baseline`;
   - luego ejecuta `alembic upgrade head`;
   - después inicia uvicorn.
5. Acceso:
   - Frontend: http://localhost:5173
   - Documentación de la API: http://localhost:8000/docs

**Volumen nuevo:** `init.sql` crea el esquema base y los datos demo (empresa «EMPRESA DEMO», 4 productos y las cuentas demo del README). Las migraciones de Alembic agregan el resto del modelo.

## Variables de entorno

| Variable | Uso | Valor por defecto o ejemplo |
|---|---|---|
| `DATABASE_URL` | Conexión del backend | `postgresql://admin:admin123@db:5432/inventory_system` |
| `TEST_DATABASE_URL` | Base de pruebas (pytest) | `.../imvex_test` |
| `SECRET_KEY` | Firma de los JWT | **Cambiar en producción** |
| `ALGORITHM` | Algoritmo de los JWT | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Vigencia del token | `480` |
| `APP_TIMEZONE` | Día comercial | `America/Lima` |
| `ENABLE_SCHEDULER` | Tareas programadas (ABC mensual y detección diaria) | `true` (en las pruebas, `false`) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | Envío de los correos de recuperación de contraseña | Vacías: el enlace se escribe en el log del backend |
| `FRONTEND_URL` | Base del enlace de recuperación | `http://localhost:5173` |
| `VITE_SHOW_DEMO_ACCOUNTS` | Muestra las cuentas demo en el login (solo desarrollo) | `true` en `docker-compose.yml`; sin definir, no se muestran |
| `INSTALL_DEV` (argumento de build) | Instala las herramientas de prueba en la imagen del backend | `true`; usar `false` para una imagen sin pruebas |

**Configurar el correo (ejemplo con Gmail):**
1. Activar la verificación en dos pasos de la cuenta.
2. Crear una «contraseña de aplicación».
3. Definir `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USER` y `SMTP_FROM` con la dirección de la cuenta, y `SMTP_PASSWORD` con la contraseña de aplicación.
4. Recrear el backend: `docker compose up -d backend`.

## Operación habitual

| Acción | Comando |
|---|---|
| Ver los logs del backend (incluye el enlace de recuperación sin SMTP) | `docker compose logs -f backend` |
| Aplicar migraciones manualmente | `docker compose exec backend alembic upgrade head` |
| Suite de pruebas rápida y completa | `docker compose exec backend pytest -m "not slow" -q` y `docker compose exec backend pytest -q` |
| Cargar datos de prueba (opcional y reversible) | `docker compose exec -T backend python scripts/seed_demo_sales.py` (se revierte desde «Importar historial») |
| Medir el desempeño (meta < 3 s por endpoint) | `docker compose exec -T backend python scripts/perf_check.py` |
| Aplicar cambios de `docker-compose.yml` | `docker compose up -d <servicio>` (recrea el contenedor; un `restart` no basta) |
| El frontend sirve una versión antigua tras editar archivos (Windows) | `docker compose restart frontend` |

## Consideraciones para producción
- Cambiar `SECRET_KEY` y las credenciales de PostgreSQL. No publicar el puerto 5432.
- Construir el backend con `INSTALL_DEV=false` y no definir `VITE_SHOW_DEMO_ACCOUNTS`.
- Servir el frontend compilado (`npm run build`) detrás de un servidor web con HTTPS, en lugar del servidor de desarrollo de Vite.
- Restringir CORS al dominio del frontend.
- Mantener un solo worker del backend, porque el planificador corre dentro del proceso. Con varios workers, las tareas se ejecutarían más de una vez.
- Respaldar periódicamente el volumen `postgres_data`.
- Cada migración tiene su función `downgrade`. La de `0004` pierde la marca de origen de las ventas importadas, así que no se recomienda revertir migraciones con datos reales.
