# Sistema de Inventario y Ventas
## Nayeli Paitan - Blake Dev

### Stack: FastAPI · PostgreSQL · React · Docker

Sistema multi-empresa con panel de superadmin(Saas) y módulo de ventas + inventario por empresa.

---

## Inicio rápido

### Requisitos
- Docker Desktop instalado y corriendo
- Puertos 5173, 8000, 5432 libres

### Levantar todo con un comando
```bash
docker-compose up --build
```

Accede a:
| URL | Descripción |
|-----|-------------|
| http://localhost:5173 | Frontend (React) |
| http://localhost:8000/docs | API Docs (Swagger) |
| http://localhost:8000/redoc | API Docs (Redoc) |

---

## Cuentas demo

|     Usuario    |   Contraseña   |              Rol               |
|----------------|----------------|--------------------------------|
| `superadmin`   | `admin123`     | Superadmin (panel de empresas) |
| `demo_admin`   | `empresa123`   | Demo Admin empresa             |
| `demo_userpos` | `empresapos`   | Demo Pos empresa               |
| `demo_almacen` | `almacen123`   | Demo Encargado de inventario   |

Las cuentas demo del login solo se muestran si `VITE_SHOW_DEMO_ACCOUNTS=true` (ya definido para el servicio
`frontend` en `docker-compose.yml`, entorno de desarrollo). Sin esa variable no aparecen.

---

## Módulos

| Módulo | Pantalla / API | Rol |
|--------|----------------|-----|
| Catálogo | Productos, categorías, proveedores | Administradora y encargado de inventario |
| Ventas y POS | Ventas, punto de venta, cierre de caja | Administradora; cajero (POS) |
| Inventario | Movimientos, kardex, importación de historial de ventas | Administradora y encargado |
| Clasificación ABC | `/company/abc`, `/api/abc/*` (recálculo manual y mensual) | Administradora |
| Stock de seguridad y reorden | `/company/parameters`, `/api/parameters` | Administradora y encargado |
| Alertas | `/company/alerts`, `/api/alerts` (reposición y capital inmovilizado) | Administradora y encargado |
| Capital inmovilizado | `/company/dead-stock`, `/api/dead-stock` | Administradora |
| Dashboard de indicadores | `/company`, `/api/dashboard/indicators` (4 indicadores de la Tabla 3) | Administradora |
| Reportes | `/company/reports`, `/api/reports/{report}?format=xlsx\|pdf` | Administradora |
| Recuperación de contraseña | `/forgot-password`, `/reset-password`, `/api/auth/forgot-password` y `/reset-password` | Pública |
| Superadmin (SaaS) | `/admin`, empresas y usuarios | Superadmin |

---

## Migraciones y pruebas

- El esquema se versiona con Alembic (`backend/migrations/`). Al iniciar, `backend/entrypoint.sh` ejecuta
  `alembic upgrade head`; si la base viene de `init.sql` y no tiene `alembic_version`, primero hace
  `alembic stamp 0001_baseline`.
- Pruebas (usan la base `imvex_test` del mismo servidor, que se crea y migra sola):
  ```bash
  docker compose exec backend pytest -q
  ```
  Las pruebas de volumen (p. ej. la importación de 20 000 filas) llevan el marcador `slow`
  (declarado en `backend/pytest.ini`). La suite rápida las excluye:
  ```bash
  docker compose exec backend pytest -q -m "not slow"   # suite rápida
  docker compose exec backend pytest -q                 # suite completa
  ```
- Variables de entorno de referencia: `.env.example`.
- `ENABLE_SCHEDULER=true` (en `docker-compose.yml`) activa el recálculo mensual de la clasificación ABC
  (día 1 a las 02:00, hora de Lima). Las pruebas lo fuerzan a `false`.
- Datos de demostración (solo a mano, nunca automático): crea un lote importado de ventas de prueba
  (`DATOS_DE_PRUEBA_demo.csv`, 12 meses para los 4 productos demo de la empresa de `demo_admin`). Se puede
  revertir desde «Importar historial»:
  ```bash
  docker compose exec -T backend python scripts/seed_demo_sales.py
  ```
- Roles de empresa: `company_admin`, `inventory_manager` (Encargado de inventario) y `company_user` (cajero/POS).

### Variables de entorno de la entrega final

