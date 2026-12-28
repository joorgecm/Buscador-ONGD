"""Extractor de Catalunya (origen: XML).

Es la fuente con peor texto: el XML ha perdido espacios y puntos ("AssociacióperlaPau"), que
repone `ReparadorTexto`. Tampoco trae ámbito, que elige un modelo de lenguaje, ni coordenadas,
que se buscan con el scraper.
"""

import re
from dataclasses import dataclass

import httpx
from pydantic import ValidationError

from app.core.cancelacion import ControlCancelacion
from app.core.config import settings
from app.core.texto import clave_texto
from app.extractors.catalogo_municipios import CatalogoMunicipios
from app.extractors.cliente_wrapper import ErrorWrapper, obtener_registros
from app.extractors.common import (
    EntidadExtraida,
    Fuente,
    ResultadoExtraccion,
    TipoError,
)
from app.extractors.contacto import componer_contacto, limpiar_telefono
from app.extractors.reparacion_texto import ReparadorTexto
from app.llm.clasificador_ambito import ClasificadorAmbito
from app.models.ambito import Ambito
from app.schemas.origen_cat import EntidadCATOrigen
from app.scraper.geocoder import GeoScraper, ScraperGeo

PROVINCIAS_CAT: dict[str, str] = {
    "08": "Barcelona",
    "17": "Girona",
    "25": "Lleida",
    "43": "Tarragona",
}

# Rectángulo que contiene a la comunidad, para descartar coordenadas erróneas.
LAT_MIN_CAT, LAT_MAX_CAT = 40.4, 42.95
LON_MIN_CAT, LON_MAX_CAT = 0.1, 3.4

_CP_RE = re.compile(r"^\d{5}$")
_CP_REPARABLE_RE = re.compile(r"^\d{4,5}$")
_SEPARADOR_TELEFONOS_RE = re.compile(r"[\n;,/]+")


@dataclass(slots=True)
class _Candidata:
    """Entidad con los datos del XML ya limpios, a falta del ámbito y las coordenadas."""

    fila: int
    nombre: str
    naturaleza: str | None
    direccion: str | None
    codigo_postal: str | None
    nombre_localidad: str
    codigo_provincia: str
    contacto: str | None
    url: str | None


def leer_wrapper_cat(url_base: str, cliente: httpx.Client | None = None) -> list[EntidadCATOrigen]:
    """Obtiene los registros de Catalunya desde la API del wrapper y los valida."""
    registros = obtener_registros(url_base, cliente=cliente)
    try:
        return [EntidadCATOrigen.model_validate(r) for r in registros]
    except ValidationError as exc:
        raise ErrorWrapper(f"El wrapper CAT devolvió registros no válidos: {exc}") from exc


