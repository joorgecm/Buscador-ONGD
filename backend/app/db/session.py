from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

# Sin límite, con la base de datos apagada la conexión puede quedarse esperando indefinidamente.
_argumentos_conexion = (
    {"connect_timeout": settings.DB_CONNECT_TIMEOUT}
    if settings.DATABASE_URL.startswith("postgresql")
    else {}
)
engine = create_engine(
    settings.DATABASE_URL, pool_pre_ping=True, connect_args=_argumentos_conexion
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Clase base declarativa de SQLAlchemy 2.0 para los modelos del almacén."""

    pass


def get_db() -> Generator[Session, None, None]:
    """Dependencia de FastAPI para obtener una sesión de base de datos."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
