from datetime import date, timedelta

from app import servicios
from app.security import hashear_password, verificar_password

from .conftest import dia_habil, proximo_domingo, reserva


# ---------- Público ----------
def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["estado"] == "ok"


def test_lista_planes_ordenados_por_precio(client):
    planes = client.get("/api/planes").json()
    assert [p["codigo"] for p in planes] == ["basica", "completa", "pro-enduro"]
    assert planes[0]["precio"] == 19990


def test_crear_reserva(client):
    r = client.post("/api/reservas", json=reserva())
    assert r.status_code == 201
    datos = r.json()
    assert datos["codigo"].startswith("RS-") and len(datos["codigo"]) == 9
    assert datos["estado"] == "pendiente"
    assert datos["plan"] == "Completa"


def test_nombre_y_correo_se_normalizan(client):
    r = client.post("/api/reservas", json=reserva(nombre="  Ana   Pérez ", correo="ANA@Example.com"))
    assert r.json()["nombre"] == "Ana Pérez"
    seg = client.get(
        "/api/reservas/seguimiento", params={"codigo": r.json()["codigo"], "correo": "ana@example.com"}
    )
    assert seg.status_code == 200


def test_rechaza_fecha_pasada_o_de_hoy(client):
    r = client.post("/api/reservas", json=reserva(fecha=servicios.hoy().isoformat()))
    assert r.status_code == 422
    assert "a partir de mañana" in r.json()["detail"]


def test_rechaza_domingo(client):
    r = client.post("/api/reservas", json=reserva(fecha=proximo_domingo().isoformat()))
    assert r.status_code == 422
    assert "domingos" in r.json()["detail"]


def test_rechaza_fecha_muy_lejana(client):
    lejos = servicios.hoy() + timedelta(days=120)
    r = client.post("/api/reservas", json=reserva(fecha=lejos.isoformat()))
    assert r.status_code == 422


def test_rechaza_plan_inexistente_y_correo_invalido(client):
    assert client.post("/api/reservas", json=reserva(plan="turbo")).status_code == 422
    assert client.post("/api/reservas", json=reserva(correo="no-es-correo")).status_code == 422


def test_respeta_cupos_por_dia(client):
    # CUPOS_POR_DIA = 2 en las pruebas
    assert client.post("/api/reservas", json=reserva(correo="a@x.cl")).status_code == 201
    assert client.post("/api/reservas", json=reserva(correo="b@x.cl")).status_code == 201
    r = client.post("/api/reservas", json=reserva(correo="c@x.cl"))
    assert r.status_code == 409
    assert "cupos" in r.json()["detail"]


def test_no_permite_duplicado_mismo_dia(client):
    client.post("/api/reservas", json=reserva())
    r = client.post("/api/reservas", json=reserva())
    assert r.status_code == 409


def test_disponibilidad_descuenta_reservas(client):
    fecha = dia_habil(3)
    client.post("/api/reservas", json=reserva(fecha=fecha.isoformat()))
    dias = client.get("/api/disponibilidad", params={"desde": fecha.isoformat(), "dias": 1}).json()
    assert dias == [{"fecha": fecha.isoformat(), "cupos_libres": 1, "abierto": True}]

    domingo = proximo_domingo()
    d = client.get("/api/disponibilidad", params={"desde": domingo.isoformat(), "dias": 1}).json()[0]
    assert d["abierto"] is False and d["cupos_libres"] == 0


def test_seguimiento_exige_codigo_y_correo_correctos(client):
    codigo = client.post("/api/reservas", json=reserva()).json()["codigo"]
    ok = client.get("/api/reservas/seguimiento", params={"codigo": codigo, "correo": "ana@example.com"})
    assert ok.status_code == 200 and ok.json()["estado"] == "pendiente"
    otro = client.get("/api/reservas/seguimiento", params={"codigo": codigo, "correo": "otro@example.com"})
    assert otro.status_code == 404


# ---------- Seguridad ----------
def test_hash_de_password():
    h = hashear_password("secreta")
    assert h.startswith("pbkdf2_sha256$") and "secreta" not in h
    assert verificar_password("secreta", h)
    assert not verificar_password("otra", h)
    assert hashear_password("secreta") != h  # sal distinta en cada hash


def test_login_incorrecto(client):
    r = client.post("/api/auth/login", data={"username": "admin@test.cl", "password": "mala"})
    assert r.status_code == 401


def test_admin_requiere_token(client):
    assert client.get("/api/admin/reservas").status_code == 401
    r = client.get("/api/admin/reservas", headers={"Authorization": "Bearer token-falso"})
    assert r.status_code == 401


