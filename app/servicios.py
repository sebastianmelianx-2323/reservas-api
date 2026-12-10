"""Reglas del negocio, separadas de los endpoints para poder probarlas fácilmente."""
import secrets
from datetime import date, datetime, timedelta
from typing import List, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import config
from .models import EstadoReserva, Plan, Reserva

ZONA = ZoneInfo("America/Santiago")
ALFABETO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sin 0/O ni 1/I para evitar confusiones


class ErrorNegocio(Exception):
    """Error de validación de una regla de negocio (se responde con 409 o 422)."""

    def __init__(self, mensaje: str, codigo_http: int = 422):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.codigo_http = codigo_http


def hoy() -> date:
    return datetime.now(ZONA).date()


def taller_abierto(dia: date) -> bool:
    """El taller atiende de lunes a sábado."""
    return dia.weekday() != 6


def validar_fecha(fecha: date) -> None:
    if fecha <= hoy():
        raise ErrorNegocio("La fecha debe ser a partir de mañana")
    if fecha > hoy() + timedelta(days=config.DIAS_MAXIMOS):
        raise ErrorNegocio(f"Solo se puede reservar hasta {config.DIAS_MAXIMOS} días adelante")
    if not taller_abierto(fecha):
        raise ErrorNegocio("El taller no atiende los domingos")


def cupos_ocupados(db: Session, fecha: date) -> int:
    return db.scalar(
        select(func.count(Reserva.id)).where(
            Reserva.fecha == fecha, Reserva.estado != EstadoReserva.cancelada
        )
    ) or 0


def generar_codigo(db: Session) -> str:
    while True:
        codigo = "RS-" + "".join(secrets.choice(ALFABETO) for _ in range(6))
        if db.scalar(select(Reserva.id).where(Reserva.codigo == codigo)) is None:
            return codigo


def buscar_plan(db: Session, codigo: str) -> Plan:
    plan = db.scalar(select(Plan).where(Plan.codigo == codigo))
    if plan is None:
        raise ErrorNegocio("El plan no existe")
    return plan


def crear_reserva(
    db: Session, nombre: str, correo: str, plan_codigo: str, fecha: date, detalle: Optional[str]
) -> Reserva:
    validar_fecha(fecha)
    plan = buscar_plan(db, plan_codigo)

    if cupos_ocupados(db, fecha) >= config.CUPOS_POR_DIA:
        raise ErrorNegocio("No quedan cupos para esa fecha", codigo_http=409)

    # Evita reservas duplicadas de la misma persona para el mismo día
    duplicada = db.scalar(
        select(Reserva.id).where(
            Reserva.correo == correo.lower(),
            Reserva.fecha == fecha,
            Reserva.estado != EstadoReserva.cancelada,
        )
    )
    if duplicada is not None:
        raise ErrorNegocio("Ya tienes una reserva para ese día", codigo_http=409)

    reserva = Reserva(
        codigo=generar_codigo(db),
        nombre=nombre,
        correo=correo.lower(),
        plan=plan,
        fecha=fecha,
        detalle=detalle,
    )
    db.add(reserva)
    db.commit()
    db.refresh(reserva)
    return reserva


def disponibilidad(db: Session, desde: date, dias: int) -> List[dict]:
    hasta = desde + timedelta(days=dias - 1)
    filas = db.execute(
        select(Reserva.fecha, func.count(Reserva.id))
        .where(
            Reserva.fecha.between(desde, hasta), Reserva.estado != EstadoReserva.cancelada
        )
        .group_by(Reserva.fecha)
    ).all()
    ocupados = {f: n for f, n in filas}

    resultado = []
    for i in range(dias):
        dia = desde + timedelta(days=i)
        abierto = taller_abierto(dia) and dia > hoy()
        libres = max(config.CUPOS_POR_DIA - ocupados.get(dia, 0), 0) if abierto else 0
        resultado.append({"fecha": dia, "cupos_libres": libres, "abierto": abierto})
    return resultado
