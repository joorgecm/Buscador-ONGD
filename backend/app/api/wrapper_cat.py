"""API del Wrapper de Catalunya: expone la fuente XML como JSON."""

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from lxml import etree

from app.schemas.wrapper_cat import EntidadCATOrigen
from app.wrappers.wrapperCAT import WrapperCAT


def obtener_wrapper_cat() -> WrapperCAT:
    """Dependencia que construye el wrapper (se sustituye en los tests)."""
    return WrapperCAT()


app = FastAPI(
    title="API Wrapper CAT - Catalunya",
    version="0.1.0",
    description=(
        "API de búsqueda del wrapper de Catalunya. Lee la fuente original (XML) "
        "y devuelve sus registros en formato JSON, sin transformar, con filtrado opcional."
    ),
)


@app.get(
    "/entidades",
    tags=["Entidades"],
    response_model=list[EntidadCATOrigen],
    summary="API de búsqueda del Wrapper de Catalunya",
    description=(
        "Accede a la fuente de datos XML de Catalunya mediante `WrapperCAT` "
        "y devuelve los registros en formato JSON siguiendo el esquema de origen, "
        "permitiendo filtrado opcional por sus atributos principales."
    ),
)
def buscar_entidades_cat(
    wrapper: Annotated[WrapperCAT, Depends(obtener_wrapper_cat)],
    n_mero_registre: Annotated[
        str | None,
        Query(description="Filtrar por número de registro exacto."),
    ] = None,
    nombre: Annotated[
        str | None,
        Query(description="Filtrar por coincidencia parcial en el nombre de la entidad."),
    ] = None,
    municipio: Annotated[
        str | None,
        Query(description="Filtrar por coincidencia parcial en el municipio."),
    ] = None,
    codigo_postal: Annotated[
        str | None,
        Query(description="Filtrar por código postal exacto."),
    ] = None,
    naturaleza: Annotated[
        str | None,
        Query(description="Filtrar por coincidencia parcial en la naturaleza jurídica."),
    ] = None,
) -> list[EntidadCATOrigen]:
    """Devuelve las entidades leídas desde el archivo XML de Catalunya."""
    try:
        return wrapper.obtener_entidades(
            n_mero_registre=n_mero_registre,
            nombre=nombre,
            municipio=municipio,
            codigo_postal=codigo_postal,
            naturaleza=naturaleza,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except etree.XMLSyntaxError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
