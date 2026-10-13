"""Pruebas de cierre de brechas HU-01..HU-40 (FASE 9).

Trazabilidad (cada prueba cita su criterio de aceptación):
- HU-13 / RF-17 / CA-13.1-13.3: el profesional actualiza el estado de sus citas.
- HU-17 / RF-07 / CA-17.1-17.3: ficha de un profesional seleccionado.
- HU-24 / RF-06 / CA-24.2-24.3: gestión de horarios (obligatorios y actualización).
- HU-25 / RF-15 / CA-25.1-25.3: el profesional consulta el paciente de una cita propia.
- HU-36 / RF-18 / CA-36.1-36.3: el administrador consulta el detalle de una cita.
- HU-11 / RF-05 / CA-11.2: especialidad duplicada rechazada (409).
- HU-40 / CA-40.1-40.3: persistencia y no-almacenamiento parcial.
"""

from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.models.user import User, UserRole
from app.services.security import hash_password

PASSWORD = "ClaveSegura!1"


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def _crear_usuario(db: Session, email: str, role: UserRole = UserRole.PACIENTE, dni: str = "20000001") -> User:
    user = User(
        email=email,
        password_hash=hash_password(PASSWORD),
        role=role,
        first_name="Prueba",
        last_name="Apellido",
        dni=dni,
        phone="999000001",
        is_active=True,
        token_version=0,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _token(client: TestClient, email: str) -> str:
    response = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _proxima_fecha_con_dia(day: int) -> date:
    hoy = datetime.now().date()
    delta = (day - (hoy.weekday() + 1)) % 7
    if delta == 0:
        delta = 7
    return hoy + timedelta(days=delta)


def _crear_profesional(
    client: TestClient,
    admin_tok: str,
    dni: str,
    email: str,
    specialty_id: int,
    first_name: str = "Diego",
    last_name: str = "Ramos",
) -> dict:
    response = client.post(
        "/api/professionals",
        json={
            "first_name": first_name,
            "last_name": last_name,
            "dni": dni,
            "email": email,
            "phone": "999000222",
            "password": PASSWORD,
            "specialty_id": specialty_id,
        },
        headers=_auth(admin_tok),
    )
    assert response.status_code == 201, response.text
    return response.json()


def _crear_horario(
    client: TestClient,
    admin_tok: str,
    professional_id: int,
    day: int,
    inicio: str = "08:00",
    fin: str = "12:00",
):
    return client.post(
        "/api/schedules",
        json={"professional_id": professional_id, "day": day, "start_time": inicio, "end_time": fin},
        headers=_auth(admin_tok),
    )


# ---------------------------------------------------------------------------
# HU-13 / RF-17 / CA-13.1-13.3 — el profesional actualiza el estado de sus citas
# ---------------------------------------------------------------------------
def test_hu13_ca131_ca133_profesional_actualiza_cita_propia_se_refleja(
    client: TestClient, db: Session
) -> None:
    _crear_usuario(db, "admin@test.com", UserRole.ADMINISTRADOR, "20000002")
    _crear_usuario(db, "pac@test.com", UserRole.PACIENTE, "20000003")
    admin_tok = _token(client, "admin@test.com")
    pac_tok = _token(client, "pac@test.com")

    esp = client.post("/api/specialties", json={"nombre": "Cardiología"}, headers=_auth(admin_tok)).json()
    prof = _crear_profesional(client, admin_tok, "70000001", "doc@test.com", esp["id"])
    assert _crear_horario(client, admin_tok, prof["id"], 1).status_code == 201
    prof_tok = _token(client, "doc@test.com")

    fecha = _proxima_fecha_con_dia(1)
    cita = client.post(
        "/api/appointments",
        json={"professional_id": prof["id"], "fecha": fecha.isoformat(), "hora_inicio": "08:00"},
        headers=_auth(pac_tok),
    ).json()

    # CA-13.1: el profesional asignado marca «Atendida».
    upd = client.patch(f"/api/appointments/{cita['id']}", json={"estado": "atendida"}, headers=_auth(prof_tok))
    assert upd.status_code == 200, upd.text
    assert upd.json()["estado"] == "atendida"

    # CA-13.3: el estado se refleja en las citas del paciente y en la vista del administrador.
    mis_citas = client.get("/api/appointments", headers=_auth(pac_tok)).json()
    assert mis_citas[0]["estado"] == "atendida"
    admin_view = client.get("/api/appointments", headers=_auth(admin_tok)).json()
    assert admin_view[0]["estado"] == "atendida"


def test_hu13_ca132_profesional_no_actualiza_cita_ajena_403(client: TestClient, db: Session) -> None:
    _crear_usuario(db, "admin@test.com", UserRole.ADMINISTRADOR, "20000002")
    _crear_usuario(db, "pac@test.com", UserRole.PACIENTE, "20000003")
    admin_tok = _token(client, "admin@test.com")
    pac_tok = _token(client, "pac@test.com")

    esp = client.post("/api/specialties", json={"nombre": "Cardiología"}, headers=_auth(admin_tok)).json()
    prof_a = _crear_profesional(client, admin_tok, "70000001", "doca@test.com", esp["id"])
    prof_b = _crear_profesional(client, admin_tok, "70000002", "docb@test.com", esp["id"])
    assert _crear_horario(client, admin_tok, prof_a["id"], 1).status_code == 201
    prof_b_tok = _token(client, "docb@test.com")

    fecha = _proxima_fecha_con_dia(1)
    cita = client.post(
        "/api/appointments",
        json={"professional_id": prof_a["id"], "fecha": fecha.isoformat(), "hora_inicio": "08:00"},
        headers=_auth(pac_tok),
    ).json()

    # CA-13.2: otro profesional no puede cambiar el estado de una cita ajena.
    respuesta = client.patch(
        f"/api/appointments/{cita['id']}", json={"estado": "atendida"}, headers=_auth(prof_b_tok)
    )
    assert respuesta.status_code == 403


def test_hu13_profesional_solo_desde_reservada_409(client: TestClient, db: Session) -> None:
    _crear_usuario(db, "admin@test.com", UserRole.ADMINISTRADOR, "20000002")
    _crear_usuario(db, "pac@test.com", UserRole.PACIENTE, "20000003")
    admin_tok = _token(client, "admin@test.com")
    pac_tok = _token(client, "pac@test.com")

    esp = client.post("/api/specialties", json={"nombre": "Cardiología"}, headers=_auth(admin_tok)).json()
    prof = _crear_profesional(client, admin_tok, "70000001", "doc@test.com", esp["id"])
    assert _crear_horario(client, admin_tok, prof["id"], 1).status_code == 201
    prof_tok = _token(client, "doc@test.com")

    fecha = _proxima_fecha_con_dia(1)
    cita = client.post(
        "/api/appointments",
        json={"professional_id": prof["id"], "fecha": fecha.isoformat(), "hora_inicio": "08:00"},
        headers=_auth(pac_tok),
    ).json()

    assert client.patch(
        f"/api/appointments/{cita['id']}", json={"estado": "atendida"}, headers=_auth(prof_tok)
    ).status_code == 200
    # SUPUESTO HU-13: solo se actualiza desde «reservada».
    repetido = client.patch(
        f"/api/appointments/{cita['id']}", json={"estado": "no_asistio"}, headers=_auth(prof_tok)
    )
    assert repetido.status_code == 409


def test_hu13_profesional_no_puede_cancelar_403(client: TestClient, db: Session) -> None:
    _crear_usuario(db, "admin@test.com", UserRole.ADMINISTRADOR, "20000002")
    _crear_usuario(db, "pac@test.com", UserRole.PACIENTE, "20000003")
    admin_tok = _token(client, "admin@test.com")
    pac_tok = _token(client, "pac@test.com")

    esp = client.post("/api/specialties", json={"nombre": "Cardiología"}, headers=_auth(admin_tok)).json()
    prof = _crear_profesional(client, admin_tok, "70000001", "doc@test.com", esp["id"])
    assert _crear_horario(client, admin_tok, prof["id"], 1).status_code == 201
    prof_tok = _token(client, "doc@test.com")

    fecha = _proxima_fecha_con_dia(1)
    cita = client.post(
        "/api/appointments",
        json={"professional_id": prof["id"], "fecha": fecha.isoformat(), "hora_inicio": "08:00"},
        headers=_auth(pac_tok),
    ).json()

    # El profesional no puede cancelar (solo atendida/no_asistio).
    respuesta = client.patch(
        f"/api/appointments/{cita['id']}", json={"estado": "cancelada"}, headers=_auth(prof_tok)
    )
    assert respuesta.status_code == 403


def test_hu13_paciente_no_actualiza_estado_403(client: TestClient, db: Session) -> None:
    _crear_usuario(db, "admin@test.com", UserRole.ADMINISTRADOR, "20000002")
    _crear_usuario(db, "pac@test.com", UserRole.PACIENTE, "20000003")
    admin_tok = _token(client, "admin@test.com")
    pac_tok = _token(client, "pac@test.com")

    esp = client.post("/api/specialties", json={"nombre": "Cardiología"}, headers=_auth(admin_tok)).json()
    prof = _crear_profesional(client, admin_tok, "70000001", "doc@test.com", esp["id"])
    assert _crear_horario(client, admin_tok, prof["id"], 1).status_code == 201

    fecha = _proxima_fecha_con_dia(1)
    cita = client.post(
        "/api/appointments",
        json={"professional_id": prof["id"], "fecha": fecha.isoformat(), "hora_inicio": "08:00"},
        headers=_auth(pac_tok),
    ).json()

    respuesta = client.patch(
        f"/api/appointments/{cita['id']}", json={"estado": "atendida"}, headers=_auth(pac_tok)
    )
    assert respuesta.status_code == 403


# ---------------------------------------------------------------------------
# HU-17 / RF-07 / CA-17.1-17.3 — ficha del profesional
# ---------------------------------------------------------------------------
def test_hu17_ca171_ca173_detalle_profesional_con_especialidad(client: TestClient, db: Session) -> None:
    _crear_usuario(db, "admin@test.com", UserRole.ADMINISTRADOR, "20000002")
    _crear_usuario(db, "pac@test.com", UserRole.PACIENTE, "20000003")
    admin_tok = _token(client, "admin@test.com")
    pac_tok = _token(client, "pac@test.com")

    esp = client.post("/api/specialties", json={"nombre": "Dermatología"}, headers=_auth(admin_tok)).json()
    prof = _crear_profesional(client, admin_tok, "70000001", "doc@test.com", esp["id"], "Ana", "Torres")

    # CA-17.1 y CA-17.3: se muestran los datos y la especialidad asociada.
    respuesta = client.get(f"/api/directory/professionals/{prof['id']}", headers=_auth(pac_tok))
    assert respuesta.status_code == 200, respuesta.text
    body = respuesta.json()
    assert body["first_name"] == "Ana" and body["last_name"] == "Torres"
    assert body["specialty_name"] == "Dermatología"


def test_hu17_ca172_profesional_inexistente_404(client: TestClient, db: Session) -> None:
    _crear_usuario(db, "pac@test.com", UserRole.PACIENTE, "20000003")
    pac_tok = _token(client, "pac@test.com")

    respuesta = client.get("/api/directory/professionals/9999", headers=_auth(pac_tok))
    assert respuesta.status_code == 404


# ---------------------------------------------------------------------------
# HU-24 / RF-06 / CA-24.2-24.3 — gestión de horarios
# ---------------------------------------------------------------------------
def test_hu24_ca242_horario_dato_obligatorio_vacio_422(client: TestClient, db: Session) -> None:
    _crear_usuario(db, "admin@test.com", UserRole.ADMINISTRADOR, "20000002")
    admin_tok = _token(client, "admin@test.com")

    esp = client.post("/api/specialties", json={"nombre": "Cardiología"}, headers=_auth(admin_tok)).json()
    prof = _crear_profesional(client, admin_tok, "70000001", "doc@test.com", esp["id"])

    # CA-24.2: falta la hora de fin → el sistema rechaza con 422.
    respuesta = client.post(
        "/api/schedules",
        json={"professional_id": prof["id"], "day": 1, "start_time": "08:00", "end_time": ""},
        headers=_auth(admin_tok),
    )
    assert respuesta.status_code == 422


def test_hu24_ca243_actualizacion_horario_valida(client: TestClient, db: Session) -> None:
    _crear_usuario(db, "admin@test.com", UserRole.ADMINISTRADOR, "20000002")
    admin_tok = _token(client, "admin@test.com")

    esp = client.post("/api/specialties", json={"nombre": "Cardiología"}, headers=_auth(admin_tok)).json()
    prof = _crear_profesional(client, admin_tok, "70000001", "doc@test.com", esp["id"])
    horario = _crear_horario(client, admin_tok, prof["id"], 1, "08:00", "12:00").json()

    # CA-24.3: se guarda el cambio y se refleja en la disponibilidad consultada.
    upd = client.patch(f"/api/schedules/{horario['id']}", json={"end_time": "13:00"}, headers=_auth(admin_tok))
    assert upd.status_code == 200, upd.text
    assert upd.json()["end_time"] == "13:00"

    directorio = client.get(f"/api/directory/schedules?professional_id={prof['id']}", headers=_auth(admin_tok))
    assert directorio.status_code == 200
    assert directorio.json()[0]["end_time"] == "13:00"


def test_hu24_supuesto_cruce_de_horario_409(client: TestClient, db: Session) -> None:
    """SUPUESTO HU-24: se rechaza un horario que se solapa con otro activo del mismo día."""
    _crear_usuario(db, "admin@test.com", UserRole.ADMINISTRADOR, "20000002")
    admin_tok = _token(client, "admin@test.com")

    esp = client.post("/api/specialties", json={"nombre": "Cardiología"}, headers=_auth(admin_tok)).json()
    prof = _crear_profesional(client, admin_tok, "70000001", "doc@test.com", esp["id"])
    assert _crear_horario(client, admin_tok, prof["id"], 1, "08:00", "12:00").status_code == 201

    cruce = _crear_horario(client, admin_tok, prof["id"], 1, "11:00", "13:00")
    assert cruce.status_code == 409, cruce.text

    # Un bloque contiguo (sin solape) sí se acepta.
    contiguo = _crear_horario(client, admin_tok, prof["id"], 1, "12:00", "14:00")
    assert contiguo.status_code == 201


def test_hu24_supuesto_cruce_solo_con_activos(client: TestClient, db: Session) -> None:
    """SUPUESTO HU-24: un horario inactivo no cuenta para el cruce."""
    _crear_usuario(db, "admin@test.com", UserRole.ADMINISTRADOR, "20000002")
    admin_tok = _token(client, "admin@test.com")

    esp = client.post("/api/specialties", json={"nombre": "Cardiología"}, headers=_auth(admin_tok)).json()
    prof = _crear_profesional(client, admin_tok, "70000001", "doc@test.com", esp["id"])
    primero = _crear_horario(client, admin_tok, prof["id"], 1, "08:00", "12:00").json()
    assert client.patch(
        f"/api/schedules/{primero['id']}", json={"is_active": False}, headers=_auth(admin_tok)
    ).status_code == 200

    solapado = _crear_horario(client, admin_tok, prof["id"], 1, "09:00", "10:00")
    assert solapado.status_code == 201


# ---------------------------------------------------------------------------
# HU-25 / RF-15 / CA-25.1-25.3 — el profesional consulta el paciente de su cita
# ---------------------------------------------------------------------------
def _preparar_cita(
    client: TestClient, db: Session, day: int = 1
) -> tuple[str, str, dict, dict]:
    _crear_usuario(db, "admin@test.com", UserRole.ADMINISTRADOR, "20000002")
    _crear_usuario(db, "pac@test.com", UserRole.PACIENTE, "20000003")
    admin_tok = _token(client, "admin@test.com")
    pac_tok = _token(client, "pac@test.com")
    esp = client.post("/api/specialties", json={"nombre": "Cardiología"}, headers=_auth(admin_tok)).json()
    prof = _crear_profesional(client, admin_tok, "70000001", "doc@test.com", esp["id"])
    assert _crear_horario(client, admin_tok, prof["id"], day).status_code == 201
    fecha = _proxima_fecha_con_dia(day)
    cita = client.post(
        "/api/appointments",
        json={"professional_id": prof["id"], "fecha": fecha.isoformat(), "hora_inicio": "08:00"},
        headers=_auth(pac_tok),
    ).json()
    return admin_tok, pac_tok, prof, cita


def test_hu25_ca251_profesional_ve_paciente_de_cita_propia(client: TestClient, db: Session) -> None:
    _, _, _, cita = _preparar_cita(client, db)
    prof_tok = _token(client, "doc@test.com")

    respuesta = client.get(f"/api/appointments/{cita['id']}", headers=_auth(prof_tok))
    assert respuesta.status_code == 200, respuesta.text
    body = respuesta.json()
    assert body["paciente"]  # CA-25.1: se muestra la información del paciente
    assert "paciente_phone" in body


def test_hu25_ca252_profesional_cita_ajena_403(client: TestClient, db: Session) -> None:
    admin_tok, pac_tok, _, cita = _preparar_cita(client, db, day=1)
    esp_id = client.get("/api/specialties", headers=_auth(admin_tok)).json()[0]["id"]
    prof_b = _crear_profesional(client, admin_tok, "70000009", "docb@test.com", esp_id)
    assert _crear_horario(client, admin_tok, prof_b["id"], 2).status_code == 201
    prof_b_tok = _token(client, "docb@test.com")

    # CA-25.2: la cita está asignada a otro profesional → acceso denegado.
    respuesta = client.get(f"/api/appointments/{cita['id']}", headers=_auth(prof_b_tok))
    assert respuesta.status_code == 403


def test_hu25_ca253_cita_inexistente_404(client: TestClient, db: Session) -> None:
    _preparar_cita(client, db)
    prof_tok = _token(client, "doc@test.com")

    # CA-25.3: la cita no existe → 404.
    respuesta = client.get("/api/appointments/99999", headers=_auth(prof_tok))
    assert respuesta.status_code == 404


# ---------------------------------------------------------------------------
# HU-36 / RF-18 / CA-36.1-36.3 — el administrador consulta el detalle de una cita
# ---------------------------------------------------------------------------
def test_hu36_ca361_admin_consulta_detalle(client: TestClient, db: Session) -> None:
    admin_tok, _, _, cita = _preparar_cita(client, db)

    respuesta = client.get(f"/api/appointments/{cita['id']}", headers=_auth(admin_tok))
    assert respuesta.status_code == 200, respuesta.text
    body = respuesta.json()
    assert body["id"] == cita["id"]
    assert body["paciente"] and body["profesional"]


def test_hu36_ca362_admin_cita_inexistente_404(client: TestClient, db: Session) -> None:
    _crear_usuario(db, "admin@test.com", UserRole.ADMINISTRADOR, "20000002")
    admin_tok = _token(client, "admin@test.com")

    # CA-36.2: cita inexistente → 404.
    respuesta = client.get("/api/appointments/99999", headers=_auth(admin_tok))
    assert respuesta.status_code == 404


def test_hu36_ca363_no_admin_acceso_directo_rechazado_403(client: TestClient, db: Session) -> None:
    _, pac_tok, _, cita = _preparar_cita(client, db)
    _crear_usuario(db, "otro@test.com", UserRole.PACIENTE, "20000077")
    otro_tok = _token(client, "otro@test.com")

    # CA-36.3: un usuario sin ser dueño de la cita es rechazado por el backend.
    respuesta = client.get(f"/api/appointments/{cita['id']}", headers=_auth(otro_tok))
    assert respuesta.status_code == 403


# ---------------------------------------------------------------------------
# HU-11 / RF-05 / CA-11.2 — especialidad duplicada
# ---------------------------------------------------------------------------
def test_hu11_especialidad_duplicada_409(client: TestClient, db: Session) -> None:
    _crear_usuario(db, "admin@test.com", UserRole.ADMINISTRADOR, "20000002")
    admin_tok = _token(client, "admin@test.com")

    primero = client.post("/api/specialties", json={"nombre": "Pediatría"}, headers=_auth(admin_tok))
    assert primero.status_code == 201
    duplicado = client.post("/api/specialties", json={"nombre": "Pediatría"}, headers=_auth(admin_tok))
    assert duplicado.status_code == 409


# ---------------------------------------------------------------------------
# HU-40 / CA-40.1-40.3 — persistencia y no-almacenamiento parcial
# ---------------------------------------------------------------------------
def test_ca401_persistencia_tras_creacion(client: TestClient, db: Session) -> None:
    """CA-40.1: lo que se guarda correctamente vuelve a consultarse igual."""
    _crear_usuario(db, "admin@test.com", UserRole.ADMINISTRADOR, "20000002")
    admin_tok = _token(client, "admin@test.com")

    creada = client.post("/api/specialties", json={"nombre": "Neurología"}, headers=_auth(admin_tok)).json()
    consultada = client.get("/api/specialties", headers=_auth(admin_tok)).json()
    assert any(e["id"] == creada["id"] and e["nombre"] == "Neurología" for e in consultada)


def test_ca402_operacion_que_falla_no_deja_datos(client: TestClient, db: Session) -> None:
    """CA-40.2: una operación rechazada no deja el registro como guardado."""
    _crear_usuario(db, "admin@test.com", UserRole.ADMINISTRADOR, "20000002")
    admin_tok = _token(client, "admin@test.com")

    # Profesional con especialidad inexistente → 404 y sin cuenta creada.
    respuesta = client.post(
        "/api/professionals",
        json={
            "first_name": "Luis",
            "last_name": "Paz",
            "dni": "70000077",
            "email": "nuevo@test.com",
            "phone": "999000222",
            "password": PASSWORD,
            "specialty_id": 9999,
        },
        headers=_auth(admin_tok),
    )
    assert respuesta.status_code == 404
    usuarios = client.get("/api/users", headers=_auth(admin_tok)).json()
    assert all(u["email"] != "nuevo@test.com" for u in usuarios)


def test_ca402_ca403_get_db_revierte_cambios_no_confirmados(monkeypatch) -> None:
    """CA-40.2/40.3: get_db revierte la transacción si la operación falla."""
    import app.db.session as session_mod
    from app.db.base import Base
    from app.models.user import User as UserModel

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True
    )
    Base.metadata.create_all(bind=engine)
    test_session = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    monkeypatch.setattr(session_mod, "SessionLocal", test_session)

    generador = session_mod.get_db()
    session = next(generador)
    session.add(
        UserModel(
            email="parcial@test.com",
            password_hash=hash_password(PASSWORD),
            role=UserRole.PACIENTE,
            first_name="Parcial",
            last_name="Test",
            dni="70000123",
            phone="999000001",
            is_active=True,
            token_version=0,
        )
    )
    session.flush()

    with pytest.raises(RuntimeError):
        generador.throw(RuntimeError("fallo simulado a mitad de operación"))

    verificacion = test_session()
    try:
        assert verificacion.query(UserModel).filter(UserModel.email == "parcial@test.com").first() is None
    finally:
        verificacion.close()


