"""API del Wrapper de Canarias: expone la fuente JSON como JSON."""

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query

from app.schemas.wrapper_can import EntidadCANOrigen
from app.wrappers.wrapperCAN import WrapperCAN


def obtener_wrapper_can() -> WrapperCAN:
    """Dependencia que construye el wrapper (se sustituye en los tests)."""
    return WrapperCAN()


app = FastAPI(
    title="API Wrapper CAN - Canarias",
    version="0.1.0",
    description=(
        "API de búsqueda del wrapper de Canarias. Lee la fuente original (JSON) "
        "y devuelve sus registros en formato JSON, sin transformar, con filtrado opcional."
    ),
)


@app.get(
    "/entidades",
    tags=["Entidades"],
    response_model=list[EntidadCANOrigen],
    summary="API de búsqueda del Wrapper de Canarias",
    description=(
        "Accede a la fuente de datos JSON de Canarias mediante `WrapperCAN` "
        "y devuelve los registros en formato JSON siguiendo el esquema de origen, "
        "permitiendo filtrado opcional por sus atributos principales."
    ),
)
def buscar_entidades_can(
    wrapper: Annotated[WrapperCAN, Depends(obtener_wrapper_can)],
    numero_registro: Annotated[
        str | None,
        Query(description="Filtrar por número de registro exacto."),
    ] = None,
    nif: Annotated[
        str | None,
        Query(description="Filtrar por NIF exacto."),
    ] = None,
    denominacion: Annotated[
        str | None,
        Query(description="Filtrar por coincidencia parcial en la denominación."),
    ] = None,
    provincia: Annotated[
        str | None,
        Query(description="Filtrar por coincidencia parcial en el nombre de la provincia."),
    ] = None,
    municipio: Annotated[
        str | None,
        Query(description="Filtrar por coincidencia parcial en el municipio."),
    ] = None,
    isla: Annotated[
        str | None,
        Query(description="Filtrar por coincidencia parcial en la isla."),
    ] = None,
    area: Annotated[
        str | None,
        Query(description="Filtrar por coincidencia parcial en el área de actuación."),
    ] = None,
) -> list[EntidadCANOrigen]:
    """Devuelve las entidades leídas desde el archivo JSON de Canarias."""
    try:
        return wrapper.obtener_entidades(
            numero_registro=numero_registro,
            nif=nif,
            denominacion=denominacion,
            provincia=provincia,
            municipio=municipio,
            isla=isla,
            area=area,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
