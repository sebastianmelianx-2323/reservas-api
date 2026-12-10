"""Endpoints protegidos con JWT para el panel de administración."""
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from .. import servicios
from ..config import config
from ..database import get_db
from ..models import TRANSICIONES, EstadoReserva, Plan, Reserva, Usuario
from ..schemas import CambioEstado, Estadisticas, ListaReservas, ReservaSalida, Token
from ..security import crear_token, usuario_admin, verificar_password

router = APIRouter(prefix="/api", tags=["Administración"])


@router.post("/auth/login", response_model=Token, summary="Inicia sesión y entrega un JWT")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    usuario = db.scalar(select(Usuario).where(Usuario.email == form.username.lower()))
    # Mismo mensaje si el usuario no existe o la clave es incorrecta (no revela cuál falló)
    if usuario is None or not verificar_password(form.password, usuario.hash_password):
        raise HTTPException(status_code=401, detail="Correo o contraseña incorrectos")
    return Token(access_token=crear_token(usuario.email), expira_en_minutos=config.TOKEN_MINUTOS)


@router.get("/admin/reservas", response_model=ListaReservas, summary="Lista y filtra reservas")
def listar_reservas(
    estado: Optional[EstadoReserva] = None,
    desde: Optional[date] = None,
    hasta: Optional[date] = None,
    buscar: Optional[str] = Query(None, max_length=80, description="Nombre, correo o código"),
    limite: int = Query(50, ge=1, le=200),
    pagina: int = Query(1, ge=1),
    db: Session = Depends(get_db),
    _: Usuario = Depends(usuario_admin),
):
    consulta = select(Reserva)
    if estado:
        consulta = consulta.where(Reserva.estado == estado)
    if desde:
        consulta = consulta.where(Reserva.fecha >= desde)
    if hasta:
        consulta = consulta.where(Reserva.fecha <= hasta)
    if buscar:
        patron = f"%{buscar.strip().lower()}%"
        consulta = consulta.where(
            func.lower(Reserva.nombre).like(patron)
            | Reserva.correo.like(patron)
            | func.lower(Reserva.codigo).like(patron)
        )

    total = db.scalar(select(func.count()).select_from(consulta.subquery()))
    items = db.scalars(
        consulta.options(selectinload(Reserva.plan))
        .order_by(Reserva.fecha, Reserva.id)
        .limit(limite)
        .offset((pagina - 1) * limite)
    ).all()
    return ListaReservas(total=total, items=items)


@router.patch(
    "/admin/reservas/{reserva_id}",
    response_model=ReservaSalida,
    summary="Cambia el estado de una reserva",
)
def cambiar_estado(
    reserva_id: int,
    cambio: CambioEstado,
    db: Session = Depends(get_db),
    _: Usuario = Depends(usuario_admin),
):
    reserva = db.get(Reserva, reserva_id)
    if reserva is None:
        raise HTTPException(status_code=404, detail="Reserva no encontrada")
    if cambio.estado not in TRANSICIONES[reserva.estado]:
        raise HTTPException(
            status_code=409,
            detail=f"No se puede pasar de '{reserva.estado.value}' a '{cambio.estado.value}'",
        )
    reserva.estado = cambio.estado
    db.commit()
    db.refresh(reserva)
    return reserva


@router.get("/admin/estadisticas", response_model=Estadisticas, summary="Resumen para el panel")
def estadisticas(db: Session = Depends(get_db), _: Usuario = Depends(usuario_admin)):
    por_estado = {e.value: 0 for e in EstadoReserva}
    for estado, n in db.execute(
        select(Reserva.estado, func.count(Reserva.id)).group_by(Reserva.estado)
    ):
        por_estado[estado.value] = n

    por_plan = dict(
        db.execute(
            select(Plan.nombre, func.count(Reserva.id))
            .join(Reserva, isouter=True)
            .group_by(Plan.nombre)
        ).all()
    )

    ingresos = db.scalar(
        select(func.coalesce(func.sum(Plan.precio), 0))
        .join(Reserva)
        .where(Reserva.estado.in_([EstadoReserva.confirmada, EstadoReserva.completada]))
    )

    hoy = servicios.hoy()
    proximas = db.scalar(
        select(func.count(Reserva.id)).where(
            Reserva.fecha.between(hoy, hoy + timedelta(days=7)),
            Reserva.estado.in_([EstadoReserva.pendiente, EstadoReserva.confirmada]),
        )
    )

    return Estadisticas(
        total=sum(por_estado.values()),
        por_estado=por_estado,
        por_plan=por_plan,
        ingresos_confirmados=ingresos,
        proximas_7_dias=proximas,
    )
