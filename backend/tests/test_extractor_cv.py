from pathlib import Path

from app.core.config import BACKEND_DIR
from app.extractors.common import Fuente, TipoError
from app.extractors.extractorCV import ExtractorCV
from app.models.ambito import Ambito
from app.scraper.geocoder import DatosGeo
from tests.helpers_wrapper import cliente_cv

MUESTRA_CSV = BACKEND_DIR / "data" / "muestra_entidades_CV_20.csv"
COMPLETO_CSV = BACKEND_DIR / "data" / "entidades_CV.csv"


class ScraperMock:
    def __init__(
        self,
        cp: str = "46900",
        lat: float | None = None,
        lon: float | None = None,
    ) -> None:
        self.cp = cp
        self.lat = lat
        self.lon = lon

    def geocodificar(
        self,
        *,
        direccion: str | None,
        municipio: str,
        provincia: str,
        latitud: float | None = None,
        longitud: float | None = None,
    ) -> DatosGeo:
        return DatosGeo(codigo_postal=self.cp, latitud=self.lat, longitud=self.lon)


def test_extractor_cv_muestra_20() -> None:
    extractor = ExtractorCV(cliente=cliente_cv(MUESTRA_CSV), usar_scraper=False)
    res = extractor.extraer()

    assert res.fuente == Fuente.CV
    assert len(res.entidades) == 20
    assert len(res.errores) == 0

    primera = res.entidades[0]
    assert primera.ambito == Ambito.MAYORES
    assert primera.codigo_provincia == "46"
    assert primera.nombre_provincia == "València/Valencia"
    assert primera.nombre_localidad == "Torrent"
    assert primera.longitud is not None and -1.7 <= primera.longitud <= 0.8
    assert primera.latitud is not None and 37.7 <= primera.latitud <= 41.0
    assert primera.contacto == "Tel: 961563155 | Email: residenciabconsejo@gmail.com"

    caritas = res.entidades[14]
    assert caritas.ambito == Ambito.INCLUSION_SOCIAL
    assert caritas.contacto == "Email: acsocial@caritas-sc.org"

    aldaia = res.entidades[15]
    assert aldaia.contacto == "Tel: 961500557"


def test_extractor_cv_con_scraper_asigna_cp_valido() -> None:
    extractor = ExtractorCV(
        cliente=cliente_cv(MUESTRA_CSV),
        scraper=ScraperMock(cp="46900"),
    )
    res = extractor.extraer()

    entidades_valencia = [e for e in res.entidades if e.codigo_provincia == "46"]

    assert entidades_valencia
    assert all(e.codigo_postal == "46900" for e in entidades_valencia)
    # El 46900 no es válido fuera de Valencia: sin código postal no se cargan.
    assert len(entidades_valencia) == len(res.entidades)
    assert len(res.errores) == 20 - len(res.entidades)
    assert {(e.campo, e.tipo) for e in res.errores} == {("codigo_postal", TipoError.NULO)}


def test_extractor_cv_archivo_completo_detecta_duplicados_y_ambitos() -> None:
    extractor = ExtractorCV(cliente=cliente_cv(COMPLETO_CSV), usar_scraper=False)
    res = extractor.extraer()

    ambitos_obtenidos = {e.ambito for e in res.entidades}
    assert Ambito.EMPLEO_E_INSERCION_LABORAL in ambitos_obtenidos
    assert Ambito.CULTURA_Y_DESARROLLO_COMUNITARIO in ambitos_obtenidos
    assert Ambito.INCLUSION_SOCIAL in ambitos_obtenidos

    duplicados = [err for err in res.errores if err.tipo == TipoError.DUPLICADO]
    assert len(duplicados) >= 1


