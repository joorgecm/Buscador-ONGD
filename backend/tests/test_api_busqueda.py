"""Pruebas de las consultas del formulario y del mapa."""

import unicodedata
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.session import Base, get_db
from app.main import app
from app.models import Ambito, Entidad, Localidad, Provincia


def _unaccent(texto: str | None) -> str | None:
    """Sustituye en SQLite a la extensión `unaccent` de PostgreSQL."""
    if texto is None:
        return None
    descompuesto = unicodedata.normalize("NFD", texto)
    return "".join(c for c in descompuesto if not unicodedata.combining(c))


@pytest.fixture
def client() -> Iterator[TestClient]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _registrar_unaccent(conexion: Any, _registro: Any) -> None:
        conexion.create_function("unaccent", 1, _unaccent)

    Base.metadata.create_all(engine)

    with Session(engine) as db:
        valencia = Provincia(codigo="46", nombre="Valencia")
        alicante = Provincia(codigo="03", nombre="Alicante")
        sueca = Localidad(nombre="Sueca", provincia=valencia)
        ciudad_alicante = Localidad(nombre="Alicante", provincia=alicante)
        db.add_all(
            [
                Entidad(
                    nombre="Centro de Sueca",
                    localidad=sueca,
                    ambito=Ambito.MAYORES,
                    direccion="Calle Nou 5",
                    codigo_postal="46420",
                    longitud=-0.3,
                    latitud=39.25,
                ),
                Entidad(
                    nombre="Asociación de Sueca",
                    localidad=sueca,
                    ambito=Ambito.DISCAPACIDAD,
                    direccion="Calle Colón 1",
                    codigo_postal="46420",
                ),
                Entidad(
                    nombre="Centro de Alicante",
                    localidad=ciudad_alicante,
                    ambito=Ambito.MAYORES,
                    codigo_postal="03015",
                    longitud=-0.49,
                    latitud=38.37,
                ),
            ]
        )
        db.commit()

    def _db() -> Iterator[Session]:
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = _db
    try:
        with TestClient(app) as cliente:
            yield cliente
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_listado_devuelve_los_datos_del_almacen(client: TestClient) -> None:
    respuesta = client.get("/entidades")

    assert respuesta.status_code == 200
    entidades = respuesta.json()
    assert len(entidades) == 3
    ids = [entidad["cod_entidad"] for entidad in entidades]
    assert ids == sorted(ids)
    sueca = next(entidad for entidad in entidades if entidad["nombre"] == "Centro de Sueca")
    assert sueca["localidad"] == "Sueca"
    assert sueca["provincia"] == "Valencia"
    assert sueca["ambito"] == "MAYORES"
    assert (sueca["longitud"], sueca["latitud"]) == (-0.3, 39.25)


@pytest.mark.parametrize(
    ("filtros", "nombres"),
    [
        ({"localidad": "sUE"}, {"Centro de Sueca", "Asociación de Sueca"}),
        ({"provincia": "licANTE"}, {"Centro de Alicante"}),
        ({"direccion": "cAlLe NoU"}, {"Centro de Sueca"}),
        ({"direccion": "colon"}, {"Asociación de Sueca"}),
        ({"direccion": "COLÓN"}, {"Asociación de Sueca"}),
        ({"localidad": "Suéca"}, {"Centro de Sueca", "Asociación de Sueca"}),
        ({"provincia": "valència"}, {"Centro de Sueca", "Asociación de Sueca"}),
        ({"codigo_postal": "03015"}, {"Centro de Alicante"}),
        ({"ambito": "MAYORES"}, {"Centro de Sueca", "Centro de Alicante"}),
        ({"localidad": "Sueca", "ambito": "DISCAPACIDAD"}, {"Asociación de Sueca"}),
        ({"localidad": "Sueca", "codigo_postal": "03015"}, set()),
        ({"localidad": "%"}, set()),
    ],
)
def test_filtros_de_formulario(
    client: TestClient, filtros: dict[str, str], nombres: set[str]
) -> None:
    respuesta = client.get("/entidades", params=filtros)

    assert respuesta.status_code == 200
    assert {entidad["nombre"] for entidad in respuesta.json()} == nombres


def test_mapa_devuelve_todas_las_entidades_tras_una_busqueda_filtrada(client: TestClient) -> None:
    formulario = client.get("/entidades", params={"localidad": "Sueca", "ambito": "MAYORES"})
    assert formulario.status_code == 200
    assert [entidad["nombre"] for entidad in formulario.json()] == ["Centro de Sueca"]

    mapa = client.get("/entidades/mapa")
    assert mapa.status_code == 200
    entidades = {entidad["nombre"]: entidad for entidad in mapa.json()}
    assert entidades.keys() == {"Centro de Sueca", "Asociación de Sueca", "Centro de Alicante"}
    assert entidades["Centro de Alicante"]["codigo_postal"] == "03015"
    assert entidades["Asociación de Sueca"]["latitud"] is None
    assert entidades["Asociación de Sueca"]["longitud"] is None


def test_openapi_distingue_las_dos_rutas() -> None:
    rutas = app.openapi()["paths"]
    filtros = {parametro["name"] for parametro in rutas["/entidades"]["get"]["parameters"]}
    assert filtros == {"localidad", "provincia", "direccion", "codigo_postal", "ambito"}
    assert not rutas["/entidades/mapa"]["get"].get("parameters")


@pytest.mark.parametrize("filtros", [{"codigo_postal": "3015"}, {"ambito": "desconocido"}])
def test_filtros_con_formato_invalido(client: TestClient, filtros: dict[str, str]) -> None:
    assert client.get("/entidades", params=filtros).status_code == 422


@pytest.mark.parametrize("ruta", ["/entidades", "/entidades/mapa"])
def test_base_de_datos_no_disponible(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, ruta: str
) -> None:
    def _fallar(*args, **kwargs):
        raise OperationalError(None, None, OSError("Sin conexión"))

    monkeypatch.setattr(Session, "execute", _fallar)

    respuesta = client.get(ruta)
    assert respuesta.status_code == 503
    assert respuesta.json() == {"detail": "Error de base de datos."}
