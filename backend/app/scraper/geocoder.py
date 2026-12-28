import os
import re
import subprocess
import time
import unicodedata
from dataclasses import dataclass
from types import TracebackType
from typing import Any, Protocol, Self

import httpx
from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait

from app.core.cancelacion import ControlCancelacion
from app.core.config import settings

NOMINATIM_UI_SEARCH = "https://nominatim.openstreetmap.org/ui/search.html"
NOMINATIM_UI_REVERSE = "https://nominatim.openstreetmap.org/ui/reverse.html"
NOMINATIM_API_SEARCH = "https://nominatim.openstreetmap.org/search"
NOMINATIM_API_REVERSE = "https://nominatim.openstreetmap.org/reverse"
CARTOCIUDAD_API_FIND = "https://www.cartociudad.es/geocoder/api/geocoder/find"
CARTOCIUDAD_API_REVERSE = "https://www.cartociudad.es/geocoder/api/geocoder/reverseGeocode"

USER_AGENT = "BuscadorONGD-IEI-UPV/1.0"
_PALABRAS_COMUNES = set(
    "de del dels la las los el els les al san sant santa "
    "calle carrer avenida avinguda plaza placa paseo passeig camino cami carretera via".split()
)
_CP_ESP_RE = re.compile(r"\b(?:0[1-9]|[1-4]\d|5[0-2])\d{3}\b")


@dataclass(slots=True)
class DatosGeo:
    codigo_postal: str | None = None
    latitud: float | None = None
    longitud: float | None = None


class GeoScraper(Protocol):
    def geocodificar(
        self,
        *,
        direccion: str | None,
        municipio: str,
        provincia: str,
        latitud: float | None = None,
        longitud: float | None = None,
    ) -> DatosGeo: ...


def limpiar_direccion_busqueda(direccion: str | None) -> str:
    if not direccion:
        return ""
    texto = re.sub(r"\([^)]*\)", " ", direccion)
    reemplazos = (
        # Palabras pegadas en origen: "Avdadela Ràpitanº 49" -> "Avda de la Ràpita 49".
        (r"^(avda|avinguda|avenida|carrer|calle|passeig|paseo|plaça|plaza)dela\s", r"\1 de la "),
        (r"^(avda|avinguda|avenida|carrer|calle|passeig|paseo|plaça|plaza)(del?s?)\s", r"\1 \2 "),
        (r"(?<=\w)n[º°]\s*(?=\d)", " "),
        (r"\bC/\s*", "Calle "),
        (r"\bCL\.?\s+", "Calle "),
        (r"\bAVDA\.?\s+", "Avenida "),
        (r"\bAV\.?\s+", "Avenida "),
        (r"\bPZA\.?\s+", "Plaza "),
        (r"\bPL\.?\s+", "Plaza "),
        (r"\bPCA\.?\s+", "Plaça "),
        (r"\bCTRA\.?\s+", "Carretera "),
        (r"\bCRTRA\.?\s+", "Carretera "),
        (r"\bPDA\.?\s+", "Partida "),
        (r"\bS/N\b", ""),
        (r"\bBAJO\b", ""),
        (r"\bPTA\.?\s*\w+", ""),
        (r"\bN[ÚU]M\.?\s*", ""),
        (r"\bN[º°.]+\s*", ""),
        # Las dos grafías son válidas, pero los callejeros usan la oficial.
        (r"\bM[ÉE]JICO\b", "México"),
    )
    for patron, sustituto in reemplazos:
        texto = re.sub(patron, sustituto, texto, flags=re.IGNORECASE)
    texto = re.sub(r"\s+,", ",", texto)
    return " ".join(texto.split()).strip(" ,.-")


def variantes_direccion(direccion: str | None) -> list[str]:
    """Dirección limpia y, si lleva piso o puerta detrás del número, solo calle y número."""
    completa = limpiar_direccion_busqueda(direccion)
    if not completa:
        return []
    variantes = [completa]
    # El número no puede ir seguido de "de": en "Calle 25 de Abril 3" el portal es el 3.
    portal = re.match(r"^(.*?[^\W\d]{2,}.*?)[\s,]+(\d+)\b(?!\s+de\b)", completa, re.IGNORECASE)
    if portal is not None:
        corta = f"{portal.group(1).strip(' ,.-')} {portal.group(2)}"
        if corta.replace(",", "") != completa.replace(",", ""):
            variantes.append(corta)
    return variantes


