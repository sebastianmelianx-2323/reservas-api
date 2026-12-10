"""Llena la base con reservas de ejemplo para probar el panel de administración.

Uso:  .venv/bin/python -m scripts.datos_demo          (agrega datos)
      .venv/bin/python -m scripts.datos_demo --limpiar (borra las reservas antes)
"""
import sys

from app.demo import generar
from app.main import preparar_base_de_datos

if __name__ == "__main__":
    preparar_base_de_datos()
    n = generar(limpiar="--limpiar" in sys.argv)
    print(f"Se crearon {n} reservas de ejemplo.")
