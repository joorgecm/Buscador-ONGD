"""Limpieza de teléfonos y correos, común a las fuentes que los traen con el mismo formato."""

import re

from app.extractors.common import ResultadoExtraccion

# Los teléfonos españoles tienen nueve cifras y empiezan por 6, 7, 8 o 9.
_TELEFONO_RE = re.compile(r"[6789]\d{8}")
_SEPARADORES_TELEFONO_RE = re.compile(r"[\s.\-()]")
_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_EMAIL_EN_TEXTO_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

# Correo que la Comunitat Valenciana usa cuando el centro no tiene ninguno.
_EMAIL_SIN_DATO = "zero@gva.es"


def componer_contacto(telefono: str | None, email: str | None = None) -> str | None:
    """Une teléfono y correo en el campo de contacto: 'Tel: 961234567 | Email: a@b.es'."""
    partes: list[str] = []
    if telefono:
        partes.append(f"Tel: {telefono}")
    if email:
        partes.append(f"Email: {email}")
    return " | ".join(partes) or None


def limpiar_telefono(
    fila: int, telefono: str | None, resultado: ResultadoExtraccion
) -> str | None:
    """Deja solo teléfonos válidos, unidos con ' / ' si hay varios, y anota lo que cambia."""
    limpio = (telefono or "").strip()
    if limpio in ("", "0"):
        return None

    cifras = _SEPARADORES_TELEFONO_RE.sub("", limpio).removeprefix("+34")
    if _TELEFONO_RE.fullmatch(cifras):
        if cifras != limpio:
            resultado.reparacion(
                fila,
                "telefono",
                telefono,
                cifras,
                "Normalización de formato en número de teléfono",
            )
        return cifras

    # Puede haber varios en el mismo campo: '964360002; 964367054'.
    encontrados = _TELEFONO_RE.findall(cifras)
    if encontrados:
        unidos = " / ".join(dict.fromkeys(encontrados))
        resultado.reparacion(
            fila,
            "telefono",
            telefono,
            unidos,
            "Extracción de teléfonos válidos de cadena múltiple",
        )
        return unidos

    resultado.reparacion(
        fila, "telefono", telefono, None, "Descartado teléfono con formato no válido"
    )
    return None


def limpiar_email(fila: int, email: str | None, resultado: ResultadoExtraccion) -> str | None:
    """Deja solo correos válidos, unidos con ' / ' si hay varios, y anota lo que cambia."""
    limpio = (email or "").strip()
    if not limpio or limpio.lower() == _EMAIL_SIN_DATO:
        return None
    if _EMAIL_RE.fullmatch(limpio):
        return limpio.lower()

    sin_espacios = "".join(limpio.split()).lower()
    if _EMAIL_RE.fullmatch(sin_espacios):
        resultado.reparacion(
            fila,
            "email",
            email,
            sin_espacios,
            "Eliminación de espacios internos en dirección de correo",
        )
        return sin_espacios

    encontrados = _EMAIL_EN_TEXTO_RE.findall(limpio)
    if encontrados:
        unidos = " / ".join(dict.fromkeys(correo.lower() for correo in encontrados))
        resultado.reparacion(
            fila,
            "email",
            email,
            unidos,
            "Extracción de correos válidos de cadena con texto adicional",
        )
        return unidos

    resultado.reparacion(fila, "email", email, None, "Descartado email con formato no válido")
    return None
