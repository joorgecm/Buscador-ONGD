"""Cliente HTTP con el que los extractores consultan las APIs de los wrappers."""

from typing import Any

import httpx

from app.core.config import settings


class ErrorWrapper(Exception):
    """El wrapper no está disponible o respondió con un error."""


def obtener_registros(
    url_base: str,
    *,
    cliente: httpx.Client | None = None,
) -> list[dict[str, Any]]:
    """Pide `GET {url_base}/entidades` y devuelve la lista JSON de registros de origen.

    Lanza `ErrorWrapper` si no hay conexión, si el wrapper responde con un error HTTP
    (por ejemplo 404 si falta el archivo de origen o 422 si está mal formado) o si la
    respuesta no es una lista JSON.
    """
    propio = cliente is None
    http = cliente or httpx.Client(timeout=settings.WRAPPER_TIMEOUT)
    try:
        respuesta = http.get(f"{url_base.rstrip('/')}/entidades")
    except httpx.HTTPError as exc:
        raise ErrorWrapper(f"No se pudo contactar con el wrapper en {url_base}: {exc}") from exc
    finally:
        if propio:
            http.close()

    if respuesta.status_code != 200:
        detalle = _detalle(respuesta)
        raise ErrorWrapper(f"El wrapper respondió {respuesta.status_code}: {detalle}")
    try:
        datos = respuesta.json()
    except ValueError as exc:
        raise ErrorWrapper(f"El wrapper devolvió una respuesta que no es JSON: {exc}") from exc
    if not isinstance(datos, list):
        raise ErrorWrapper("El wrapper debe devolver una lista de entidades")
    return datos


def _detalle(respuesta: httpx.Response) -> str:
    try:
        cuerpo = respuesta.json()
    except ValueError:
        return respuesta.text[:200]
    if isinstance(cuerpo, dict) and "detail" in cuerpo:
        return str(cuerpo["detail"])
    return str(cuerpo)[:200]
