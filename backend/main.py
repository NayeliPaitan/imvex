from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from routers import auth, companies, products, sales, inventory, users, imports, suppliers, abc, settings, parameters
from services import scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Recálculo mensual de la clasificación ABC (HU-012); desactivado en pruebas (ENABLE_SCHEDULER=false).
    if scheduler.scheduler_enabled():
        scheduler.start_scheduler()
    yield
    scheduler.stop_scheduler()

app = FastAPI(
    title="Sistema de Inventario y Ventas",
    description="API para la gestión de inventario y ventas con soporte multi-empresa",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(companies.router)
app.include_router(products.router)
app.include_router(sales.router)
app.include_router(inventory.router)
app.include_router(users.router)
app.include_router(imports.router)
app.include_router(suppliers.router)
app.include_router(abc.router)
app.include_router(settings.router)
app.include_router(parameters.router)


@app.get("/")
def root():
    return {"message": "Sistema de Inventario API v1.0", "docs": "/docs"}


@app.get("/health")
def health():
    return {"status": "ok"}