def test_extractor_cv_reparaciones_y_errores(tmp_path: Path) -> None:
    csv_eval = tmp_path / "eval_cv.csv"
    lineas = [
        (
            "WKT,id,tipo_centro,nombre,domici,cod_ine_mun,provincia,municipio,"
            "sector,clasificacion,email,telefono,x_25830,y_25830"
        ),
        (
            "POINT (717780 4247138),1,CLUBS DE CONVIVENCIA,Club Alacant,C/ Mayor 1,"
            "3014,,Alacant,,POBLACIÓN EN GENERAL,INFO@ALACANT. ES,96 528 76 78,malo,4247138"
        ),
        (
            "POINT (726984 4373714),2,RESIDENCIAS,Residencia Valencia,C/ Colon 2,"
            "46250,València/Valencia,València,PERSONAS MAYORES,PERSONAS MAYORES,"
            'zero@gva.es,0,"4373714,5","726984,2"'
        ),
        (
            "POINT (726984 4373714),2,RESIDENCIAS,Otra,C/ Colon 3,46250,"
            "València/Valencia,València,PERSONAS MAYORES,PERSONAS MAYORES,"
            "zero@gva.es,0,726984,4373714"
        ),
        (
            "POINT (726984 4373714),3,RESIDENCIAS,   ,C/ Colon 3,46250,"
            "València/Valencia,València,PERSONAS MAYORES,PERSONAS MAYORES,"
            "zero@gva.es,0,726984,4373714"
        ),
        (
            "POINT (726984 4373714),4,RESIDENCIAS,Centro Conflicto,C/ Colon 4,"
            "46250,Alacant/Alicante,València,PERSONAS MAYORES,PERSONAS MAYORES,"
            "zero@gva.es,0,726984,4373714"
        ),
        (
            "POINT (100000 100000),5,RESIDENCIAS,Centro Lejano,C/ Colon 5,"
            "46250,València/Valencia,València,PERSONAS MAYORES,PERSONAS MAYORES,"
            "zero@gva.es,0,100000,100000"
        ),
        (
            ",6,RESIDENCIAS,Centro Sin Coords,C/ Colon 6,46250,"
            "València/Valencia,València,PERSONAS MAYORES,PERSONAS MAYORES,"
            "zero@gva.es,0,abc,def"
        ),
    ]
    csv_eval.write_text("\n".join(lineas) + "\n", encoding="utf-8")

    res = ExtractorCV(cliente=cliente_cv(csv_eval), usar_scraper=False).extraer()

    assert len(res.entidades) == 3
    # La provincia equivocada se corrige porque el municipio coincide con el código INE.
    assert res.entidades[2].nombre == "Centro Conflicto"
    assert res.entidades[2].codigo_provincia == "46"
    assert res.entidades[2].nombre_provincia == "València/Valencia"
    assert res.entidades[0].ambito == Ambito.CULTURA_Y_DESARROLLO_COMUNITARIO
    assert res.entidades[0].codigo_provincia == "03"
    assert res.entidades[0].nombre_provincia == "Alacant/Alicante"
    assert res.entidades[0].contacto == "Tel: 965287678 | Email: info@alacant.es"

    tipos_error = {e.fila: e.tipo for e in res.errores}
    assert tipos_error[4] == TipoError.DUPLICADO
    assert tipos_error[5] == TipoError.NULO
    assert 6 not in tipos_error
    assert tipos_error[7] == TipoError.FUERA_DE_RANGO
    assert tipos_error[8] == TipoError.FORMATO

    campos_esperados = {
        "sector",
        "cod_ine_mun",
        "provincia",
        "coordenadas",
        "email",
        "telefono",
    }
    campos_reparados = {r.campo for r in res.reparaciones}
    assert campos_esperados <= campos_reparados


def test_extractor_cv_unifica_el_municipio_por_codigo_ine(tmp_path: Path) -> None:
    def fila(id_: int, cod_ine: str, municipio: str) -> str:
        return (
            f"POINT (752000 4430000),{id_},RESIDENCIAS,Centro {id_},C/ Mayor {id_},{cod_ine},"
            f"Castelló/Castellón,{municipio},PERSONAS MAYORES,PERSONAS MAYORES,"
            "zero@gva.es,0,752000,4430000"
        )

    csv_eval = tmp_path / "municipios.csv"
    lineas = [
        "WKT,id,tipo_centro,nombre,domici,cod_ine_mun,provincia,municipio,"
        "sector,clasificacion,email,telefono,x_25830,y_25830",
        fila(1, "12040", "Castelló de la Plana"),
        fila(2, "12040", "Castellón de la Plana"),
        fila(3, "12999", "Pueblo Nuevo"),
        fila(4, "12040", ""),
        fila(5, "12999", ""),
        fila(6, "", ""),
        fila(7, "03065", "Elche"),
        fila(8, "03065", "Vinaròs"),
        fila(9, "03065", ""),
    ]
    csv_eval.write_text("\n".join(lineas) + "\n", encoding="utf-8")

    res = ExtractorCV(cliente=cliente_cv(csv_eval), usar_scraper=False).extraer()

    # Un código que no está en el catálogo conserva su nombre. El municipio vacío se
    # recupera del código y solo se rechaza si el código tampoco sirve.
    assert [e.nombre_localidad for e in res.entidades] == [
        "Castelló de la Plana",
        "Castelló de la Plana",
        "Pueblo Nuevo",
        "Castelló de la Plana",
        "Elx/Elche",
    ]
    assert res.entidades[-1].codigo_provincia == "03"
    # Con la provincia incoherente, el código INE solo vale si el municipio lo confirma.
    assert [(e.fila, e.campo, e.tipo) for e in res.errores] == [
        (6, "municipio", TipoError.NULO),
        (7, "municipio", TipoError.NULO),
        (9, "provincia", TipoError.SEMANTICO),
        (10, "provincia", TipoError.SEMANTICO),
    ]
    unificados = [
        (r.fila, r.valor_antes, r.valor_despues) for r in res.reparaciones if r.campo == "municipio"
    ]
    assert unificados == [
        (3, "Castellón de la Plana", "Castelló de la Plana"),
        (5, None, "Castelló de la Plana"),
        (8, "Elche", "Elx/Elche"),
    ]


def test_extractor_cv_informa_archivo_inexistente(tmp_path: Path) -> None:
    res = ExtractorCV(cliente=cliente_cv(tmp_path / "no_existe.csv"), usar_scraper=False).extraer()

    assert res.entidades == []
    assert [(e.fila, e.campo, e.tipo) for e in res.errores] == [
        (None, "archivo", TipoError.FORMATO)
    ]
