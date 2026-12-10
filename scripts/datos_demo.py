"""Llena la base con reservas de ejemplo para probar el panel de administración.

Inserta directamente en la base (sin pasar por la API) para poder crear reservas
pasadas y de hoy, que la API no permite por sus reglas de negocio.

Uso:  .venv/bin/python -m scripts.datos_demo          (agrega datos)
      .venv/bin/python -m scripts.datos_demo --limpiar (borra las reservas antes)
"""
import random
import sys
import unicodedata
from datetime import timedelta

from sqlalchemy import delete, select

from app.database import SessionLocal
from app.main import preparar_base_de_datos
from app.models import EstadoReserva, Plan, Reserva
from app.servicios import generar_codigo, hoy, taller_abierto

NOMBRES = [
    "Camila Rojas", "Diego Soto", "Valentina Muñoz", "Matías González", "Fernanda Díaz",
    "Benjamín Silva", "Josefa Contreras", "Tomás Fuentes", "Antonia Vera", "Vicente Torres",
    "Catalina Reyes", "Joaquín Morales", "Isidora Castillo", "Martín Pizarro", "Florencia Navarro",
]
DETALLES = [
    "Frenos chirrían al bajar", "Cambios saltan en el piñón grande", "Suspensión pierde aire",
    "Rueda trasera descentrada", "Mantención antes de competencia", "Cadena muy gastada",
    "Ruido en el pedalier", None, None, None,
]


def correo_de(nombre: str) -> str:
    """'Matías González' -> 'matias.gonzalez@example.com' (sin tildes ni ñ)."""
    sin_tildes = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
    return sin_tildes.lower().replace(" ", ".") + "@example.com"


def generar(limpiar: bool = False, semilla: int = 7) -> int:
    random.seed(semilla)
    preparar_base_de_datos()
    with SessionLocal() as db:
        if limpiar:
            db.execute(delete(Reserva))
            db.commit()

        planes = db.scalars(select(Plan)).all()
        base = hoy()
        creadas = 0

        for desplazamiento in range(-21, 22):
            dia = base + timedelta(days=desplazamiento)
            if not taller_abierto(dia):
                continue
            # Más trabajo cerca de hoy y los sábados
            cantidad = random.randint(1, 4) if dia.weekday() == 5 else random.randint(0, 3)
            if desplazamiento == 0:
                cantidad = 4

            for nombre in random.sample(NOMBRES, cantidad):
                if desplazamiento < 0:
                    estado = random.choices(
                        [EstadoReserva.completada, EstadoReserva.cancelada], [85, 15]
                    )[0]
                elif desplazamiento == 0:
                    estado = random.choice([EstadoReserva.confirmada, EstadoReserva.pendiente])
                else:
                    estado = random.choices(
                        [EstadoReserva.pendiente, EstadoReserva.confirmada, EstadoReserva.cancelada],
                        [50, 40, 10],
                    )[0]

                db.add(
                    Reserva(
                        codigo=generar_codigo(db),
                        nombre=nombre,
                        correo=correo_de(nombre),
                        plan=random.choices(planes, [45, 35, 20])[0],
                        fecha=dia,
                        detalle=random.choice(DETALLES),
                        estado=estado,
                    )
                )
                creadas += 1
            db.flush()
        db.commit()
    return creadas


if __name__ == "__main__":
    n = generar(limpiar="--limpiar" in sys.argv)
    print(f"Se crearon {n} reservas de ejemplo.")
