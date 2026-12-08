"""API de carga: extrae de los wrappers, limpia y carga el almacén PostgreSQL."""

import threading
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.extractors import ExtractorCAN, ExtractorCAT, ExtractorCV
from app.schemas.carga import (
    RespuestaBorrado,
    RespuestaCarga,
    ResumenFuenteCarga,
    SolicitudCarga,
)
from app.services.carga import (
    cargar_resultado_en_bd,
    contar_almacen,
    limpiar_geocache,
    vaciar_almacen,
)

# Una sola operación que modifique el almacén a la vez (carga o borrado).
_bloqueo_almacen = threading.Lock()


def obtener_extractores() -> dict[str, Any]:
    """Construye un extractor por fuente (se sustituye en los tests)."""
    usar_scraper = settings.USAR_SELENIUM
    return {
        "cv": ExtractorCV(usar_scraper=usar_scraper),
        "cat": ExtractorCAT(usar_scraper=usar_scraper),
        "can": ExtractorCAN(usar_scraper=usar_scraper),
    }


router = APIRouter()

_DETALLE_OCUPADO = "Ya hay una carga o un borrado en curso. Inténtalo de nuevo al terminar."
_DETALLE_BD = "Error de base de datos."


def _error(descripcion: str, detalle: str) -> dict[str, Any]:
    """Documenta una respuesta de error con su ejemplo."""
    return {
        "description": descripcion,
        "content": {"application/json": {"example": {"detail": detalle}}},
    }


_ERROR_OCUPADO = {409: _error("Ya hay una carga o un borrado en curso.", _DETALLE_OCUPADO)}
_ERROR_BD = {503: _error("La base de datos no está disponible.", _DETALLE_BD)}

_EJEMPLOS_SOLICITUD: dict[str, Any] = {
    "cv": {
        "summary": "Solo la Comunitat Valenciana",
        "value": {"cv": True},
    },
    "cat": {
        "summary": "Solo Catalunya",
        "value": {"cat": True},
    },
    "can": {
        "summary": "Solo Canarias",
        "value": {"can": True},
    },
    "todas": {
        "summary": "Las tres fuentes",
        "value": {"cv": True, "cat": True, "can": True},
    },
    "ninguna": {
        "summary": "Ninguna fuente (devuelve 422)",
        "value": {},
    },
}


def _adquirir_bloqueo() -> None:
    if not _bloqueo_almacen.acquire(blocking=False):
        raise HTTPException(status_code=409, detail=_DETALLE_OCUPADO)


@router.post(
    "/carga",
    tags=["Carga"],
    response_model=RespuestaCarga,
    summary="Cargar fuentes en el almacén",
    description=(
        "Para cada fuente marcada (en el orden CV, CAT, CAN) obtiene los datos de su wrapper, "
        "los limpia y los inserta en el almacén, sin duplicar lo ya cargado. Si un wrapper no "
        "responde, la petición no falla: el problema aparece como error en el resumen de esa "
        "fuente. Devuelve el informe por fuente y los totales del almacén antes y después."
    ),
    responses={**_ERROR_OCUPADO, **_ERROR_BD},
)
def cargar(
    solicitud: Annotated[SolicitudCarga, Body(openapi_examples=_EJEMPLOS_SOLICITUD)],
    db: Annotated[Session, Depends(get_db)],
    extractores: Annotated[dict[str, Any], Depends(obtener_extractores)],
) -> RespuestaCarga:
    _adquirir_bloqueo()
    try:
        antes = contar_almacen(db)
        resumenes: list[ResumenFuenteCarga] = []
        for codigo in ("cv", "cat", "can"):
            if getattr(solicitud, codigo):
                resultado = extractores[codigo].extraer()
                resumenes.append(cargar_resultado_en_bd(db, resultado))
        despues = contar_almacen(db)
        return RespuestaCarga(resumenes=resumenes, almacen_antes=antes, almacen_despues=despues)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail=_DETALLE_BD) from exc
    finally:
        _bloqueo_almacen.release()


@router.delete(
    "/almacen",
    tags=["Carga"],
    response_model=RespuestaBorrado,
    summary="Vaciar el almacén",
    description=(
        "Elimina todas las provincias, localidades y entidades y reinicia los identificadores. "
        "Opcionalmente borra también la caché de geocodificación."
    ),
    responses={**_ERROR_OCUPADO, **_ERROR_BD},
)
def borrar_almacen(
    db: Annotated[Session, Depends(get_db)],
    limpiar_cache: Annotated[
        bool,
        Query(description="Eliminar también la caché de geocodificación."),
    ] = False,
) -> RespuestaBorrado:
    _adquirir_bloqueo()
    try:
        vaciar_almacen(db)
        cache_eliminada = limpiar_geocache() if limpiar_cache else False
        return RespuestaBorrado(
            mensaje="Almacén vaciado.",
            cache_eliminada=cache_eliminada,
            almacen=contar_almacen(db),
        )
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail=_DETALLE_BD) from exc
    finally:
        _bloqueo_almacen.release()