# ---------------------------------------------------------------------------
# HU-15 / RF-03 / CA-15.2-CA-15.3 — el paciente actualiza teléfono y correo
# ---------------------------------------------------------------------------
def test_hu15_ca152_paciente_actualiza_telefono_y_correo(client: TestClient, db: Session) -> None:
    """CA-15.2: el paciente actualiza teléfono y correo con datos válidos."""
    _crear_usuario(db, "paciente15@test.com", UserRole.PACIENTE, "20000515")
    token = _token(client, "paciente15@test.com")

    respuesta = client.patch(
        "/api/profile",
        json={"phone": "988777666", "email": "nuevo15@test.com"},
        headers=_auth(token),
    )
    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["phone"] == "988777666"
    assert cuerpo["email"] == "nuevo15@test.com"

    # La sesión sigue válida y el nuevo correo ya sirve para iniciar sesión.
    relogin = client.post(
        "/api/auth/login", json={"email": "nuevo15@test.com", "password": PASSWORD}
    )
    assert relogin.status_code == 200


def test_hu15_ca152_correo_de_otra_cuenta_409(client: TestClient, db: Session) -> None:
    """CA-15.2: no se puede tomar el correo de otra cuenta (409)."""
    _crear_usuario(db, "paciente15@test.com", UserRole.PACIENTE, "20000515")
    _crear_usuario(db, "ocupado15@test.com", UserRole.PACIENTE, "20000516")
    token = _token(client, "paciente15@test.com")

    respuesta = client.patch(
        "/api/profile",
        json={"email": "ocupado15@test.com"},
        headers=_auth(token),
    )
    assert respuesta.status_code == 409


