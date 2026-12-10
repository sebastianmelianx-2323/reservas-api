"""Endpoints públicos: los usa la landing del taller."""
from datetime import date, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import EmailStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import servicios
from ..database import get_db
from ..models import Plan, Reserva
from ..schemas import DiaDisponible, PlanSalida, ReservaCreada, ReservaEntrada, Seguimiento

router = APIRouter(prefix="/api", tags=["Público"])


@router.get("/planes", response_model=List[PlanSalida], summary="Lista los planes de mantención")
def listar_planes(db: Session = Depends(get_db)):
    return db.scalars(select(Plan).order_by(Plan.precio)).all()


@router.get(
    "/disponibilidad",
    response_model=List[DiaDisponible],
    summary="Cupos libres por día",
)
def ver_disponibilidad(
    desde: Optional[date] = Query(None, description="Por defecto, mañana"),
    dias: int = Query(14, ge=1, le=60),
    db: Session = Depends(get_db),
):
    inicio = desde or servicios.hoy() + timedelta(days=1)
    return servicios.disponibilidad(db, inicio, dias)


@router.post(
    "/reservas",
    response_model=ReservaCreada,
    status_code=status.HTTP_201_CREATED,
    summary="Crea una reserva",
)
def crear_reserva(datos: ReservaEntrada, db: Session = Depends(get_db)):
    reserva = servicios.crear_reserva(
        db, datos.nombre, datos.correo, datos.plan, datos.fecha, datos.detalle
    )
    return ReservaCreada(
        codigo=reserva.codigo,
        nombre=reserva.nombre,
        plan=reserva.plan.nombre,
        fecha=reserva.fecha,
        estado=reserva.estado,
    )


@router.get(
    "/reservas/seguimiento",
    response_model=Seguimiento,
    summary="Consulta el estado de una reserva con su código y correo",
)
def seguimiento(
    codigo: str = Query(..., min_length=4, max_length=12),
    correo: EmailStr = Query(...),
    db: Session = Depends(get_db),
):
    # Se exige el correo además del código para que nadie pueda adivinar reservas ajenas
    reserva = db.scalar(
        select(Reserva).where(
            Reserva.codigo == codigo.upper().strip(), Reserva.correo == correo.lower()
        )
    )
    if reserva is None:
        raise HTTPException(status_code=404, detail="No encontramos una reserva con esos datos")
    return Seguimiento(
        codigo=reserva.codigo, plan=reserva.plan.nombre, fecha=reserva.fecha, estado=reserva.estado
    )
