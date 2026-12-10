"""Punto de entrada de la API de reservas del taller Ruta Sur Bike Lab."""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, text

from .config import config
from .database import Base, SessionLocal, engine
from .models import Plan, Usuario
from .routers import admin, publico
from .security import hashear_password, verificar_password
from .servicios import ErrorNegocio

PLANES_INICIALES = [
    ("basica", "Básica", 19990, "Ajuste de cambios y frenos, lubricación y revisión general."),
    ("completa", "Completa", 39990, "Básica + limpieza de transmisión, centrado de ruedas y purga."),
    ("pro-enduro", "Pro Enduro", 79990, "Completa + servicio de suspensión y revisión de rodamientos."),
]


def preparar_base_de_datos() -> None:
    """Crea las tablas y carga los datos iniciales si no existen."""
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if db.scalar(select(Plan.id).limit(1)) is None:
            db.add_all(
                Plan(codigo=c, nombre=n, precio=p, descripcion=d) for c, n, p, d in PLANES_INICIALES
            )
        admin = db.scalar(select(Usuario).where(Usuario.email == config.ADMIN_EMAIL))
        if admin is None:
            db.add(
                Usuario(
                    email=config.ADMIN_EMAIL,
                    hash_password=hashear_password(config.ADMIN_PASSWORD),
                    es_admin=True,
                )
            )
        elif not verificar_password(config.ADMIN_PASSWORD, admin.hash_password):
            # Permite cambiar la clave del administrador desde la variable de entorno
            admin.hash_password = hashear_password(config.ADMIN_PASSWORD)
        db.commit()


@asynccontextmanager
async def ciclo_de_vida(_: FastAPI):
    preparar_base_de_datos()
    if config.DATOS_DEMO:
        from .demo import generar, hay_reservas_futuras

        # En la demo, los datos se renuevan cuando ya no quedan reservas desde hoy en adelante
        if not hay_reservas_futuras():
            generar(limpiar=True)
    yield


app = FastAPI(
    title="API de reservas · Ruta Sur Bike Lab",
    description=(
        "Backend del taller ficticio de bicicletas MTB. Gestiona planes, disponibilidad y "
        "reservas, con un panel de administración protegido por JWT."
    ),
    version="1.0.0",
    lifespan=ciclo_de_vida,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(ErrorNegocio)
async def manejar_error_negocio(_: Request, error: ErrorNegocio):
    return JSONResponse(status_code=error.codigo_http, content={"detail": error.mensaje})


app.include_router(publico.router)
app.include_router(admin.router)

# Panel de administración (HTML + JS estático que consume la misma API)
app.mount(
    "/admin",
    StaticFiles(directory=Path(__file__).parent / "static", html=True),
    name="admin",
)


@app.get("/", include_in_schema=False)
def inicio():
    return RedirectResponse("/docs")


@app.get("/health", tags=["Sistema"], summary="Estado del servicio y la base de datos")
def health():
    with engine.connect() as conexion:
        conexion.execute(text("SELECT 1"))
    return {"estado": "ok", "base_de_datos": engine.dialect.name}
