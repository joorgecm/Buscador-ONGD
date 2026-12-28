"""Funciones comunes a los wrappers de las tres fuentes."""

from pathlib import Path

from app.core.config import BACKEND_DIR


def resolver_ruta(ruta: Path | str) -> Path:
    """Una ruta relativa que no existe se busca desde la carpeta del back-end."""
    ruta = Path(ruta)
    if not ruta.is_absolute() and not ruta.exists():
        return BACKEND_DIR / ruta
    return ruta


def contiene_texto(valor: str | None, filtro: str | None) -> bool:
    """Indica si el campo contiene el texto, sin distinguir mayúsculas. Sin filtro, siempre."""
    if filtro is None:
        return True
    return valor is not None and filtro.strip().casefold() in valor.casefold()


def es_igual(valor: str | None, filtro: str | None, *, ignorar_mayusculas: bool = False) -> bool:
    """Indica si el campo es exactamente el buscado. Sin filtro, siempre."""
    if filtro is None:
        return True
    if valor is None:
        return False
    if ignorar_mayusculas:
        valor, filtro = valor.casefold(), filtro.casefold()
    return valor.strip() == filtro.strip()
