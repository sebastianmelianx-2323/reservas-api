"""Hash de contraseñas (PBKDF2, librería estándar) y autenticación con JWT."""
import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import config
from .database import get_db
from .models import Usuario

ITERACIONES = 600_000  # recomendación OWASP para PBKDF2-HMAC-SHA256
ALGORITMO_JWT = "HS256"

oauth2 = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def hashear_password(password: str) -> str:
    sal = secrets.token_bytes(16)
    derivada = hashlib.pbkdf2_hmac("sha256", password.encode(), sal, ITERACIONES)
    return "pbkdf2_sha256${}${}${}".format(
        ITERACIONES,
        base64.b64encode(sal).decode(),
        base64.b64encode(derivada).decode(),
    )


def verificar_password(password: str, guardado: str) -> bool:
    try:
        _, iteraciones, sal_b64, hash_b64 = guardado.split("$")
        derivada = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), base64.b64decode(sal_b64), int(iteraciones)
        )
        # compare_digest evita ataques de tiempo
        return hmac.compare_digest(derivada, base64.b64decode(hash_b64))
    except (ValueError, TypeError):
        return False


def crear_token(email: str) -> str:
    expira = datetime.now(timezone.utc) + timedelta(minutes=config.TOKEN_MINUTOS)
    return jwt.encode({"sub": email, "exp": expira}, config.SECRET_KEY, algorithm=ALGORITMO_JWT)


def usuario_admin(token: str = Depends(oauth2), db: Session = Depends(get_db)) -> Usuario:
    """Dependencia que exige un JWT válido de un usuario administrador."""
    no_autorizado = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token inválido o expirado",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        datos = jwt.decode(token, config.SECRET_KEY, algorithms=[ALGORITMO_JWT])
    except jwt.PyJWTError:
        raise no_autorizado
    usuario = db.scalar(select(Usuario).where(Usuario.email == datos.get("sub")))
    if usuario is None or not usuario.es_admin:
        raise no_autorizado
    return usuario