| Variable | Dónde | Descripción |
|----------|-------|-------------|
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | backend | Servidor de correo para la recuperación de contraseña. **Sin `SMTP_HOST`** el enlace se escribe en el log del backend (`docker compose logs backend`) con un `WARNING`. El puerto 465 usa SSL; los demás usan STARTTLS. |
| `FRONTEND_URL` | backend | Base del enlace del correo (`FRONTEND_URL/reset-password?token=...`). Por defecto `http://localhost:5173`. |
| `VITE_SHOW_DEMO_ACCOUNTS` | frontend | `true` muestra las cuentas demo en el login. Sin la variable no aparecen. |
| `INSTALL_DEV` | build del backend | `true` (por defecto) instala también `pytest`. Imagen sin herramientas de prueba: `docker compose build --build-arg INSTALL_DEV=false backend` (o `INSTALL_DEV=false docker compose build backend`). |

El token de recuperación es de un solo uso, vence a los 60 minutos y solo se guarda su hash SHA-256; se permiten
3 solicitudes por usuario por hora y la respuesta es siempre la misma, exista o no la cuenta.

### Suites de pruebas

```bash
docker compose exec backend pytest -q -m "not slow"   # suite rápida
docker compose exec backend pytest -q                 # suite completa (unos 7 minutos)
docker compose exec backend pytest -q tests/test_sprint6_indicators.py tests/test_sprint6_reports.py tests/test_sprint6_password_reset.py   # solo el Sprint 6
```

### Verificación de desempeño (ISO/IEC 25010, eficiencia)

`backend/scripts/perf_check.py` mide el tiempo de respuesta de los endpoints principales (login, productos,
movimientos, kardex, ABC, parámetros, capital inmovilizado, indicadores y reportes) contra el entorno levantado:
5 repeticiones por endpoint, con la mediana y el máximo; la meta es menos de 3 s. **No escribe datos**, salvo el
recálculo del ABC. Termina con código 1 si algún endpoint supera la meta.

```bash
docker compose exec -T backend python scripts/perf_check.py
docker compose exec -T backend python scripts/perf_check.py --base-url http://localhost:8000 --reps 5 --username demo_admin --password empresa123
```

### Acceso desde cualquier dispositivo

El diseño es adaptable: con menos de 900 px la barra lateral se oculta y se abre con el botón de menú; las tablas
se desplazan dentro de su tarjeta, las grillas pasan a una columna y los modales ocupan el ancho disponible.
Se usa en Chrome, Edge y Firefox, en móvil (375 px), tableta (768 px) y escritorio.

---

## Estructura del proyecto

```
imvex/
├── docker-compose.yml          # Orquestación de servicios
├── init.sql                    # Esquema BD + datos demo
│
├── backend/                    # FastAPI (Python)
│   ├── main.py                 # App entry point
│   ├── database.py             # Conexión PostgreSQL (SQLAlchemy)
│   ├── models.py               # Modelos ORM
│   ├── schemas.py              # Schemas Pydantic (validación)
│   ├── auth.py                 # JWT auth helpers
│   ├── requirements.txt
│   ├── Dockerfile
│   └── routers/
│       ├── auth.py             # POST /api/auth/login
│       ├── companies.py        # CRUD empresas (superadmin)
│       ├── products.py         # CRUD productos (por empresa)
│       ├── sales.py            # Registro de ventas
│       ├── inventory.py        # Movimientos, categorías, KPI de ventas
│       ├── dashboard.py        # Indicadores de la Tabla 3 (Sprint 6)
│       ├── reports.py          # Reportes xlsx/pdf (Sprint 6)
│       └── ...                 # suppliers, abc, parameters, alerts, dead_stock, settings, imports
├── backend/services/           # Reglas de negocio: abc, reorder, dead_stock, indicators, reports, password_reset
├── backend/scripts/            # seed_demo_sales.py, perf_check.py
│
└── frontend/                   # React + Vite
    ├── index.html
    ├── vite.config.js
    ├── package.json
    └── src/
        ├── main.jsx            # Entry point
        ├── App.jsx             # Router principal + rutas protegidas
        ├── api.js              # Axios client con interceptors JWT
        ├── index.css           # Design tokens + utilidades globales
        ├── contexts/
        │   └── AuthContext.jsx # Estado global de autenticación
        ├── hooks/
        │   └── useToast.js     # Notificaciones toast
        ├── components/
        │   └── Layout.jsx      # Sidebar + topbar compartido
        └── pages/
            ├── Login.jsx
            ├── admin/
            │   ├── Dashboard.jsx   # KPIs globales del sistema
            │   └── Companies.jsx   # CRUD empresas + usuarios
            └── company/
                ├── Dashboard.jsx   # KPIs de la empresa
                ├── Products.jsx    # CRUD productos
                ├── Categories.jsx  # CRUD categorías
                ├── Sales.jsx       # Registro de ventas (carrito)
                └── Inventory.jsx   # Movimientos de stock
```

