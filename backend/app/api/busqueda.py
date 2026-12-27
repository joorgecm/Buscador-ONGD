"""Búsqueda de entidades en el almacén integrado."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import ColumnElement, Select, String, cast, func, select
from sqlalchemy.exc import OperationalError, TimeoutError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import Ambito, Entidad, Localidad, Provincia
from app.schemas.carga import EntidadVista

router = APIRouter(tags=["Búsqueda"])

_ERROR_BD = "Error de base de datos."
_RESPUESTAS_BD = {
    503: {
        "description": "La base de datos no está disponible.",
        "content": {"application/json": {"example": {"detail": _ERROR_BD}}},
    }
}

_CONSULTA_ENTIDADES = (
    select(
        Entidad.cod_entidad,
        Entidad.nombre,
        cast(Entidad.ambito, String).label("ambito"),
        Entidad.direccion,
        Entidad.codigo_postal,
        Entidad.longitud,
        Entidad.latitud,
        Entidad.contacto,
        Entidad.url,
        Localidad.nombre.label("localidad"),
        Provincia.codigo.label("codigo_provincia"),
        Provincia.nombre.label("provincia"),
    )
    .join(Entidad.localidad)
    .join(Localidad.provincia)
    .order_by(Entidad.cod_entidad)
)


def _contiene(columna: Any, valor: str) -> ColumnElement[bool]:
    """Coincidencia parcial sin distinguir mayúsculas ni tildes (extensión `unaccent`)."""
    # Escapa los comodines de LIKE para buscarlos como texto normal.
    patron = valor.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return func.unaccent(columna).ilike(func.unaccent(f"%{patron}%"), escape="\\")


def _leer_entidades(db: Session, consulta: Select) -> list[EntidadVista]:
    try:
        filas = db.execute(consulta).mappings().all()
    except (OperationalError, TimeoutError) as exc:
        raise HTTPException(status_code=503, detail=_ERROR_BD) from exc

    return [EntidadVista.model_validate(fila) for fila in filas]


@router.get(
    "/entidades",
    response_model=list[EntidadVista],
    summary="Buscar entidades con el formulario",
    description=(
        "Consulta el almacén con todos los filtros indicados y devuelve las entidades "
        "ordenadas por identificador."
    ),
    responses=_RESPUESTAS_BD,
)
def buscar_entidades(
    db: Annotated[Session, Depends(get_db)],
    localidad: Annotated[
        str | None,
        Query(max_length=150, description="Parte del nombre de la localidad."),
    ] = None,
    provincia: Annotated[
        str | None,
        Query(max_length=100, description="Parte del nombre de la provincia."),
    ] = None,
    codigo_postal: Annotated[
        str | None,
        Query(pattern=r"^[0-9]{5}$", description="Código postal exacto de cinco cifras."),
    ] = None,
    ambito: Annotated[
        Ambito | None,
        Query(description="Ámbito de actuación de la entidad."),
    ] = None,
    direccion: Annotated[
        str | None,
        Query(max_length=300, description="Parte de la dirección o del nombre de la calle."),
    ] = None,
) -> list[EntidadVista]:
    consulta = _CONSULTA_ENTIDADES

    if localidad:
        consulta = consulta.where(_contiene(Localidad.nombre, localidad))
    if provincia:
        consulta = consulta.where(_contiene(Provincia.nombre, provincia))
    if codigo_postal is not None:
        consulta = consulta.where(Entidad.codigo_postal == codigo_postal)
    if ambito is not None:
        consulta = consulta.where(Entidad.ambito == ambito)
    if direccion:
        consulta = consulta.where(_contiene(Entidad.direccion, direccion))

    return _leer_entidades(db, consulta)


@router.get(
    "/entidades/mapa",
    response_model=list[EntidadVista],
    summary="Obtener las entidades para el mapa",
    description=(
        "Devuelve todas las entidades del almacén en una sola respuesta, con sus coordenadas "
        "WGS84 cuando están disponibles. El cliente decide qué marcadores mostrar."
    ),
    responses=_RESPUESTAS_BD,
)
def listar_entidades_mapa(db: Annotated[Session, Depends(get_db)]) -> list[EntidadVista]:
    return _leer_entidades(db, _CONSULTA_ENTIDADES)
