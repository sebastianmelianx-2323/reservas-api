"""Esquemas Pydantic: definen y validan lo que entra y sale de la API."""
from datetime import date, datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from .models import EstadoReserva


class PlanSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    codigo: str
    nombre: str
    precio: int
    descripcion: str


class ReservaEntrada(BaseModel):
    nombre: str = Field(min_length=2, max_length=80)
    correo: EmailStr
    plan: str = Field(description="Código del plan: basica, completa o pro-enduro")
    fecha: date
    detalle: Optional[str] = Field(default=None, max_length=500)

    @field_validator("nombre")
    @classmethod
    def limpiar_nombre(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("El nombre debe tener al menos 2 caracteres")
        return v

    @field_validator("detalle")
    @classmethod
    def limpiar_detalle(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None


class ReservaCreada(BaseModel):
    """Respuesta pública al crear una reserva (sin datos internos)."""

    codigo: str
    nombre: str
    plan: str
    fecha: date
    estado: EstadoReserva


class ReservaSalida(BaseModel):
    """Vista completa para el panel de administración."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    codigo: str
    nombre: str
    correo: str
    fecha: date
    detalle: Optional[str]
    estado: EstadoReserva
    creada_en: datetime
    plan: PlanSalida


class Seguimiento(BaseModel):
    codigo: str
    plan: str
    fecha: date
    estado: EstadoReserva


class CambioEstado(BaseModel):
    estado: EstadoReserva


class DiaDisponible(BaseModel):
    fecha: date
    cupos_libres: int
    abierto: bool


class Estadisticas(BaseModel):
    total: int
    por_estado: Dict[str, int]
    por_plan: Dict[str, int]
    ingresos_confirmados: int
    proximas_7_dias: int


class DiaCalendario(BaseModel):
    fecha: date
    abierto: bool
    reservas: int
    pendientes: int
    cupos: int


class SemanaIngresos(BaseModel):
    inicio: date
    ingresos: int
    reservas: int


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expira_en_minutos: int


class ListaReservas(BaseModel):
    total: int
    items: List[ReservaSalida]