# ---------- Administración ----------
def test_admin_lista_y_filtra(client, token):
    client.post("/api/reservas", json=reserva(nombre="Ana", correo="ana@x.cl"))
    client.post("/api/reservas", json=reserva(nombre="Bruno", correo="bruno@x.cl", fecha=dia_habil(10).isoformat()))

    todas = client.get("/api/admin/reservas", headers=token).json()
    assert todas["total"] == 2
    assert todas["items"][0]["plan"]["nombre"] == "Completa"

    filtrada = client.get("/api/admin/reservas", params={"buscar": "brun"}, headers=token).json()
    assert [r["nombre"] for r in filtrada["items"]] == ["Bruno"]


def test_flujo_de_estados(client, token):
    client.post("/api/reservas", json=reserva())
    rid = client.get("/api/admin/reservas", headers=token).json()["items"][0]["id"]

    r = client.patch(f"/api/admin/reservas/{rid}", json={"estado": "completada"}, headers=token)
    assert r.status_code == 409  # no se puede completar sin confirmar

    assert client.patch(f"/api/admin/reservas/{rid}", json={"estado": "confirmada"}, headers=token).status_code == 200
    assert client.patch(f"/api/admin/reservas/{rid}", json={"estado": "completada"}, headers=token).status_code == 200

    r = client.patch(f"/api/admin/reservas/{rid}", json={"estado": "cancelada"}, headers=token)
    assert r.status_code == 409  # una reserva completada ya no cambia


def test_cancelar_libera_cupo(client, token):
    client.post("/api/reservas", json=reserva(correo="a@x.cl"))
    client.post("/api/reservas", json=reserva(correo="b@x.cl"))
    rid = client.get("/api/admin/reservas", headers=token).json()["items"][0]["id"]
    client.patch(f"/api/admin/reservas/{rid}", json={"estado": "cancelada"}, headers=token)
    assert client.post("/api/reservas", json=reserva(correo="c@x.cl")).status_code == 201


def test_estadisticas(client, token):
    client.post("/api/reservas", json=reserva(correo="a@x.cl", plan="basica"))
    client.post("/api/reservas", json=reserva(correo="b@x.cl", plan="pro-enduro"))
    rid = client.get("/api/admin/reservas", params={"buscar": "b@x"}, headers=token).json()["items"][0]["id"]
    client.patch(f"/api/admin/reservas/{rid}", json={"estado": "confirmada"}, headers=token)

    s = client.get("/api/admin/estadisticas", headers=token).json()
    assert s["total"] == 2
    assert s["por_estado"]["pendiente"] == 1 and s["por_estado"]["confirmada"] == 1
    assert s["por_plan"] == {"Básica": 1, "Completa": 0, "Pro Enduro": 1}
    assert s["ingresos_confirmados"] == 79990


def test_calendario_del_mes(client, token):
    fecha = dia_habil(3)
    client.post("/api/reservas", json=reserva(fecha=fecha.isoformat(), correo="a@x.cl"))
    client.post("/api/reservas", json=reserva(fecha=fecha.isoformat(), correo="b@x.cl"))
    r = client.get(
        "/api/admin/calendario", params={"anio": fecha.year, "mes": fecha.month}, headers=token
    )
    assert r.status_code == 200
    dias = {d["fecha"]: d for d in r.json()}
    assert len(dias) in (28, 29, 30, 31)
    assert dias[fecha.isoformat()] == {
        "fecha": fecha.isoformat(), "abierto": True, "reservas": 2, "pendientes": 2, "cupos": 2,
    }
    domingos = [d for f, d in dias.items() if date.fromisoformat(f).weekday() == 6]
    assert domingos and all(not d["abierto"] for d in domingos)


def test_calendario_requiere_token_y_mes_valido(client, token):
    assert client.get("/api/admin/calendario", params={"anio": 2026, "mes": 1}).status_code == 401
    assert client.get("/api/admin/calendario", params={"anio": 2026, "mes": 13}, headers=token).status_code == 422


def test_ingresos_semanales(client, token):
    fecha = dia_habil(3)
    client.post("/api/reservas", json=reserva(fecha=fecha.isoformat(), correo="a@x.cl", plan="basica"))
    client.post("/api/reservas", json=reserva(fecha=fecha.isoformat(), correo="b@x.cl", plan="pro-enduro"))
    rid = client.get("/api/admin/reservas", params={"buscar": "b@x"}, headers=token).json()["items"][0]["id"]
    client.patch(f"/api/admin/reservas/{rid}", json={"estado": "confirmada"}, headers=token)

    semanas = client.get("/api/admin/ingresos-semanales", params={"atras": 1, "adelante": 2}, headers=token).json()
    assert len(semanas) == 4
    lunes = (fecha - timedelta(days=fecha.weekday())).isoformat()
    semana = next(s for s in semanas if s["inicio"] == lunes)
    assert semana == {"inicio": lunes, "ingresos": 79990, "reservas": 2}
    assert sum(s["ingresos"] for s in semanas) == 79990


def test_datos_demo_incluyen_hoy_y_futuro(client):
    from app.demo import generar, hay_reservas_futuras

    assert not hay_reservas_futuras()
    assert generar(limpiar=True) > 30
    assert hay_reservas_futuras()
