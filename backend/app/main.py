from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.busqueda import router as router_busqueda
from app.api.carga import router as router_carga
from app.core.config import settings

app = FastAPI(
    title="API de carga y búsqueda - Buscador de ONGD",
    version=settings.VERSION,
    description=(
        "API de carga del almacén de datos. Obtiene los datos de las APIs de los wrappers "
        "(CV, CAT y CAN), los limpia y geocodifica, y los guarda en PostgreSQL. "
        "La búsqueda ofrece una consulta con filtros y un listado completo para el mapa."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router_carga)
app.include_router(router_busqueda)


@app.get("/health", tags=["Sistema"])
def health_check() -> dict[str, str]:
    """Comprueba que la API está levantada y respondiendo."""
    return {
        "status": "ok",
        "service": "API de carga",
        "version": settings.VERSION,
    }
