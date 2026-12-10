# 🔧 API de reservas · Ruta Sur Bike Lab

Backend del taller ficticio de bicicletas MTB de mi proyecto [taller-mtb](https://github.com/sebastianmelianx-2323/taller-mtb). Gestiona planes, disponibilidad y reservas, e incluye un panel de administración protegido con JWT.

**🔗 En vivo** (plan gratuito: la primera visita puede tardar ~1 minuto en despertar el servidor)
- Documentación interactiva de la API: https://reservas-api-htr9.onrender.com/docs
- Landing conectada (haz una reserva real): https://sebastianmelianx-2323.github.io/taller-mtb/#reservar
- Panel de administración: https://reservas-api-htr9.onrender.com/admin/

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white)
![Pruebas](https://github.com/sebastianmelianx-2323/reservas-api/actions/workflows/ci.yml/badge.svg)

## Funcionalidades

- **API REST** con documentación interactiva automática (Swagger en `/docs`)
- **Reglas de negocio**: no se reserva para hoy ni para fechas pasadas, ni en domingo, ni a más de 60 días; hay un máximo de cupos por día y no se permiten reservas duplicadas
- **Máquina de estados** de la reserva: `pendiente → confirmada → completada`, y en cualquiera de los dos primeros pasos → `cancelada`. Cancelar libera el cupo
- **Seguimiento público** con código + correo (el código solo no basta, así nadie puede ver reservas ajenas)
- **Autenticación JWT** para el panel; contraseñas con hash **PBKDF2-SHA256** (600.000 iteraciones, sal aleatoria)
- **Panel de administración** en `/admin` (JavaScript sin frameworks, responsive y con modo oscuro):
  - **Hoy**: agenda del día en tarjetas, indicadores y avisos de reservas sin confirmar
  - **Calendario**: ocupación de cada día del mes con colores; al hacer clic se ven sus reservas
  - **Reservas**: tabla con búsqueda, filtros, paginación y ficha de detalle
  - **Estadísticas**: ingresos y reservas por semana, reservas por plan y por estado (Chart.js)
  - Los datos de clientes se insertan con `textContent` (nunca `innerHTML`) para evitar XSS
- **22 pruebas** con pytest, ejecutadas en GitHub Actions contra **SQLite y PostgreSQL**
- **Docker Compose**: API + PostgreSQL con un solo comando

## Arquitectura

```
app/
├── main.py         → creación de la app, CORS, datos iniciales, manejo de errores
├── config.py       → configuración por variables de entorno
├── database.py     → conexión SQLAlchemy 2.0
├── models.py       → tablas: planes, reservas, usuarios + transiciones de estado
├── schemas.py      → validación de entrada/salida con Pydantic
├── servicios.py    → reglas del negocio (separadas de los endpoints)
├── security.py     → hash de contraseñas y JWT
├── routers/
│   ├── publico.py  → planes, disponibilidad, crear reserva, seguimiento
│   └── admin.py    → login, listado con filtros, cambio de estado, estadísticas
└── static/         → panel de administración (HTML + CSS + JS)
tests/              → pruebas de API, reglas y seguridad
```

## Endpoints

| Método | Ruta | Acceso | Descripción |
|---|---|---|---|
| GET | `/api/planes` | Público | Planes con precio |
| GET | `/api/disponibilidad?desde=&dias=` | Público | Cupos libres por día |
| POST | `/api/reservas` | Público | Crea una reserva y devuelve su código |
| GET | `/api/reservas/seguimiento?codigo=&correo=` | Público | Estado de una reserva |
| POST | `/api/auth/login` | Público | Entrega un JWT |
| GET | `/api/admin/reservas` | JWT | Lista con filtros, búsqueda y paginación |
| PATCH | `/api/admin/reservas/{id}` | JWT | Cambia el estado |
| GET | `/api/admin/estadisticas` | JWT | Totales, ingresos y próximas reservas |
| GET | `/api/admin/calendario?anio=&mes=` | JWT | Ocupación de cada día del mes |
| GET | `/api/admin/ingresos-semanales?atras=&adelante=` | JWT | Ingresos y reservas por semana |
| GET | `/health` | Público | Estado del servicio y la base de datos |

Ejemplo:

```bash
curl -X POST http://localhost:8000/api/reservas \
  -H "Content-Type: application/json" \
  -d '{"nombre":"Ana Pérez","correo":"ana@example.com","plan":"completa","fecha":"2027-01-11"}'
```

```json
{"codigo":"RS-7KQ2MX","nombre":"Ana Pérez","plan":"Completa","fecha":"2027-01-11","estado":"pendiente"}
```

## Ejecutar en local

**Con Docker (API + PostgreSQL):**

```bash
docker compose up --build
```

**Sin Docker (usa SQLite):**

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/uvicorn app.main:app --reload
```

Para llenar el panel con ~60 reservas de ejemplo (pasadas, de hoy y futuras):

```bash
.venv/bin/python -m scripts.datos_demo --limpiar
```

Luego abre:
- Documentación: http://localhost:8000/docs
- Panel: http://localhost:8000/admin — credenciales de **demostración**: `admin@rutasur.test` / `admin-demo-2026` (cámbialas con `ADMIN_EMAIL` y `ADMIN_PASSWORD`, ver `.env.example`)

Para probar la landing conectada, sirve [taller-mtb](https://github.com/sebastianmelianx-2323/taller-mtb) en el puerto 5500 y ábrela con `?api=http://localhost:8000`.

## Despliegue en Render

El archivo [`render.yaml`](render.yaml) define la API (Docker) y la base PostgreSQL:

1. En [Render](https://render.com): **New → Blueprint** y elegir este repositorio.
2. Escribir la contraseña del administrador cuando la pida (`ADMIN_PASSWORD`).
3. **Apply**. Render crea la base, construye la imagen y publica la API.

Con `DATOS_DEMO=1`, al iniciar se cargan reservas de ejemplo si no quedan reservas futuras. En el plan gratuito el servidor se duerme tras 15 minutos sin uso; la primera visita tarda cerca de un minuto en despertarlo.

## Pruebas

```bash
.venv/bin/pytest -v
```

## Decisiones técnicas

- **Reglas de negocio en `servicios.py`**: los endpoints solo traducen HTTP; la lógica se puede probar y reutilizar sin depender de FastAPI.
- **PBKDF2 de la librería estándar** en vez de dependencias nativas: funciona igual en cualquier plataforma y sigue la recomendación de iteraciones de OWASP.
- **Mismo mensaje de error** si el correo no existe o la contraseña es incorrecta, para no revelar qué cuentas existen.
- **CORS restringido** a los orígenes configurados.
- **Contenedor sin privilegios** (usuario `api` en el Dockerfile).

---
Proyecto de portafolio de [Sebastián Melián](https://sebastianmelianx-2323.github.io) · El taller es ficticio.
