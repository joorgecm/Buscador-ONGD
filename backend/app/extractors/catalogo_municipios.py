"""Catálogos de municipios (CSV en `data/`) para comprobar y unificar sus nombres."""

import csv
import re
from dataclasses import dataclass
from pathlib import Path

from app.core.config import BACKEND_DIR, settings
from app.core.texto import clave_texto

_ARTICULO_ENTRE_PARENTESIS_RE = re.compile(
    r"^(?P<nombre>.+?)\((?P<articulo>l'|la|el|els|les)\)$", re.I
)


@dataclass(frozen=True, slots=True)
class MunicipioCat:
    cod_ine: str
    nombre: str
    cod_provincia: str


def _abrir_catalogo(csv_path: Path | str) -> list[dict[str, str]]:
    """Lee un catálogo; una ruta relativa se busca también desde la carpeta del back-end."""
    ruta = Path(csv_path)
    if not ruta.is_absolute() and not ruta.exists():
        ruta = BACKEND_DIR / ruta
    if not ruta.is_file():
        raise FileNotFoundError(f"No se encontró el catálogo de municipios en: {ruta}")
    with ruta.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def nombres_municipios_cv(csv_path: Path | str | None = None) -> dict[str, str]:
    """Nombre oficial de cada municipio de la Comunitat Valenciana por código INE."""
    filas = _abrir_catalogo(csv_path if csv_path is not None else settings.MUNICIPIOS_CV_PATH)
    return {fila["cod_ine"]: fila["nombre"] for fila in filas}


def provincias_municipios_can(csv_path: Path | str | None = None) -> dict[str, str]:
    """Código de provincia de cada municipio de Canarias, por su nombre normalizado."""
    filas = _abrir_catalogo(csv_path if csv_path is not None else settings.MUNICIPIOS_CAN_PATH)
    return {clave_texto(fila["nombre"]): fila["cod_provincia"] for fila in filas}


class CatalogoMunicipios:
    """Municipios de Catalunya. Los busca aunque el nombre venga sin espacios o incompleto."""

    def __init__(self, csv_path: Path | str | None = None) -> None:
        filas = _abrir_catalogo(csv_path if csv_path is not None else settings.MUNICIPIOS_CAT_PATH)
        self.municipios: list[MunicipioCat] = [
            MunicipioCat(fila["cod_ine"], fila["nombre"], fila["cod_provincia"]) for fila in filas
        ]

        self._por_clave: dict[str, MunicipioCat] = {
            clave_texto(m.nombre): m for m in self.municipios
        }

    @staticmethod
    def _normalizar_articulo(texto: str) -> str:
        """Pasa el artículo del final al principio: 'Bisbal(la)' -> 'la Bisbal'."""
        coincidencia = _ARTICULO_ENTRE_PARENTESIS_RE.match(texto.strip())
        if coincidencia is None:
            return texto
        articulo = coincidencia.group("articulo").casefold()
        nombre = coincidencia.group("nombre")
        return f"{articulo}{nombre}" if articulo.endswith("'") else f"{articulo} {nombre}"

    def resolver(self, texto: str | None) -> MunicipioCat | None:
        """Busca el municipio por su nombre exacto o, si solo hay uno posible, por su comienzo."""
        if not texto or not texto.strip():
            return None
        clave = clave_texto(self._normalizar_articulo(texto))
        if not clave:
            return None
        exacto = self._por_clave.get(clave)
        if exacto is not None:
            return exacto
        candidatos = [m for k, m in self._por_clave.items() if k.startswith(clave)]
        if len(candidatos) == 1:
            return candidatos[0]
        return None

    def provincia_de(self, texto: str | None) -> str | None:
        """Código de provincia del municipio, o `None` si no está en el catálogo."""
        municipio = self.resolver(texto)
        return municipio.cod_provincia if municipio else None
