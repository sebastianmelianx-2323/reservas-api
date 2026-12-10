"""Tablas de la base de datos."""
import enum
from datetime import date, datetime, timezone
from typing import List, Optional

from sqlalchemy import Date, DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def ahora() -> datetime:
    return datetime.now(timezone.utc)


class EstadoReserva(str, enum.Enum):
    pendiente = "pendiente"
    confirmada = "confirmada"
    completada = "completada"
    cancelada = "cancelada"


# Cambios de estado permitidos (máquina de estados simple)
TRANSICIONES = {
    EstadoReserva.pendiente: {EstadoReserva.confirmada, EstadoReserva.cancelada},
    EstadoReserva.confirmada: {EstadoReserva.completada, EstadoReserva.cancelada},
    EstadoReserva.completada: set(),
    EstadoReserva.cancelada: set(),
}


class Plan(Base):
    __tablename__ = "planes"

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    nombre: Mapped[str] = mapped_column(String(60))
    precio: Mapped[int] = mapped_column(Integer)  # CLP
    descripcion: Mapped[str] = mapped_column(String(200))

    reservas: Mapped[List["Reserva"]] = relationship(back_populates="plan")


class Reserva(Base):
    __tablename__ = "reservas"

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(12), unique=True, index=True)
    nombre: Mapped[str] = mapped_column(String(80))
    correo: Mapped[str] = mapped_column(String(120), index=True)
    fecha: Mapped[date] = mapped_column(Date, index=True)
    detalle: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    estado: Mapped[EstadoReserva] = mapped_column(
        Enum(EstadoReserva, name="estado_reserva"), default=EstadoReserva.pendiente, index=True
    )
    creada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)
    actualizada_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora, onupdate=ahora
    )

    plan_id: Mapped[int] = mapped_column(ForeignKey("planes.id"))
    plan: Mapped[Plan] = relationship(back_populates="reservas")


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    hash_password: Mapped[str] = mapped_column(String(200))
    es_admin: Mapped[bool] = mapped_column(default=False)
