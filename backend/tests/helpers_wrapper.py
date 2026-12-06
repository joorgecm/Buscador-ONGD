"""Sirve ficheros de prueba a través de las APIs de los wrappers, sin red ni puertos.

Cada función devuelve un cliente HTTP en memoria conectado a la aplicación del wrapper,
configurada para leer el fichero indicado. Los extractores lo usan igual que usarían la API
real levantada en otro puerto.
"""

from pathlib import Path

from fastapi.testclient import TestClient

from app.api.wrapper_can import app as app_can
from app.api.wrapper_can import obtener_wrapper_can
from app.api.wrapper_cat import app as app_cat
from app.api.wrapper_cat import obtener_wrapper_cat
from app.api.wrapper_cv import app as app_cv
from app.api.wrapper_cv import obtener_wrapper_cv
from app.wrappers.wrapperCAN import WrapperCAN
from app.wrappers.wrapperCAT import WrapperCAT
from app.wrappers.wrapperCV import WrapperCV


def cliente_cv(ruta: Path | str) -> TestClient:
    app_cv.dependency_overrides[obtener_wrapper_cv] = lambda: WrapperCV(ruta)
    return TestClient(app_cv)


def cliente_cat(ruta: Path | str) -> TestClient:
    app_cat.dependency_overrides[obtener_wrapper_cat] = lambda: WrapperCAT(ruta)
    return TestClient(app_cat)


def cliente_can(ruta: Path | str) -> TestClient:
    app_can.dependency_overrides[obtener_wrapper_can] = lambda: WrapperCAN(ruta)
    return TestClient(app_can)
