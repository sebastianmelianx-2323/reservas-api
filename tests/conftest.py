import os
import tempfile
from datetime import timedelta

import pytest

# La base de pruebas se define ANTES de importar la app.
# En CI se usa PostgreSQL con TEST_DATABASE_URL; en local, un SQLite temporal.
_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL") or f"sqlite:///{_tmp}/test.db"
os.environ["ADMIN_EMAIL"] = "admin@test.cl"
os.environ["ADMIN_PASSWORD"] = "clave-de-prueba"
os.environ["CUPOS_POR_DIA"] = "2"

from fastapi.testclient import TestClient  # noqa: E402

from app import security, servicios  # noqa: E402
from app.database import Base, engine  # noqa: E402
from app.main import app, preparar_base_de_datos  # noqa: E402

security.ITERACIONES = 1_000  # acelera las pruebas; en producción se usan 600.000


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    preparar_base_de_datos()
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(engine)


@pytest.fixture()
def token(client):
    r = client.post(
        "/api/auth/login", data={"username": "admin@test.cl", "password": "clave-de-prueba"}
    )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def dia_habil(desde_hoy: int = 1):
    """Devuelve el primer día de lunes a sábado a partir de hoy + N días."""
    d = servicios.hoy() + timedelta(days=desde_hoy)
    while d.weekday() == 6:
        d += timedelta(days=1)
    return d


def proximo_domingo():
    d = servicios.hoy() + timedelta(days=1)
    while d.weekday() != 6:
        d += timedelta(days=1)
    return d


def reserva(**cambios):
    datos = {
        "nombre": "Ana Pérez",
        "correo": "ana@example.com",
        "plan": "completa",
        "fecha": dia_habil(3).isoformat(),
        "detalle": "Frenos chirrían",
    }
    datos.update(cambios)
    return datos