def _claves_toponimo(nombre: str) -> set[str]:
    sin_tildes = "".join(
        c
        for c in unicodedata.normalize("NFD", nombre.casefold())
        if unicodedata.category(c) != "Mn"
    )
    return {re.sub(r"[^a-z0-9]", "", parte) for parte in sin_tildes.split("/")} - {""}


def _palabras(texto: str) -> set[str]:
    """Palabras que distinguen un nombre, sin tildes, artículos ni preposiciones."""
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFD", texto.casefold()) if unicodedata.category(c) != "Mn"
    )
    return set(re.findall(r"[a-z]{2,}", sin_tildes)) - _PALABRAS_COMUNES


def _coincide_con_consulta(datos: dict[str, Any], consulta: str, municipio: str) -> bool:
    """Descarta las respuestas de CartoCiudad que son otra calle u otro municipio.

    Si no encuentra la calle responde con la más parecida: para una calle inexistente de
    Barcelona devuelve la "Calle Barcelona" de Calafell.
    """
    calle = _palabras(limpiar_direccion_busqueda(str(datos.get("address") or "")))
    calle_pedida = _palabras(consulta.split(",")[0])
    municipio_devuelto = _palabras(str(datos.get("muni") or ""))
    return bool(calle & calle_pedida) and bool(municipio_devuelto & _palabras(municipio))


def _es_centro_municipio(nombre_resultado: str, municipio: str) -> bool:
    """Indica si el resultado es el propio municipio y no una dirección dentro de él."""
    primera_parte = nombre_resultado.split(",")[0]
    return bool(_claves_toponimo(primera_parte) & _claves_toponimo(municipio))


def extraer_cp_de_texto(texto: str | None) -> str | None:
    if not texto:
        return None
    coincidencias = _CP_ESP_RE.findall(texto)
    return coincidencias[-1] if coincidencias else None


def _limpiar_toponimo(nombre: str) -> str:
    # Para topónimos bilingües como 'València/Valencia' o 'Pinós, el/Pinoso', tomar una forma limpia
    parte = nombre.split("/")[-1].strip()
    if "," in parte:
        trozos = [p.strip() for p in parte.split(",") if p.strip()]
        if len(trozos) == 2 and trozos[1].lower() in {"el", "la", "els", "les", "los", "las"}:
            return f"{trozos[1]} {trozos[0]}"
    return parte


