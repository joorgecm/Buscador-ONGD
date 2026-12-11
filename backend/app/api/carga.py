"""API de carga: extrae de los wrappers, limpia y carga el almacén PostgreSQL."""

import threading
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.cancelacion import CargaCancelada, ControlCancelacion
from app.core.config import settings
from app.db.session import get_db
from app.extractors import ExtractorCAN, ExtractorCAT, ExtractorCV
from app.schemas.carga import (
    RespuestaBorrado,
    RespuestaCancelacion,
    RespuestaCarga,
    ResumenFuenteCarga,
    SolicitudCarga,
)
from app.services.carga import (
    cargar_resultado_en_bd,
    contar_almacen,
    vaciar_almacen,
)

# Una sola operación que modifique el almacén a la vez (carga o borrado).
_bloqueo_almacen = threading.Lock()

# Cancelación de la carga en curso: la señal y un aviso de que ya ha terminado.
_cancelacion = ControlCancelacion()
_carga_terminada = threading.Event()
_carga_terminada.set()
# Lo que esperará POST /carga/cancelar a que la carga suelte el almacén.
ESPERA_CANCELACION_SEG = 30.0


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
_DETALLE_CANCELADA = "Carga cancelada."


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
    "selenium_visible": {
        "summary": "Catalunya viendo Selenium en directo",
        "value": {"cat": True, "ver_navegador": True},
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
    _cancelacion.reiniciar()
    _carga_terminada.clear()
    try:
        antes = contar_almacen(db)
        resumenes: list[ResumenFuenteCarga] = []
        for codigo in ("cv", "cat", "can"):
            if getattr(solicitud, codigo):
                _cancelacion.comprobar()
                extractor = extractores[codigo]
                extractor.cancelacion = _cancelacion
                if solicitud.ver_navegador:
                    # Demo: forzar Selenium con Chrome visible aunque el .env lo desactive.
                    extractor.usar_scraper = True
                    extractor.headless = False
                resultado = extractor.extraer()
                _cancelacion.comprobar()
                resumenes.append(cargar_resultado_en_bd(db, resultado))
        despues = contar_almacen(db)
        return RespuestaCarga(resumenes=resumenes, almacen_antes=antes, almacen_despues=despues)
    except CargaCancelada as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=_DETALLE_CANCELADA) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail=_DETALLE_BD) from exc
    finally:
        # Primero soltar el almacén y después avisar, para que quien espera pueda relanzar ya.
        _bloqueo_almacen.release()
        _carga_terminada.set()


@router.post(
    "/carga/cancelar",
    tags=["Carga"],
    response_model=RespuestaCancelacion,
    summary="Cancelar la carga en curso",
    description=(
        "Para la carga que esté en marcha: cierra el Chrome de Selenium y corta la "
        "geocodificación. Las fuentes que ya habían terminado se quedan en el almacén; la que "
        "se estaba procesando no se guarda. Responde cuando la carga ha soltado el almacén, "
        "así que al recibir `detenida: true` se puede lanzar otra carga sin error 409."
    ),
)
def cancelar_carga() -> RespuestaCancelacion:
    if _carga_terminada.is_set():
        return RespuestaCancelacion(
            cancelada=False, detenida=True, mensaje="No hay ninguna carga en curso."
        )
    _cancelacion.cancelar()
    detenida = _carga_terminada.wait(ESPERA_CANCELACION_SEG)
    mensaje = (
        "Carga cancelada. Ya puedes lanzar otra."
        if detenida
        else "Se ha pedido cancelar, pero la carga aún se está deteniendo."
    )
    return RespuestaCancelacion(cancelada=True, detenida=detenida, mensaje=mensaje)


@router.delete(
    "/almacen",
    tags=["Carga"],
    response_model=RespuestaBorrado,
    summary="Vaciar el almacén",
    description=(
        "Elimina todas las provincias, localidades y entidades y reinicia los identificadores."
    ),
    responses={**_ERROR_OCUPADO, **_ERROR_BD},
)
def borrar_almacen(
    db: Annotated[Session, Depends(get_db)],
) -> RespuestaBorrado:
    _adquirir_bloqueo()
    try:
        vaciar_almacen(db)
        return RespuestaBorrado(
            mensaje="Almacén vaciado.",
            almacen=contar_almacen(db),
        )
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail=_DETALLE_BD) from exc
    finally:
        _bloqueo_almacen.release()
