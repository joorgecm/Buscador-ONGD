"""Esquemas Pydantic para la carga al almacén PostgreSQL y el informe de demo."""

from pydantic import BaseModel, Field, model_validator

from app.extractors.common import ErrorExtraccion, Fuente, Reparacion


class ResumenFuenteCarga(BaseModel):
    """Resultado de ejecutar y cargar una fuente en el almacén."""

    fuente: Fuente = Field(description="Fuente cargada.")
    extraidas: int = Field(default=0, description="Entidades válidas obtenidas de la fuente.")
    insertadas: int = Field(default=0, description="Entidades nuevas guardadas en el almacén.")
    omitidas_duplicado_bd: int = Field(
        default=0, description="Entidades no insertadas por estar ya en el almacén."
    )
    errores_total: int = Field(default=0, description="Número de errores detectados.")
    errores_por_tipo: dict[str, int] = Field(
        default_factory=dict, description="Número de errores de cada tipo."
    )
    reparaciones_total: int = Field(default=0, description="Número de correcciones aplicadas.")
    errores: list[ErrorExtraccion] = Field(
        default_factory=list, description="Detalle de los errores."
    )
    reparaciones: list[Reparacion] = Field(
        default_factory=list, description="Detalle de las correcciones."
    )


class ProvinciaVista(BaseModel):
    """Representación de una provincia almacenada en PostgreSQL."""

    codigo: str
    nombre: str


class LocalidadVista(BaseModel):
    """Representación de una localidad almacenada en PostgreSQL."""

    codigo: int
    nombre: str
    codigo_provincia: str


class EntidadVista(BaseModel):
    """Representación de una entidad almacenada en PostgreSQL."""

    cod_entidad: int = Field(description="Identificador de la entidad en el almacén.")
    nombre: str = Field(description="Nombre de la entidad.")
    ambito: str = Field(description="Ámbito de actuación, como `MAYORES` o `INCLUSION_SOCIAL`.")
    direccion: str | None = Field(description="Dirección postal; nula si no se conoce.")
    codigo_postal: str | None = Field(
        description="Código postal de cinco cifras; nulo si no se conoce."
    )
    longitud: float | None = Field(
        description="Longitud en grados WGS84 (EPSG:4326); nula si no hay coordenadas."
    )
    latitud: float | None = Field(
        description="Latitud en grados WGS84 (EPSG:4326); nula si no hay coordenadas."
    )
    contacto: str | None = Field(description="Datos de contacto; nulo si no constan.")
    url: str | None = Field(description="Página web; nula si no consta.")
    localidad: str = Field(description="Nombre de la localidad.")
    codigo_provincia: str = Field(description="Código de la provincia, de dos cifras.")
    provincia: str = Field(description="Nombre de la provincia.")


class EstadoAlmacen(BaseModel):
    """Fotografía del contenido actual del almacén PostgreSQL."""

    total_provincias: int = 0
    total_localidades: int = 0
    total_entidades: int = 0
    entidades_por_ambito: dict[str, int] = Field(default_factory=dict)
    provincias: list[ProvinciaVista] = Field(default_factory=list)
    localidades: list[LocalidadVista] = Field(default_factory=list)
    entidades: list[EntidadVista] = Field(default_factory=list)