class ExtractorCAT:
    """Convierte los registros de Catalunya en entidades del modelo global."""

    def __init__(
        self,
        wrapper_url: str | None = None,
        *,
        cliente: httpx.Client | None = None,
        scraper: GeoScraper | None = None,
        usar_scraper: bool = True,
        headless: bool | None = None,
        cancelacion: ControlCancelacion | None = None,
        catalogo: CatalogoMunicipios | None = None,
        clasificador: ClasificadorAmbito | None = None,
    ) -> None:
        self.wrapper_url: str = wrapper_url or settings.WRAPPER_CAT_URL
        self.cliente = cliente
        self.scraper = scraper
        self.usar_scraper = usar_scraper
        # `False` abre Chrome visible (demo); `None` usa SELENIUM_HEADLESS.
        self.headless = headless
        # Permite parar la carga desde otra petición (botón Cancelar).
        self.cancelacion = cancelacion
        self.catalogo = catalogo
        self.clasificador = clasificador

    def extraer(self) -> ResultadoExtraccion:
        """Obtiene los registros del wrapper y los convierte en entidades del modelo global.

        No falla si el wrapper no responde: lo anota como error y devuelve el informe vacío.
        """
        resultado = ResultadoExtraccion(fuente=Fuente.CAT)
        try:
            registros = leer_wrapper_cat(self.wrapper_url, self.cliente)
        except ErrorWrapper as exc:
            resultado.error(
                None,
                "archivo",
                TipoError.FORMATO,
                f"Error al obtener los datos del wrapper CAT: {exc}",
            )
            return resultado

        # Un scraper recibido desde fuera lo cierra quien lo creó; el propio, al terminar.
        scraper_propio: ScraperGeo | None = None
        scraper_activo: GeoScraper | None = self.scraper
        if scraper_activo is None and self.usar_scraper:
            if self.headless is None:
                scraper_propio = ScraperGeo(cancelacion=self.cancelacion)
            else:
                scraper_propio = ScraperGeo(
                    usar_selenium=True, headless=self.headless, cancelacion=self.cancelacion
                )
            scraper_activo = scraper_propio

        try:
            return self._ejecutar_extraccion(registros, scraper_activo, resultado)
        finally:
            if scraper_propio is not None:
                scraper_propio.cerrar()

    def _ejecutar_extraccion(
        self,
        registros: list[EntidadCATOrigen],
        scraper_activo: GeoScraper | None,
        resultado: ResultadoExtraccion,
    ) -> ResultadoExtraccion:
        """Trabaja en dos pasadas para pedir los ámbitos al modelo por lotes y no uno a uno."""
        catalogo = self.catalogo or CatalogoMunicipios()
        # El reparador aprende las palabras de los propios nombres y direcciones de la fuente.
        reparador = ReparadorTexto(
            [t for r in registros for t in (r.nom_de_l_entitat, r.adre_a) if t], catalogo
        )

        candidatas = self._preparar_candidatas(registros, catalogo, reparador, resultado)
        ambitos = self._clasificar(candidatas, resultado)

        for candidata, ambito in zip(candidatas, ambitos, strict=True):
            self._completar_y_agregar(candidata, ambito, scraper_activo, resultado)

        return resultado

    def _preparar_candidatas(
        self,
        registros: list[EntidadCATOrigen],
        catalogo: CatalogoMunicipios,
        reparador: ReparadorTexto,
        resultado: ResultadoExtraccion,
    ) -> list[_Candidata]:
        """Primera pasada: limpia los datos y descarta los duplicados y los no válidos."""
        registros_vistos: set[str] = set()
        cifs_vistos: set[str] = set()
        claves_vistas: set[tuple[str, str, str]] = set()
        candidatas: list[_Candidata] = []

        for reg in registros:
            fila = reg.fila

            # a) Número de registro o CIF repetidos
            numero = reg.n_mero_registre.strip() if reg.n_mero_registre else None
            if numero:
                if numero in registros_vistos:
                    resultado.error(
                        fila,
                        "n_mero_registre",
                        TipoError.DUPLICADO,
                        f"Número de registro duplicado en origen: '{numero}'",
                    )
                    continue
                registros_vistos.add(numero)

            cif = reg.cif_entitat.strip().upper() if reg.cif_entitat else None
            if cif:
                if cif in cifs_vistos:
                    resultado.error(
                        fila,
                        "cif_entitat",
                        TipoError.DUPLICADO,
                        f"CIF duplicado en origen: '{cif}'",
                    )
                    continue
                cifs_vistos.add(cif)

            # b) Datos obligatorios: nombre y municipio
            nombre = self._reparar_campo(
                fila,
                "nom_de_l_entitat",
                reg.nom_de_l_entitat,
                reparador.reparar_texto(reg.nom_de_l_entitat, es_nombre=True),
                resultado,
            )
            if not nombre:
                resultado.error(
                    fila, "nom_de_l_entitat", TipoError.NULO, "El nombre de la entidad es nulo"
                )
                continue

            localidad = self._resolver_localidad(reg, catalogo, resultado)
            if localidad is None:
                continue
            nombre_localidad, codigo_provincia, codigo_postal = localidad

            # c) Dirección
            direccion = self._reparar_campo(
                fila,
                "adre_a",
                reg.adre_a,
                reparador.reparar_texto(reg.adre_a),
                resultado,
            )

            # d) Entidad repetida con otro número de registro
            clave_unica = (
                clave_texto(nombre),
                clave_texto(nombre_localidad),
                clave_texto(direccion),
            )
            if clave_unica in claves_vistas:
                resultado.error(
                    fila,
                    "nom_de_l_entitat",
                    TipoError.DUPLICADO,
                    f"Entidad duplicada: '{nombre}' en '{nombre_localidad}'",
                )
                continue
            claves_vistas.add(clave_unica)

            # e) Contacto y web
            contacto = self._resolver_contacto(reg, reparador, resultado)
            url = self._resolver_url(reg, reparador, resultado)

            candidatas.append(
                _Candidata(
                    fila=fila,
                    nombre=nombre,
                    naturaleza=reg.naturalesa,
                    direccion=direccion,
                    codigo_postal=codigo_postal,
                    nombre_localidad=nombre_localidad,
                    codigo_provincia=codigo_provincia,
                    contacto=contacto,
                    url=url,
                )
            )

        return candidatas

    @staticmethod
    def _reparar_campo(
        fila: int,
        campo: str,
        original: str | None,
        reparado: str | None,
        resultado: ResultadoExtraccion,
    ) -> str | None:
        """Devuelve el texto reparado y, si ha cambiado, lo anota en el informe."""
        if original is None:
            return None
        if reparado is not None and reparado != original:
            resultado.reparacion(
                fila,
                campo,
                original,
                reparado,
                "Reposición heurística de espacios y puntos eliminados en origen",
            )
        return reparado

    def _resolver_localidad(
        self,
        reg: EntidadCATOrigen,
        catalogo: CatalogoMunicipios,
        resultado: ResultadoExtraccion,
    ) -> tuple[str, str, str | None] | None:
        """Devuelve `(municipio, código de provincia, código postal)`.

        El catálogo da el nombre oficial y la provincia. Si el municipio no está, la provincia
        se deduce del código postal. Un código postal no válido se anota como error y se deja
        vacío, para buscarlo después con el scraper.
        """
        fila = reg.fila
        municipio_raw = reg.municipi.strip() if reg.municipi else ""
        if not municipio_raw:
            resultado.error(fila, "municipi", TipoError.NULO, "El municipio es nulo")
            return None

        cp_origen = reg.codi_postal.strip() if reg.codi_postal else ""
        cp_raw = self._reparar_cp(cp_origen)
        codigo_cp = self._provincia_de_cp(cp_raw)
        municipio = catalogo.resolver(municipio_raw)

        if municipio is None:
            if codigo_cp is None:
                resultado.error(
                    fila,
                    "municipi",
                    TipoError.SEMANTICO,
                    f"Municipio '{municipio_raw}' no pertenece a Catalunya y el código postal "
                    f"'{cp_origen}' no es catalán",
                )
                return None
            resultado.reparacion(
                fila,
                "municipi",
                municipio_raw,
                municipio_raw,
                "Municipio no encontrado en el catálogo; provincia deducida del código postal",
            )
            self._informar_cp_reparado(fila, cp_origen, cp_raw, resultado)
            return municipio_raw, codigo_cp, cp_raw

        if municipio.nombre != municipio_raw:
            resultado.reparacion(
                fila,
                "municipi",
                municipio_raw,
                municipio.nombre,
                "Nombre oficial del municipio a partir del catálogo",
            )

        if not cp_raw:
            return municipio.nombre, municipio.cod_provincia, None

        if not _CP_RE.fullmatch(cp_raw):
            resultado.error(
                fila,
                "codi_postal",
                TipoError.FORMATO,
                f"Código postal con formato no válido: '{cp_raw}'",
            )
            return municipio.nombre, municipio.cod_provincia, None

        if cp_raw[:2] != municipio.cod_provincia:
            resultado.error(
                fila,
                "codi_postal",
                TipoError.SEMANTICO,
                f"El código postal '{cp_origen}' no corresponde a la provincia "
                f"{PROVINCIAS_CAT[municipio.cod_provincia]} de '{municipio.nombre}'",
            )
            return municipio.nombre, municipio.cod_provincia, None

        self._informar_cp_reparado(fila, cp_origen, cp_raw, resultado)
        return municipio.nombre, municipio.cod_provincia, cp_raw

    @staticmethod
    def _reparar_cp(cp: str) -> str:
        """Quita separadores y repone el cero inicial; si no es reparable, lo deja igual."""
        compacto = re.sub(r"[\s.\-]", "", cp)
        return compacto.zfill(5) if _CP_REPARABLE_RE.fullmatch(compacto) else cp

    @staticmethod
    def _informar_cp_reparado(
        fila: int, origen: str, reparado: str, resultado: ResultadoExtraccion
    ) -> None:
        if reparado != origen:
            resultado.reparacion(
                fila,
                "codi_postal",
                origen,
                reparado,
                "Código postal sin separadores y con el cero inicial repuesto",
            )

    @staticmethod
    def _provincia_de_cp(cp: str) -> str | None:
        """Provincia del código postal, o `None` si no es de Catalunya."""
        if _CP_RE.fullmatch(cp) and cp[:2] in PROVINCIAS_CAT:
            return cp[:2]
        return None

    def _clasificar(
        self, candidatas: list[_Candidata], resultado: ResultadoExtraccion
    ) -> list[Ambito]:
        """Pide al modelo de lenguaje el ámbito de cada entidad según su nombre y naturaleza."""
        if not candidatas:
            return []
        clasificador = self.clasificador or ClasificadorAmbito()
        respuestas = clasificador.clasificar([(c.nombre, c.naturaleza) for c in candidatas])
        for candidata, respuesta in zip(candidatas, respuestas, strict=True):
            if respuesta.por_defecto:
                resultado.reparacion(
                    candidata.fila,
                    "ambito",
                    None,
                    respuesta.ambito.value,
                    f"Ámbito por defecto: {respuesta.motivo}",
                )
        return [r.ambito for r in respuestas]

    def _completar_y_agregar(
        self,
        candidata: _Candidata,
        ambito: Ambito,
        scraper_activo: GeoScraper | None,
        resultado: ResultadoExtraccion,
    ) -> None:
        """Segunda pasada: busca las coordenadas y el código postal que falte, y añade la entidad.

        El código postal del XML, si es válido, tiene preferencia sobre el del scraper.
        """
        fila = candidata.fila
        nombre_provincia = PROVINCIAS_CAT[candidata.codigo_provincia]
        longitud: float | None = None
        latitud: float | None = None
        codigo_postal = candidata.codigo_postal

        if scraper_activo is not None:
            geo = scraper_activo.geocodificar(
                direccion=candidata.direccion,
                municipio=candidata.nombre_localidad,
                provincia=nombre_provincia,
            )
            if geo.latitud is not None and geo.longitud is not None:
                if LAT_MIN_CAT <= geo.latitud <= LAT_MAX_CAT and (
                    LON_MIN_CAT <= geo.longitud <= LON_MAX_CAT
                ):
                    latitud = round(geo.latitud, 6)
                    longitud = round(geo.longitud, 6)
                else:
                    resultado.error(
                        fila,
                        "coordenadas",
                        TipoError.FUERA_DE_RANGO,
                        f"Coordenadas fuera de Catalunya (lat={geo.latitud:.4f}, "
                        f"lon={geo.longitud:.4f})",
                    )
            if codigo_postal is None and geo.codigo_postal:
                cp_geo = geo.codigo_postal.strip()
                if _CP_RE.fullmatch(cp_geo) and cp_geo[:2] == candidata.codigo_provincia:
                    codigo_postal = cp_geo
                    resultado.reparacion(
                        fila,
                        "codi_postal",
                        None,
                        cp_geo,
                        "Código postal obtenido mediante geocodificación de la dirección",
                    )

            # Coordenadas y código postal son criterios de búsqueda: sin ellos no se carga.
            if latitud is None or longitud is None:
                if geo.latitud is None or geo.longitud is None:
                    resultado.error(
                        fila,
                        "coordenadas",
                        TipoError.NULO,
                        "No se pudieron obtener coordenadas para la dirección",
                    )
                return
            if codigo_postal is None:
                resultado.error(
                    fila,
                    "codi_postal",
                    TipoError.NULO,
                    "No se pudo obtener un código postal válido para la dirección",
                )
                return

        resultado.entidades.append(
            EntidadExtraida(
                nombre=candidata.nombre[:300],
                ambito=ambito,
                direccion=candidata.direccion[:300] if candidata.direccion else None,
                codigo_postal=codigo_postal,
                longitud=longitud,
                latitud=latitud,
                descripcion=candidata.naturaleza,
                contacto=candidata.contacto[:300] if candidata.contacto else None,
                url=candidata.url[:300] if candidata.url else None,
                nombre_localidad=candidata.nombre_localidad[:150],
                codigo_provincia=candidata.codigo_provincia,
                nombre_provincia=nombre_provincia,
            )
        )

    def _resolver_contacto(
        self,
        reg: EntidadCATOrigen,
        reparador: ReparadorTexto,
        resultado: ResultadoExtraccion,
    ) -> str | None:
        """Une los teléfonos fijos y móviles, sin repetirlos, y el correo."""
        telefonos: list[str] = []
        for bruto in (reg.tel_fon, reg.tel_fon_m_bil):
            for trozo in _SEPARADOR_TELEFONOS_RE.split(bruto or ""):
                limpio = limpiar_telefono(reg.fila, trozo, resultado)
                if limpio:
                    telefonos.extend(limpio.split(" / "))
        telefonos = list(dict.fromkeys(telefonos))

        email = self._resolver_email(reg, reparador, resultado)

        return componer_contacto(" / ".join(telefonos), email)

    @staticmethod
    def _resolver_email(
        reg: EntidadCATOrigen,
        reparador: ReparadorTexto,
        resultado: ResultadoExtraccion,
    ) -> str | None:
        """Repone los puntos del correo: 'info@entitatorg' -> 'info@entitat.org'."""
        bruto = reg.correu_electr_nic
        if not bruto:
            return None
        reparado = reparador.reparar_email(bruto)
        if reparado is None or not reparador.email_valido(reparado):
            resultado.error(
                reg.fila,
                "correu_electr_nic",
                TipoError.FORMATO,
                f"Correo electrónico no reparable: '{bruto}'",
            )
            return None
        if reparado != bruto:
            resultado.reparacion(
                reg.fila,
                "correu_electr_nic",
                bruto,
                reparado,
                "Reposición de puntos eliminados y separación de correos",
            )
        return reparado

    @staticmethod
    def _resolver_url(
        reg: EntidadCATOrigen,
        reparador: ReparadorTexto,
        resultado: ResultadoExtraccion,
    ) -> str | None:
        """Repone los puntos de la web: 'http://wwwentitatorg' -> 'http://www.entitat.org'."""
        bruto = reg.web
        if not bruto:
            return None
        reparado = reparador.reparar_url(bruto)
        if reparado is None:
            resultado.error(
                reg.fila, "web", TipoError.FORMATO, f"Dirección web no reparable: '{bruto}'"
            )
            return None
        if reparado != bruto:
            resultado.reparacion(
                reg.fila,
                "web",
                bruto,
                reparado,
                "Reposición de puntos eliminados y normalización del esquema",
            )
        return reparado
