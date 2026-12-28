"""Tipos comunes a los tres extractores: la entidad del modelo global y el informe de carga."""

import enum

from pydantic import BaseModel, Field

from app.models.ambito import Ambito


class Fuente(enum.Enum):
    CV = "CV"
    CAT = "CAT"
    CAN = "CAN"


class TipoError(enum.Enum):
    FORMATO = "formato"
    NULO = "nulo"
    FUERA_DE_RANGO = "fuera_de_rango"
    DUPLICADO = "duplicado"
    SEMANTICO = "semantico"


class EntidadExtraida(BaseModel):
    """Entidad ya limpia y convertida al modelo global, lista para guardarse en el almacén."""

    nombre: str
    ambito: Ambito
    direccion: str | None = None
    codigo_postal: str | None = None
    longitud: float | None = None
    latitud: float | None = None
    descripcion: str | None = None
    contacto: str | None = None
    url: str | None = None
    nombre_localidad: str
    codigo_provincia: str
    nombre_provincia: str


class ErrorExtraccion(BaseModel):
    """Problema detectado en un dato de una fuente."""

    fuente: Fuente = Field(description="Fuente en la que se ha detectado.")
    fila: int | None = Field(description="Registro afectado; nulo si afecta a la fuente entera.")
    campo: str = Field(description="Campo afectado.")
    tipo: TipoError = Field(description="Categoría del error.")
    motivo: str = Field(description="Explicación del error.")


class Reparacion(BaseModel):
    """Corrección aplicada automáticamente a un dato antes de cargarlo."""

    fuente: Fuente = Field(description="Fuente del dato corregido.")
    fila: int | None = Field(
        description="Registro afectado; nulo si no corresponde a uno concreto."
    )
    campo: str = Field(description="Campo corregido.")
    valor_antes: str | None = Field(description="Valor original.")
    valor_despues: str | None = Field(description="Valor tras la corrección.")
    regla: str = Field(description="Regla de limpieza aplicada.")


class ResultadoExtraccion(BaseModel):
    """Lo que devuelve un extractor: las entidades y el informe de errores y reparaciones."""

    fuente: Fuente
    entidades: list[EntidadExtraida] = Field(default_factory=list)
    errores: list[ErrorExtraccion] = Field(default_factory=list)
    reparaciones: list[Reparacion] = Field(default_factory=list)

    def error(self, fila: int | None, campo: str, tipo: TipoError, motivo: str) -> None:
        """Anota un problema en el informe."""
        self.errores.append(
            ErrorExtraccion(fuente=self.fuente, fila=fila, campo=campo, tipo=tipo, motivo=motivo)
        )

    def reparacion(
        self,
        fila: int | None,
        campo: str,
        valor_antes: str | None,
        valor_despues: str | None,
        regla: str,
    ) -> None:
        """Anota en el informe un dato corregido y la regla aplicada."""
        self.reparaciones.append(
            Reparacion(
                fuente=self.fuente,
                fila=fila,
                campo=campo,
                valor_antes=valor_antes,
                valor_despues=valor_despues,
                regla=regla,
            )
        )