class InformeCarga(BaseModel):
    """Informe completo de una ejecución de carga en el almacén."""

    estado_inicial: EstadoAlmacen
    resumenes: list[ResumenFuenteCarga] = Field(default_factory=list)
    estado_final: EstadoAlmacen

    def a_markdown(self) -> str:
        """Genera un informe legible en formato Markdown."""
        lineas: list[str] = [
            "# Informe de Carga al Almacén PostgreSQL (ONGD)",
            "",
            "## 1. Estado de la Base de Datos",
            (
                f"- **Inicial**: {self.estado_inicial.total_provincias} provincias, "
                f"{self.estado_inicial.total_localidades} localidades, "
                f"{self.estado_inicial.total_entidades} entidades"
            ),
            (
                f"- **Final**: {self.estado_final.total_provincias} provincias, "
                f"{self.estado_final.total_localidades} localidades, "
                f"{self.estado_final.total_entidades} entidades"
            ),
            "",
        ]

        if self.resumenes:
            lineas.extend(
                [
                    "## 2. Resumen por Fuente",
                    "| Fuente | Válidas extraídas | Insertadas BD | Omitidas dup. BD | "
                    "Errores | Reparaciones |",
                    "| :--- | ---: | ---: | ---: | ---: | ---: |",
                ]
            )
            for res in self.resumenes:
                lineas.append(
                    f"| `{res.fuente.value}` | {res.extraidas} | {res.insertadas} | "
                    f"{res.omitidas_duplicado_bd} | {res.errores_total} | "
                    f"{res.reparaciones_total} |"
                )
            lineas.append("")

            for res in self.resumenes:
                lineas.append(f"### Detalle `{res.fuente.value}`")
                if res.errores_por_tipo:
                    desglose = ", ".join(
                        f"`{tipo}`: {cnt}" for tipo, cnt in sorted(res.errores_por_tipo.items())
                    )
                    lineas.append(f"- **Errores por tipo**: {desglose}")
                if res.errores:
                    lineas.append("- **Errores detectados**:")
                    for err in res.errores:
                        fila_txt = f"fila {err.fila}" if err.fila is not None else "archivo"
                        lineas.append(
                            f"  - [{fila_txt}] `{err.campo}` (`{err.tipo.value}`): {err.motivo}"
                        )
                else:
                    lineas.append("- **Errores detectados**: ninguno.")

                if res.reparaciones:
                    lineas.append(f"- **Reparaciones aplicadas ({len(res.reparaciones)})**:")
                    for rep in res.reparaciones:
                        fila_txt = f"fila {rep.fila}" if rep.fila is not None else "archivo"
                        lineas.append(
                            f"  - [{fila_txt}] `{rep.campo}`: "
                            f"`{rep.valor_antes}` -> `{rep.valor_despues}` ({rep.regla})"
                        )
                else:
                    lineas.append("- **Reparaciones aplicadas**: ninguna.")
                lineas.append("")

        lineas.extend(["## 3. Contenido Almacenado en PostgreSQL"])
        if self.estado_final.entidades_por_ambito:
            lineas.append("### Distribución por ámbito")
            for ambito, total in sorted(self.estado_final.entidades_por_ambito.items()):
                lineas.append(f"- `{ambito}`: {total}")
            lineas.append("")

        if self.estado_final.entidades:
            lineas.extend(
                [
                    "### Entidades en `entidad`",
                    "| ID | Nombre | Ámbito | Localidad (Prov) | CP | Coordenadas |",
                    "| ---: | :--- | :--- | :--- | :--- | :--- |",
                ]
            )
            for ent in self.estado_final.entidades:
                coords = (
                    f"{ent.latitud:.6f}, {ent.longitud:.6f}"
                    if ent.latitud is not None and ent.longitud is not None
                    else "-"
                )
                cp = ent.codigo_postal or "-"
                lineas.append(
                    f"| {ent.cod_entidad} | {ent.nombre} | `{ent.ambito}` | "
                    f"{ent.localidad} ({ent.codigo_provincia}) | {cp} | {coords} |"
                )
        else:
            lineas.append("_No hay entidades almacenadas en la base de datos._")

        return "\n".join(lineas) + "\n"


class TotalesAlmacen(BaseModel):
    """Número de filas de cada tabla del almacén."""

    provincias: int = Field(description="Filas en la tabla `provincia`.")
    localidades: int = Field(description="Filas en la tabla `localidad`.")
    entidades: int = Field(description="Filas en la tabla `entidad`.")


class SolicitudCarga(BaseModel):
    """Fuentes que se quieren cargar en el almacén."""

    cv: bool = Field(default=False, description="Cargar la Comunitat Valenciana.")
    cat: bool = Field(default=False, description="Cargar Catalunya.")
    can: bool = Field(default=False, description="Cargar Canarias.")
    ver_navegador: bool = Field(
        default=False,
        description=(
            "Abrir Chrome visible para ver el scraper Selenium en directo (más lento)."
        ),
    )

    @model_validator(mode="after")
    def _al_menos_una_fuente(self) -> "SolicitudCarga":
        if not (self.cv or self.cat or self.can):
            raise ValueError("Hay que seleccionar al menos una fuente (cv, cat o can).")
        return self


class RespuestaCarga(BaseModel):
    """Resultado de una carga: informe por fuente y totales del almacén antes y después."""

    resumenes: list[ResumenFuenteCarga] = Field(
        description="Un informe por fuente cargada, en el orden CV, CAT, CAN."
    )
    almacen_antes: TotalesAlmacen = Field(description="Totales del almacén antes de la carga.")
    almacen_despues: TotalesAlmacen = Field(description="Totales del almacén después de la carga.")


class RespuestaCancelacion(BaseModel):
    """Resultado de pedir que se cancele la carga en curso."""

    cancelada: bool = Field(description="Si había una carga en curso y se ha pedido pararla.")
    detenida: bool = Field(
        description="Si el servidor ya ha liberado la carga y se puede lanzar otra."
    )
    mensaje: str = Field(description="Explicación para mostrar al usuario.")


class RespuestaBorrado(BaseModel):
    """Resultado de vaciar el almacén."""

    mensaje: str = Field(description="Confirmación del borrado.")
    almacen: TotalesAlmacen = Field(description="Totales del almacén tras el borrado.")