def test_hu15_ca153_correo_con_formato_invalido_422(client: TestClient, db: Session) -> None:
    """CA-15.3: un correo con formato inválido se rechaza (422)."""
    _crear_usuario(db, "paciente15@test.com", UserRole.PACIENTE, "20000515")
    token = _token(client, "paciente15@test.com")

    respuesta = client.patch(
        "/api/profile",
        json={"email": "correo-invalido"},
        headers=_auth(token),
    )
    assert respuesta.status_code == 422


def test_hu15_dni_inmutable_422(client: TestClient, db: Session) -> None:
    """El DNI no es editable por el propio paciente (extra="forbid" → 422)."""
    _crear_usuario(db, "paciente15@test.com", UserRole.PACIENTE, "20000515")
    token = _token(client, "paciente15@test.com")

    respuesta = client.patch(
        "/api/profile",
        json={"dni": "99999999"},
        headers=_auth(token),
    )
    assert respuesta.status_code == 422


# ---------------------------------------------------------------------------
# HU-18 / RF-07 / CA-18.3 — consulta de una especialidad por identificador
# ---------------------------------------------------------------------------
def test_hu18_ca183_especialidad_por_id_y_404(client: TestClient, db: Session) -> None:
    """CA-18.3: consulta por id devuelve la especialidad o informa 404."""
    _crear_usuario(db, "admin@test.com", UserRole.ADMINISTRADOR, "20000002")
    admin_tok = _token(client, "admin@test.com")

    creada = client.post(
        "/api/specialties", json={"nombre": "Dermatología"}, headers=_auth(admin_tok)
    ).json()

    encontrada = client.get(f"/api/specialties/{creada['id']}", headers=_auth(admin_tok))
    assert encontrada.status_code == 200
    assert encontrada.json()["nombre"] == "Dermatología"

    inexistente = client.get("/api/specialties/999999", headers=_auth(admin_tok))
    assert inexistente.status_code == 404
