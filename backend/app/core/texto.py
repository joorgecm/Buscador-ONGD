"""Comparación de textos sin que influyan las tildes, las mayúsculas ni los espacios."""

import re
import unicodedata


def quitar_tildes(texto: str) -> str:
    """Quita tildes, diéresis y demás marcas: 'Castelló' -> 'Castello'."""
    # NFD separa cada letra de su tilde; las tildes sueltas son de la categoría 'Mn'.
    separado = unicodedata.normalize("NFD", texto)
    return "".join(c for c in separado if unicodedata.category(c) != "Mn")


def en_mayusculas(texto: str) -> str:
    """Mayúsculas sin tildes y con espacios simples: ' Inserción  social' -> 'INSERCION SOCIAL'."""
    return " ".join(quitar_tildes(texto).upper().split())


def clave_texto(texto: str | None) -> str:
    """Solo letras y cifras en minúscula: "L'Hospitalet" y 'l hospitalet' dan 'lhospitalet'."""
    return re.sub(r"[^a-z0-9]", "", quitar_tildes((texto or "").casefold()))


def mismo_municipio(nombre: str | None, otro: str | None) -> bool:
    """Indica si dos nombres son del mismo municipio.

    Pueden ser bilingües: 'Elche' coincide con 'Elx/Elche'.
    """
    claves_nombre = {clave_texto(parte) for parte in (nombre or "").split("/")} - {""}
    claves_otro = {clave_texto(parte) for parte in (otro or "").split("/")} - {""}
    return bool(claves_nombre & claves_otro)
