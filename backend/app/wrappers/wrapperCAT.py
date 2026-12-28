"""Wrapper de Catalunya (XML): lee el fichero y devuelve los registros sin limpiar."""

from pathlib import Path

from lxml import etree

from app.core.config import settings
from app.schemas.origen_cat import EntidadCATOrigen
from app.wrappers.comun import contiene_texto, es_igual, resolver_ruta

CAMPOS_ORIGEN_CAT: tuple[str, ...] = (
    "n_mero_registre",
    "nom_de_l_entitat",
    "naturalesa",
    "cif_entitat",
    "adre_a",
    "codi_postal",
    "municipi",
    "tel_fon",
    "tel_fon_m_bil",
    "correu_electr_nic",
    "web",
)


def _normalizar_texto(valor: str | None) -> str | None:
    if valor is None:
        return None
    texto = valor.strip()
    if texto == "":
        return None
    return texto


class WrapperCAT:
    def __init__(self, xml_path: Path | str | None = None) -> None:
        self.xml_path: Path = resolver_ruta(
            xml_path if xml_path is not None else settings.CAT_XML_PATH
        )

    def _leer_elementos(self) -> list[etree._Element]:
        if not self.xml_path.is_file():
            raise FileNotFoundError(
                f"No se encontró el archivo XML de Catalunya en: {self.xml_path}"
            )
        arbol = etree.parse(str(self.xml_path), etree.XMLParser(remove_blank_text=True))
        return arbol.getroot().findall("entitat")

    def obtener_entidades(
        self,
        *,
        n_mero_registre: str | None = None,
        nombre: str | None = None,
        municipio: str | None = None,
        codigo_postal: str | None = None,
        naturaleza: str | None = None,
    ) -> list[EntidadCATOrigen]:
        resultados: list[EntidadCATOrigen] = []

        for posicion, elemento in enumerate(self._leer_elementos(), start=1):
            datos_extraidos = {
                campo: _normalizar_texto(elemento.findtext(campo)) for campo in CAMPOS_ORIGEN_CAT
            }
            entidad = EntidadCATOrigen(fila=posicion, **datos_extraidos)

            if not self._cumple_filtros(
                entidad,
                n_mero_registre=n_mero_registre,
                nombre=nombre,
                municipio=municipio,
                codigo_postal=codigo_postal,
                naturaleza=naturaleza,
            ):
                continue

            resultados.append(entidad)

        return resultados

    @staticmethod
    def _cumple_filtros(
        entidad: EntidadCATOrigen,
        *,
        n_mero_registre: str | None,
        nombre: str | None,
        municipio: str | None,
        codigo_postal: str | None,
        naturaleza: str | None,
    ) -> bool:
        return (
            es_igual(entidad.n_mero_registre, n_mero_registre)
            and es_igual(entidad.codi_postal, codigo_postal)
            and contiene_texto(entidad.nom_de_l_entitat, nombre)
            and contiene_texto(entidad.municipi, municipio)
            and contiene_texto(entidad.naturalesa, naturaleza)
        )
