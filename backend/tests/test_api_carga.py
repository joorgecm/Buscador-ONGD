"""Tests de la API de carga (POST /carga y DELETE /almacen)."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import carga as api_carga
from app.api.carga import obtener_extractores
from app.db.session import Base, get_db
from app.extractors.common import (
    EntidadExtraida,
    Fuente,
    ResultadoExtraccion,
    TipoError,
)
from app.main import app
from app.models import Ambito
from app.services.carga import contar_almacen


class ExtractorFalso:
    def __init__(self, fuente: Fuente, nombres: list[str], *, caido: bool = False) -> None:
        self.fuente = fuente
        self.nombres = nombres
        self.caido = caido

    def extraer(self) -> ResultadoExtraccion:
        resultado = ResultadoExtraccion(fuente=self.fuente)
        if self.caido:
            resultado.error(None, "archivo", TipoError.FORMATO, "Wrapper no disponible")
            return resultado
        for nombre in self.nombres:
            resultado.entidades.append(
                EntidadExtraida(
                    nombre=nombre,
                    ambito=Ambito.MAYORES,
                    nombre_localidad="Ciudad",
                    codigo_provincia="46",
                    nombre_provincia="Valencia",
                )
            )
        return resultado


@pytest.fixture
def session_factory() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture
def extractores() -> dict[str, ExtractorFalso]:
    return {
        "cv": ExtractorFalso(Fuente.CV, ["CV uno", "CV dos"]),
        "cat": ExtractorFalso(Fuente.CAT, ["CAT uno"]),
        "can": ExtractorFalso(Fuente.CAN, ["CAN uno", "CAN dos", "CAN tres"]),
    }


@pytest.fixture
def client(session_factory, extractores) -> Iterator[TestClient]:
    def _db() -> Iterator[Session]:
        with session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[obtener_extractores] = lambda: extractores
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_carga_de_una_fuente(client: TestClient) -> None:
    resp = client.post("/carga", json={"cv": True})

    assert resp.status_code == 200
    cuerpo = resp.json()
    assert [r["fuente"] for r in cuerpo["resumenes"]] == ["CV"]
    assert cuerpo["resumenes"][0]["insertadas"] == 2
    assert cuerpo["almacen_antes"] == {"provincias": 0, "localidades": 0, "entidades": 0}
    assert cuerpo["almacen_despues"]["entidades"] == 2


def test_carga_de_las_tres_fuentes_en_orden(client: TestClient) -> None:
    resp = client.post("/carga", json={"can": True, "cat": True, "cv": True})

    cuerpo = resp.json()
    assert [r["fuente"] for r in cuerpo["resumenes"]] == ["CV", "CAT", "CAN"]
    assert cuerpo["almacen_despues"]["entidades"] == 6


def test_repetir_la_carga_no_duplica(client: TestClient) -> None:
    client.post("/carga", json={"cv": True})
    resp = client.post("/carga", json={"cv": True})

    resumen = resp.json()["resumenes"][0]
    assert resumen["insertadas"] == 0
    assert resumen["omitidas_duplicado_bd"] == 2
    assert resp.json()["almacen_despues"]["entidades"] == 2


def test_sin_fuentes_devuelve_422(client: TestClient) -> None:
    assert client.post("/carga", json={}).status_code == 422
    assert client.post("/carga", json={"cv": False, "cat": False, "can": False}).status_code == 422


def test_valor_no_booleano_devuelve_422(client: TestClient) -> None:
    assert client.post("/carga", json={"cv": "quizas"}).status_code == 422


def test_get_carga_devuelve_405(client: TestClient) -> None:
    assert client.get("/carga").status_code == 405


def test_wrapper_caido_se_informa_sin_fallar(client: TestClient, extractores) -> None:
    extractores["cat"].caido = True

    resp = client.post("/carga", json={"cv": True, "cat": True})

    assert resp.status_code == 200
    cv, cat = resp.json()["resumenes"]
    assert cv["insertadas"] == 2
    assert cat["insertadas"] == 0
    assert cat["errores_total"] == 1
    assert cat["errores"][0]["campo"] == "archivo"


def test_borrar_almacen(client: TestClient) -> None:
    client.post("/carga", json={"cv": True})

    resp = client.delete("/almacen")

    assert resp.status_code == 200
    cuerpo = resp.json()
    assert cuerpo["almacen"] == {"provincias": 0, "localidades": 0, "entidades": 0}


def test_409_si_hay_una_operacion_en_curso(client: TestClient) -> None:
    assert api_carga._bloqueo_almacen.acquire(blocking=False)
    try:
        assert client.post("/carga", json={"cv": True}).status_code == 409
        assert client.delete("/almacen").status_code == 409
    finally:
        api_carga._bloqueo_almacen.release()


def test_503_si_la_sesion_falla(client: TestClient) -> None:
    class SesionRota:
        def __init__(self) -> None:
            self.rollbacks = 0

        def scalar(self, *args, **kwargs):
            raise SQLAlchemyError("BD caída")

        def rollback(self) -> None:
            self.rollbacks += 1

        def close(self) -> None:
            pass

    app.dependency_overrides[get_db] = lambda: SesionRota()

    assert client.post("/carga", json={"cv": True}).status_code == 503
    assert not api_carga._bloqueo_almacen.locked()


def test_contar_almacen(session_factory) -> None:
    with session_factory() as db:
        assert contar_almacen(db).entidades == 0


def test_openapi_documenta_campos_ejemplos_y_errores() -> None:
    esquema = app.openapi()

    for nombre in (
        "SolicitudCarga",
        "RespuestaCarga",
        "RespuestaBorrado",
        "ResumenFuenteCarga",
        "TotalesAlmacen",
        "ErrorExtraccion",
        "Reparacion",
    ):
        propiedades = esquema["components"]["schemas"][nombre]["properties"]
        sin_descripcion = [p for p, v in propiedades.items() if not v.get("description")]
        assert not sin_descripcion, (nombre, sin_descripcion)

    carga = esquema["paths"]["/carga"]["post"]
    assert set(carga["requestBody"]["content"]["application/json"]["examples"]) == {
        "cv",
        "cat",
        "can",
        "todas",
        "selenium_visible",
        "ninguna",
    }
    for codigo in ("409", "503"):
        assert carga["responses"][codigo]["content"]["application/json"]["example"]["detail"]


def test_ver_navegador_abre_selenium_visible_solo_en_las_fuentes_pedidas(
    client: TestClient, extractores: dict[str, ExtractorFalso]
) -> None:
    resp = client.post("/carga", json={"cat": True, "ver_navegador": True})

    assert resp.status_code == 200
    assert extractores["cat"].headless is False
    assert extractores["cat"].usar_scraper is True
    assert not hasattr(extractores["cv"], "headless")


def test_sin_ver_navegador_no_cambia_el_modo_de_selenium(
    client: TestClient, extractores: dict[str, ExtractorFalso]
) -> None:
    assert client.post("/carga", json={"cv": True}).status_code == 200
    assert not hasattr(extractores["cv"], "headless")


def test_cancelar_sin_carga_en_curso(client: TestClient) -> None:
    resp = client.post("/carga/cancelar")

    assert resp.status_code == 200
    assert resp.json()["cancelada"] is False
    assert resp.json()["detenida"] is True


def test_cancelar_para_la_carga_y_libera_el_almacen(
    client: TestClient, extractores: dict[str, ExtractorFalso]
) -> None:
    import threading

    empezada = threading.Event()

    class ExtractorLento(ExtractorFalso):
        def extraer(self) -> ResultadoExtraccion:
            empezada.set()
            # Simula la geocodificación: espera hasta que se cancele.
            self.cancelacion.esperar(10)
            self.cancelacion.comprobar()
            raise AssertionError("no se ha cancelado")

    extractores["cv"] = ExtractorLento(Fuente.CV, ["CV uno"])
    respuesta: dict[str, Any] = {}

    def lanzar() -> None:
        respuesta["carga"] = client.post("/carga", json={"cv": True, "cat": True})

    hilo = threading.Thread(target=lanzar)
    hilo.start()
    assert empezada.wait(5)

    cancelacion = client.post("/carga/cancelar")
    hilo.join(5)

    assert cancelacion.status_code == 200
    assert cancelacion.json() == {
        "cancelada": True,
        "detenida": True,
        "mensaje": "Carga cancelada. Ya puedes lanzar otra.",
    }
    assert respuesta["carga"].status_code == 409
    assert respuesta["carga"].json()["detail"] == "Carga cancelada."
    assert not api_carga._bloqueo_almacen.locked()

    # Se puede relanzar en seguida sin el 409 de "otra carga en curso".
    extractores["cv"] = ExtractorFalso(Fuente.CV, ["CV uno"])
    relanzada = client.post("/carga", json={"cv": True, "cat": True})
    assert relanzada.status_code == 200
    assert [r["fuente"] for r in relanzada.json()["resumenes"]] == ["CV", "CAT"]
