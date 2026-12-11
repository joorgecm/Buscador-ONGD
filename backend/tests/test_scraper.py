from unittest.mock import MagicMock, patch

import pytest

from app.scraper.geocoder import (
    DatosGeo,
    ScraperGeo,
    extraer_cp_de_texto,
    limpiar_direccion_busqueda,
)


def test_limpiar_direccion_busqueda() -> None:
    assert limpiar_direccion_busqueda("BUEN CONSEJO, 6, BAJO") == "BUEN CONSEJO, 6"
    assert (
        limpiar_direccion_busqueda("C/SAN JUAN DE DIOS, 7 PTA.19")
        == "Calle SAN JUAN DE DIOS, 7"
    )
    assert (
        limpiar_direccion_busqueda("Avda de Jubalcoy, n.º 34 (Centro Social Altabix)")
        == "Avenida de Jubalcoy, 34"
    )
    assert limpiar_direccion_busqueda("C/ Pintor Sorolla. núm. 28") == "Calle Pintor Sorolla. 28"


def test_extraer_cp_de_texto() -> None:
    texto = (
        "5, Carrer del Mestre Segarra, Benicàssim / Benicasim, "
        "la Plana Alta, Castelló / Castellón, Comunitat Valenciana, 12560, España"
    )
    assert extraer_cp_de_texto(texto) == "12560"
    assert extraer_cp_de_texto("Sin codigo postal") is None
    assert extraer_cp_de_texto("99999 fuera de rango español") is None


def test_scraper_sin_cache_consulta_siempre() -> None:
    scraper = ScraperGeo(usar_selenium=False, min_intervalo_seg=0.0)

    with patch.object(
        scraper,
        "_inversa_nominatim_http",
        return_value=DatosGeo(codigo_postal="46900", latitud=39.437, longitud=-0.465),
    ) as mock_nom:
        res1 = scraper.geocodificar(
            direccion="BUEN CONSEJO, 6",
            municipio="Torrent",
            provincia="València/Valencia",
            latitud=39.437,
            longitud=-0.465,
        )
        assert res1.codigo_postal == "46900"
        assert mock_nom.call_count == 1

        res2 = scraper.geocodificar(
            direccion="BUEN CONSEJO, 6",
            municipio="Torrent",
            provincia="València/Valencia",
            latitud=39.437,
            longitud=-0.465,
        )
        assert res2.codigo_postal == "46900"
        assert mock_nom.call_count == 2


def test_scraper_directa_respaldo_http() -> None:
    scraper = ScraperGeo(usar_selenium=False, min_intervalo_seg=0.0)

    with patch.object(
        scraper,
        "_directa_nominatim_http",
        return_value=DatosGeo(codigo_postal="03202", latitud=38.2699, longitud=-0.7126),
    ):
        res = scraper.geocodificar(
            direccion="Avda de Jubalcoy, 34",
            municipio="Elx/Elche",
            provincia="Alacant/Alicante",
        )
        assert res.codigo_postal == "03202"
        assert res.latitud == 38.2699
        assert res.longitud == -0.7126


def test_extractor_con_headless_false_crea_scraper_visible() -> None:
    from app.extractors import ExtractorCV
    from app.extractors.common import ResultadoExtraccion

    extractor = ExtractorCV("http://wrapper", headless=False)
    with (
        patch("app.extractors.extractorCV.leer_wrapper_cv", return_value=[]),
        patch("app.extractors.extractorCV.ScraperGeo") as scraper_cls,
        patch.object(
            ExtractorCV, "_ejecutar_extraccion", side_effect=lambda r, s, res: res
        ),
    ):
        assert isinstance(extractor.extraer(), ResultadoExtraccion)

    scraper_cls.assert_called_once_with(
        usar_selenium=True, headless=False, cancelacion=None
    )
    scraper_cls.return_value.cerrar.assert_called_once()


def test_scraper_cancelado_no_consulta() -> None:
    from app.core.cancelacion import CargaCancelada, ControlCancelacion

    control = ControlCancelacion()
    scraper = ScraperGeo(usar_selenium=False, cancelacion=control)
    control.cancelar()
    with (
        patch.object(scraper, "_directa_nominatim_http") as http,
        pytest.raises(CargaCancelada),
    ):
        scraper.geocodificar(direccion="Calle Mayor 1", municipio="Valencia", provincia="Valencia")
    http.assert_not_called()


def test_cancelar_mata_el_chrome_del_scraper_registrado() -> None:
    from app.core.cancelacion import ControlCancelacion

    control = ControlCancelacion()
    scraper = ScraperGeo(cancelacion=control)
    driver = scraper._driver = MagicMock()
    driver.service.process.pid = 1234
    with patch("app.scraper.geocoder.subprocess.run") as run:
        control.cancelar()
    assert "1234" in run.call_args.args[0]
    driver.quit.assert_not_called()  # quit() esperaría a la orden en curso
    assert scraper._driver is None
