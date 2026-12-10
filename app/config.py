"""Configuración leída desde variables de entorno (con valores por defecto para desarrollo)."""
import os
from typing import List


def _lista(valor: str) -> List[str]:
    return [v.strip() for v in valor.split(",") if v.strip()]


def _url_bd(url: str) -> str:
    # Algunos proveedores entregan "postgres://", que SQLAlchemy ya no acepta
    if url.startswith("postgres://"):
        return "postgresql://" + url[len("postgres://"):]
    return url


class Config:
    # SQLite para desarrollo; en Docker se usa PostgreSQL (ver docker-compose.yml)
    DATABASE_URL: str = _url_bd(os.getenv("DATABASE_URL", "sqlite:///./reservas.db"))

    # Clave para firmar los JWT. En producción DEBE venir del entorno.
    SECRET_KEY: str = os.getenv("SECRET_KEY", "cambia-esta-clave-solo-para-desarrollo")
    TOKEN_MINUTOS: int = int(os.getenv("TOKEN_MINUTOS", "60"))

    # Usuario administrador que se crea al iniciar si no existe
    ADMIN_EMAIL: str = os.getenv("ADMIN_EMAIL", "admin@rutasur.test")
    ADMIN_PASSWORD: str = os.getenv("ADMIN_PASSWORD", "admin-demo-2026")

    # Reglas del negocio
    CUPOS_POR_DIA: int = int(os.getenv("CUPOS_POR_DIA", "4"))
    DIAS_MAXIMOS: int = int(os.getenv("DIAS_MAXIMOS", "60"))

    # Si es "1", al iniciar se cargan reservas de ejemplo cuando no hay reservas futuras
    # (útil para la demo pública; en un taller real se deja en "0")
    DATOS_DEMO: bool = os.getenv("DATOS_DEMO", "0") == "1"

    # Orígenes que pueden llamar a la API desde el navegador
    CORS_ORIGINS: List[str] = _lista(
        os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5500,http://127.0.0.1:5500,https://sebastianmelianx-2323.github.io",
        )
    )


config = Config()
