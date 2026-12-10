"""Endpoints protegidos con JWT para el panel de administración."""
import calendar
from datetime import date, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from .. import servicios
from ..config import config
from ..database import get_db
from ..models import TRANSICIONES, EstadoReserva, Plan, Reserva, Usuario
from ..schemas import (
    CambioEstado,
    DiaCalendario,
    Estadisticas,
    ListaReservas,
    ReservaSalida,
    SemanaIngresos,
    Token,
)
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


@router.get(
    "/admin/calendario",
    response_model=List[DiaCalendario],
    summary="Ocupación de cada día de un mes",
)
def calendario_mes(
    anio: int = Query(..., ge=2000, le=2100),
    mes: int = Query(..., ge=1, le=12),
    db: Session = Depends(get_db),
    _: Usuario = Depends(usuario_admin),
):
    primero = date(anio, mes, 1)
    ultimo = date(anio, mes, calendar.monthrange(anio, mes)[1])

    conteos = {}
    for fecha, estado, n in db.execute(
        select(Reserva.fecha, Reserva.estado, func.count(Reserva.id))
        .where(Reserva.fecha.between(primero, ultimo), Reserva.estado != EstadoReserva.cancelada)
        .group_by(Reserva.fecha, Reserva.estado)
    ):
        dia = conteos.setdefault(fecha, {"reservas": 0, "pendientes": 0})
        dia["reservas"] += n
        if estado == EstadoReserva.pendiente:
            dia["pendientes"] += n

    resultado = []
    for i in range((ultimo - primero).days + 1):
        dia = primero + timedelta(days=i)
        datos = conteos.get(dia, {"reservas": 0, "pendientes": 0})
        resultado.append(
            DiaCalendario(
                fecha=dia,
                abierto=servicios.taller_abierto(dia),
                cupos=config.CUPOS_POR_DIA,
                **datos,
            )
        )
    return resultado


@router.get(
    "/admin/ingresos-semanales",
    response_model=List[SemanaIngresos],
    summary="Ingresos (confirmadas + completadas) y reservas por semana",
)
def ingresos_semanales(
    atras: int = Query(5, ge=0, le=52, description="Semanas anteriores a la actual"),
    adelante: int = Query(3, ge=0, le=12, description="Semanas posteriores a la actual"),
    db: Session = Depends(get_db),
    _: Usuario = Depends(usuario_admin),
):
    hoy = servicios.hoy()
    lunes_actual = hoy - timedelta(days=hoy.weekday())
    inicio = lunes_actual - timedelta(weeks=atras)
    fin = lunes_actual + timedelta(weeks=adelante + 1) - timedelta(days=1)

    semanas = {
        inicio + timedelta(weeks=i): {"ingresos": 0, "reservas": 0}
        for i in range(atras + adelante + 1)
    }
    filas = db.execute(
        select(Reserva.fecha, Reserva.estado, Plan.precio)
        .join(Plan)
        .where(Reserva.fecha.between(inicio, fin), Reserva.estado != EstadoReserva.cancelada)
    )
    for fecha, estado, precio in filas:
        semana = semanas[fecha - timedelta(days=fecha.weekday())]
        semana["reservas"] += 1
        if estado in (EstadoReserva.confirmada, EstadoReserva.completada):
            semana["ingresos"] += precio

    return [SemanaIngresos(inicio=k, **v) for k, v in semanas.items()]