class ScraperGeo:
    def __init__(
        self,
        *,
        usar_selenium: bool | None = None,
        headless: bool | None = None,
        timeout: float = 10.0,
        min_intervalo_seg: float = 1.0,
        pausa_visible_seg: float = 1.0,
        cancelacion: ControlCancelacion | None = None,
    ) -> None:
        self.usar_selenium = settings.USAR_SELENIUM if usar_selenium is None else usar_selenium
        self.headless = settings.SELENIUM_HEADLESS if headless is None else headless
        self.timeout = timeout
        self.min_intervalo_seg = min_intervalo_seg
        # Con el navegador visible se hace una pausa tras cada paso para poder seguirlo.
        self.pausa_visible_seg = pausa_visible_seg

        self._driver: WebDriver | None = None
        self._selenium_disponible: bool = True
        self._ultima_peticion_ts: float = 0.0
        # Si se cancela la carga, `abortar()` corta al momento lo que esté haciendo Chrome.
        self.cancelacion = cancelacion
        if cancelacion is not None:
            cancelacion.registrar(self)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.cerrar()

    def cerrar(self) -> None:
        if self._driver is not None:
            try:
                self._driver.quit()
            except Exception:
                pass
            finally:
                self._driver = None

    def abortar(self) -> None:
        """Mata chromedriver y su Chrome al momento (se llama desde otro hilo al cancelar).

        `quit()` no sirve aquí: espera a que acabe la orden de Selenium en curso, que puede
        tardar hasta el timeout de carga de página. Al matar el proceso, esa orden falla en el
        acto y la carga ve la cancelación.
        """
        driver, self._driver = self._driver, None
        if driver is None:
            return
        proceso = getattr(getattr(driver, "service", None), "process", None)
        pid = getattr(proceso, "pid", None)
        if not isinstance(pid, int):
            return
        try:
            if os.name == "nt":
                comando = ["taskkill", "/F", "/T", "/PID", str(pid)]
            else:
                comando = ["pkill", "-KILL", "-P", str(pid)]
            subprocess.run(comando, capture_output=True, timeout=5, check=False)
            if proceso is not None and os.name != "nt":
                proceso.kill()
        except (OSError, subprocess.SubprocessError):
            pass

    def _respetar_rate_limit(self) -> None:
        restante = self.min_intervalo_seg - (time.monotonic() - self._ultima_peticion_ts)
        if restante > 0:
            self._esperar(restante)
        self._ultima_peticion_ts = time.monotonic()

    def _pausa_demo(self) -> None:
        if not self.headless and self.pausa_visible_seg > 0:
            self._esperar(self.pausa_visible_seg)

    def _esperar(self, segundos: float) -> None:
        if self.cancelacion is not None:
            self.cancelacion.esperar(segundos)
        else:
            time.sleep(segundos)

    def _comprobar_cancelacion(self) -> None:
        if self.cancelacion is not None:
            self.cancelacion.comprobar()

    def geocodificar(
        self,
        *,
        direccion: str | None,
        municipio: str,
        provincia: str,
        latitud: float | None = None,
        longitud: float | None = None,
    ) -> DatosGeo:
        self._comprobar_cancelacion()
        if latitud is not None and longitud is not None:
            resultado = self._resolver_inversa(latitud, longitud)
            if resultado.codigo_postal is None:
                respaldo = self._resolver_directa(direccion, municipio, provincia)
                resultado.codigo_postal = respaldo.codigo_postal
        else:
            resultado = self._resolver_directa(direccion, municipio, provincia)
            if (
                resultado.codigo_postal is None
                and resultado.latitud is not None
                and resultado.longitud is not None
            ):
                # Se encontró la dirección pero sin código postal: se busca por su posición.
                resultado = self._resolver_inversa(resultado.latitud, resultado.longitud)

        # No devolver un resultado a medias de una carga cancelada.
        self._comprobar_cancelacion()
        return resultado

    def _obtener_driver(self) -> WebDriver | None:
        if not self.usar_selenium or not self._selenium_disponible:
            return None
        if self._driver is not None:
            return self._driver

        opciones = Options()
        if self.headless:
            opciones.add_argument("--headless=new")
        opciones.add_argument("--no-sandbox")
        opciones.add_argument("--disable-dev-shm-usage")
        opciones.add_argument("--disable-gpu")
        opciones.add_argument("--window-size=1280,800")
        opciones.add_argument(f"--user-agent={USER_AGENT}")

        try:
            self._driver = webdriver.Chrome(options=opciones)
            self._driver.set_page_load_timeout(self.timeout)
            return self._driver
        except WebDriverException:
            self._selenium_disponible = False
            return None

    def _resolver_inversa(self, latitud: float, longitud: float) -> DatosGeo:
        if self.usar_selenium:
            via_selenium = self._inversa_selenium(latitud, longitud)
            if via_selenium.codigo_postal is not None:
                return via_selenium

        via_nominatim = self._inversa_nominatim_http(latitud, longitud)
        if via_nominatim.codigo_postal is not None:
            return via_nominatim

        via_cartociudad = self._inversa_cartociudad_http(latitud, longitud)
        if via_cartociudad.codigo_postal is not None:
            return via_cartociudad

        return DatosGeo(codigo_postal=None, latitud=latitud, longitud=longitud)

    def _resolver_directa(
        self, direccion: str | None, municipio: str, provincia: str
    ) -> DatosGeo:
        """Busca la dirección; si no aparece, devuelve `DatosGeo` vacío.

        No recurre al centro del municipio: serían unas coordenadas y un código postal que
        no son los de la entidad.
        """
        mun_limpio = _limpiar_toponimo(municipio)
        prov_limpia = _limpiar_toponimo(provincia)
        consultas = [
            f"{variante}, {mun_limpio}, {prov_limpia}, España"
            for variante in variantes_direccion(direccion)
        ]

        for consulta in consultas:
            if self.usar_selenium:
                via_sel = self._directa_selenium(consulta, municipio)
                if via_sel.latitud is not None and via_sel.codigo_postal is not None:
                    return via_sel

            via_nom = self._directa_nominatim_http(consulta, municipio)
            if via_nom.latitud is not None and via_nom.codigo_postal is not None:
                return via_nom

            via_cc = self._directa_cartociudad_http(consulta, municipio)
            if via_cc.latitud is not None:
                return DatosGeo(
                    codigo_postal=via_cc.codigo_postal or via_nom.codigo_postal,
                    latitud=via_cc.latitud,
                    longitud=via_cc.longitud,
                )

            if via_nom.latitud is not None:
                return via_nom

        return DatosGeo()

    def _inversa_selenium(self, latitud: float, longitud: float) -> DatosGeo:
        self._comprobar_cancelacion()
        driver = self._obtener_driver()
        if driver is None:
            return DatosGeo(latitud=latitud, longitud=longitud)

        try:
            self._respetar_rate_limit()
            driver.get(NOMINATIM_UI_REVERSE)
            wait = WebDriverWait(driver, self.timeout)

            input_lat = wait.until(ec.presence_of_element_located((By.ID, "reverse-lat")))
            input_lon = driver.find_element(By.ID, "reverse-lon")
            boton = driver.find_element(By.CSS_SELECTOR, "button[type='submit']")

            input_lat.clear()
            input_lat.send_keys(f"{latitud:.6f}")
            input_lon.clear()
            input_lon.send_keys(f"{longitud:.6f}")
            self._pausa_demo()
            boton.click()

            wait.until(
                ec.presence_of_element_located((By.CSS_SELECTOR, "#searchresults .result, #intro"))
            )
            self._pausa_demo()
            resultados = driver.find_elements(By.CSS_SELECTOR, "#searchresults .result")
            if not resultados:
                return DatosGeo(latitud=latitud, longitud=longitud)

            nombre = resultados[0].find_element(By.CSS_SELECTOR, "span.name").text
            cp = extraer_cp_de_texto(nombre)
            return DatosGeo(codigo_postal=cp, latitud=latitud, longitud=longitud)
        except Exception:
            return DatosGeo(latitud=latitud, longitud=longitud)

    def _directa_selenium(self, consulta: str, municipio: str) -> DatosGeo:
        self._comprobar_cancelacion()
        driver = self._obtener_driver()
        if driver is None:
            return DatosGeo()

        try:
            self._respetar_rate_limit()
            driver.get(NOMINATIM_UI_SEARCH)
            wait = WebDriverWait(driver, self.timeout)

            input_q = wait.until(ec.presence_of_element_located((By.ID, "q")))
            boton = driver.find_element(By.CSS_SELECTOR, "button[type='submit']")

            input_q.clear()
            input_q.send_keys(consulta)
            self._pausa_demo()
            boton.click()

            wait.until(
                ec.presence_of_element_located(
                    (By.CSS_SELECTOR, "#searchresults .result, .noresults")
                )
            )
            self._pausa_demo()
            resultados = driver.find_elements(By.CSS_SELECTOR, "#searchresults .result")
            if not resultados:
                return DatosGeo()

            primero = resultados[0]
            nombre = primero.find_element(By.CSS_SELECTOR, "span.name").text
            if _es_centro_municipio(nombre, municipio):
                return DatosGeo()
            coords_txt = (
                primero.find_element(By.CSS_SELECTOR, "p.coords").get_attribute("textContent")
                or ""
            )

            lat, lon = self._parsear_coords_ui(coords_txt)
            cp = extraer_cp_de_texto(nombre)
            return DatosGeo(codigo_postal=cp, latitud=lat, longitud=lon)
        except Exception:
            return DatosGeo()

    @staticmethod
    def _parsear_coords_ui(texto: str) -> tuple[float | None, float | None]:
        partes = [p.strip() for p in texto.split(",")]
        if len(partes) != 2:
            return None, None
        try:
            return float(partes[0]), float(partes[1])
        except ValueError:
            return None, None

    def _inversa_nominatim_http(self, latitud: float, longitud: float) -> DatosGeo:
        self._comprobar_cancelacion()
        try:
            self._respetar_rate_limit()
            resp = httpx.get(
                NOMINATIM_API_REVERSE,
                params={
                    "format": "jsonv2",
                    "lat": f"{latitud:.6f}",
                    "lon": f"{longitud:.6f}",
                    "addressdetails": 1,
                },
                headers={"User-Agent": USER_AGENT},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            cp = extraer_cp_de_texto(
                data.get("address", {}).get("postcode")
            ) or extraer_cp_de_texto(data.get("display_name"))
            return DatosGeo(codigo_postal=cp, latitud=latitud, longitud=longitud)
        except Exception:
            return DatosGeo(latitud=latitud, longitud=longitud)

    def _directa_nominatim_http(self, consulta: str, municipio: str) -> DatosGeo:
        self._comprobar_cancelacion()
        try:
            self._respetar_rate_limit()
            resp = httpx.get(
                NOMINATIM_API_SEARCH,
                params={
                    "format": "jsonv2",
                    "q": consulta,
                    "countrycodes": "es",
                    "addressdetails": 1,
                    "limit": 1,
                },
                headers={"User-Agent": USER_AGENT},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            items = resp.json()
            if not items:
                return DatosGeo()
            primero = items[0]
            if _es_centro_municipio(primero.get("display_name") or "", municipio):
                return DatosGeo()
            cp = extraer_cp_de_texto(
                primero.get("address", {}).get("postcode")
            ) or extraer_cp_de_texto(primero.get("display_name"))
            lat = float(primero["lat"]) if "lat" in primero else None
            lon = float(primero["lon"]) if "lon" in primero else None
            return DatosGeo(codigo_postal=cp, latitud=lat, longitud=lon)
        except Exception:
            return DatosGeo()

    def _inversa_cartociudad_http(self, latitud: float, longitud: float) -> DatosGeo:
        self._comprobar_cancelacion()
        data = self._peticion_cartociudad(
            CARTOCIUDAD_API_REVERSE, {"lat": f"{latitud:.6f}", "lon": f"{longitud:.6f}"}
        )
        if not isinstance(data, dict):
            return DatosGeo(latitud=latitud, longitud=longitud)
        cp = extraer_cp_de_texto(str(data.get("postalCode") or ""))
        return DatosGeo(codigo_postal=cp, latitud=latitud, longitud=longitud)

    def _directa_cartociudad_http(self, consulta: str, municipio: str) -> DatosGeo:
        self._comprobar_cancelacion()
        # Sin el país: CartoCiudad lo toma por una calle ("Plaça Espanya").
        consulta = consulta.removesuffix(", España")
        data = self._peticion_cartociudad(CARTOCIUDAD_API_FIND, {"q": consulta})
        if not isinstance(data, dict):
            return DatosGeo()
        if not _coincide_con_consulta(data, consulta, municipio):
            return DatosGeo()
        cp = extraer_cp_de_texto(str(data.get("postalCode") or ""))
        lat = float(data["lat"]) if data.get("lat") is not None else None
        lon = float(data["lng"]) if data.get("lng") is not None else None
        return DatosGeo(codigo_postal=cp, latitud=lat, longitud=lon)

    def _peticion_cartociudad(self, url: str, params: dict[str, str]) -> Any:
        headers = {"User-Agent": USER_AGENT}
        try:
            resp = httpx.get(url, params=params, headers=headers, timeout=self.timeout)
            resp.raise_for_status()
            return resp.json()
        except httpx.ConnectError:
            try:
                resp = httpx.get(
                    url, params=params, headers=headers, timeout=self.timeout, verify=False
                )
                resp.raise_for_status()
                return resp.json()
            except Exception:
                return None
        except Exception:
            return None