---

## Arquitectura

```
Browser (React)
    │  HTTP + JWT
    ▼
FastAPI (Python)         ← Lógica de negocio, algoritmos, validaciones
    │  SQLAlchemy ORM
    ▼
PostgreSQL               ← Datos persistentes multi-empresa
```

### Multi-tenancy
Cada tabla operativa (`products`, `sales`, `categories`, `inventory_movements`) tiene
`company_id` como clave foránea. El backend filtra automáticamente por empresa usando
el JWT del usuario autenticado — ninguna empresa puede ver datos de otra.

---

## API Endpoints principales

### Auth
```
POST /api/auth/login            → Token JWT
GET  /api/auth/me               → Usuario actual
POST /api/auth/forgot-password  → {identifier}: respuesta siempre igual; envía/registra el enlace
POST /api/auth/reset-password   → {token, new_password}: token de un solo uso
```

### Dashboard y reportes (solo administradora)
```
GET /api/dashboard/indicators?month=AAAA-MM          → 4 indicadores, distribución ABC y productos por reponer
GET /api/dashboard/indicators/history?months=6       → indicadores de los últimos N meses (máx. 12)
GET /api/reports/{inventory|reorder|dead-stock|indicators|movements}?format=xlsx|pdf
    dead-stock: threshold=90|180|365 · indicators: month=AAAA-MM · movements: date_from, date_to (máx. 366 días)
```

### Admin (requiere superadmin)
```
GET    /api/admin/companies              → Listar empresas
POST   /api/admin/companies              → Crear empresa
PUT    /api/admin/companies/{id}         → Actualizar empresa
DELETE /api/admin/companies/{id}         → Eliminar empresa
GET    /api/admin/companies/{id}/users   → Usuarios de empresa
POST   /api/admin/companies/{id}/users   → Crear usuario para empresa
GET    /api/admin/companies/stats/summary → Estadísticas globales
```

### Productos (requiere login empresa)
```
GET    /api/products          → Listar (filtros: search, category_id, low_stock)
POST   /api/products          → Crear producto
PUT    /api/products/{id}     → Actualizar producto
DELETE /api/products/{id}     → Desactivar producto
POST   /api/products/{id}/reactivate → Reactivar producto (GET /api/products?include_inactive=true: solo administradora)
```

### Proveedores, kardex y clasificación ABC
```
GET/POST/PUT/DELETE /api/suppliers          → Proveedores (lectura: administradora y encargado; escritura: administradora)
GET    /api/inventory/kardex/{product_id}   → Kardex (date_from, date_to en días de Lima)
POST   /api/abc/run                         → Ejecutar la clasificación ABC (administradora)
GET    /api/abc/latest | /runs | /runs/{id} → Última ejecución, historial y detalle
GET    /api/abc/runs/{id}/export?format=xlsx|pdf → Reporte exportable
```

### Ventas
```
GET    /api/sales             → Historial de ventas
POST   /api/sales             → Registrar venta (descuenta stock automáticamente)
GET    /api/sales/{id}        → Detalle de venta
```

### Inventario
```
GET    /api/inventory/categories        → Listar categorías
POST   /api/inventory/categories        → Crear categoría
DELETE /api/inventory/categories/{id}   → Eliminar categoría
GET    /api/inventory/movements         → Historial de movimientos
POST   /api/inventory/movements         → Registrar movimiento (in/out/adjustment)
GET    /api/inventory/dashboard         → KPIs del dashboard
```

---

## Desarrollo sin Docker

### Backend
```bash
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
DATABASE_URL=postgresql://admin:admin123@localhost:5432/inventory_system alembic upgrade head && uvicorn main:app --reload
```

### Frontend
```bash
cd frontend
npm install
VITE_API_URL=http://localhost:8000 npm run dev
```

---

## Alcance de la Tesis (Capítulo IV)
- [x] Clasificación ABC dinámica por historial de ventas + costo
- [x] Cálculo automático de stock de seguridad (SS = Z × σd × √L)
- [x] Punto de reorden dinámico (ROP = demanda promedio × lead time + SS)
- [x] Detección de capital inmovilizado (productos sin rotación)
- [x] Dashboard con los 4 indicadores de la Tabla 3
- [x] Reportes exportables en Excel y PDF
- [x] Recuperación de contraseña y acceso desde cualquier dispositivo
- [x] Importación de historial de ventas (CSV/Excel)
- [ ] Módulo de compras / órdenes a proveedores (fuera del alcance)
