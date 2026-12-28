import csv
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from app.core.config import BACKEND_DIR, settings

_ARTICULO_ENTRE_PARENTESIS_RE = re.compile(
    r"^(?P<nombre>.+?)\((?P<articulo>l'|la|el|els|les)\)$", re.I
)


@dataclass(frozen=True, slots=True)
class MunicipioCat:
    cod_ine: str
    nombre: str
    cod_provincia: str


def _abrir_catalogo(csv_path: Path | str) -> list[dict[str, str]]:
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


def clave_texto(texto: str | None) -> str:
    if not texto:
        return ""
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFD", texto.casefold()) if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"[^a-z0-9]", "", sin_tildes)


def provincias_municipios_can(csv_path: Path | str | None = None) -> dict[str, str]:
    """Código de provincia de cada municipio de Canarias, por su nombre normalizado."""
    filas = _abrir_catalogo(csv_path if csv_path is not None else settings.MUNICIPIOS_CAN_PATH)
    return {clave_texto(fila["nombre"]): fila["cod_provincia"] for fila in filas}


def mismo_municipio(nombre: str | None, oficial: str | None) -> bool:
    """Compara dos nombres, que pueden ser bilingües ('Elx/Elche'), sin tildes ni mayúsculas."""
    claves_nombre = {clave_texto(parte) for parte in (nombre or "").split("/")} - {""}
    claves_oficial = {clave_texto(parte) for parte in (oficial or "").split("/")} - {""}
    return bool(claves_nombre & claves_oficial)


class CatalogoMunicipios:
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
        coincidencia = _ARTICULO_ENTRE_PARENTESIS_RE.match(texto.strip())
        if coincidencia is None:
            return texto
        articulo = coincidencia.group("articulo").casefold()
        nombre = coincidencia.group("nombre")
        return f"{articulo}{nombre}" if articulo.endswith("'") else f"{articulo} {nombre}"

    def resolver(self, texto: str | None) -> MunicipioCat | None:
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
        municipio = self.resolver(texto)
        return municipio.cod_provincia if municipio else None
