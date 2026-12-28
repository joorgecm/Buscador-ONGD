from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
_DATOS_DEMO = BACKEND_DIR / "data" / "demo_entrega2"


class Settings(BaseSettings):
    """Configuración global de la aplicación cargada desde variables de entorno o .env."""

    PROJECT_NAME: str = "Buscador de ONGD - API (IEI)"
    VERSION: str = "0.1.0"

    # Base de datos PostgreSQL (SQLAlchemy 2.0 + psycopg v3)
    DATABASE_URL: str = "postgresql+psycopg://postgres:postgres@localhost:5432/buscador_ongd"
    DB_CONNECT_TIMEOUT: int = 5  # segundos

    # Rutas a las fuentes de datos originales (por defecto las de la demo final)
    CV_CSV_PATH: Path = _DATOS_DEMO / "entidades_CV.csv"
    CAT_XML_PATH: Path = _DATOS_DEMO / "Entitats_ONGD_pretty.xml"
    MUNICIPIOS_CAT_PATH: Path = BACKEND_DIR / "data" / "municipios_cat.csv"
    MUNICIPIOS_CV_PATH: Path = BACKEND_DIR / "data" / "municipios_cv.csv"
    MUNICIPIOS_CAN_PATH: Path = BACKEND_DIR / "data" / "municipios_can.csv"
    CAN_JSON_PATH: Path = _DATOS_DEMO / "datos-abiertos-csv-segundo-trimestre26 (2).json"

    # URLs base de las APIs de los wrappers (cada fuente es una API independiente)
    WRAPPER_CV_URL: str = "http://127.0.0.1:8001"
    WRAPPER_CAT_URL: str = "http://127.0.0.1:8002"
    WRAPPER_CAN_URL: str = "http://127.0.0.1:8003"
    WRAPPER_TIMEOUT: float = 60.0

    # Scraper de geocodificación
    USAR_SELENIUM: bool = True
    SELENIUM_HEADLESS: bool = True

    # LLM (Groq) para clasificar el ámbito de las entidades de Catalunya
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "openai/gpt-oss-20b"
    GROQ_TAMANO_LOTE: int = 20

    # Orígenes permitidos para CORS (por si front-end y back-end se sirven por separado)
    CORS_ORIGINS: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
