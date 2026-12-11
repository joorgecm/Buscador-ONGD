"""Cancelación cooperativa de una carga en curso desde otra petición."""

import threading
from typing import Protocol


class CargaCancelada(Exception):
    """Se lanza dentro de la carga cuando alguien ha pedido cancelarla."""


class Abortable(Protocol):
    def abortar(self) -> None: ...


class ControlCancelacion:
    """Señal compartida entre la carga y la petición que la cancela.

    Además de marcar la cancelación, aborta los recursos registrados (mata el Chrome de
    Selenium) para que las esperas en curso terminen al momento en vez de agotar su timeout.
    """

    def __init__(self) -> None:
        self._evento = threading.Event()
        self._abortables: list[Abortable] = []
        self._lock = threading.Lock()

    @property
    def cancelada(self) -> bool:
        return self._evento.is_set()

    def reiniciar(self) -> None:
        with self._lock:
            self._evento.clear()
            self._abortables.clear()

    def registrar(self, recurso: Abortable) -> None:
        with self._lock:
            self._abortables.append(recurso)
            ya_cancelada = self._evento.is_set()
        if ya_cancelada:
            recurso.abortar()

    def cancelar(self) -> None:
        with self._lock:
            self._evento.set()
            recursos = list(self._abortables)
        for recurso in recursos:
            try:
                recurso.abortar()
            except Exception:
                pass

    def comprobar(self) -> None:
        if self._evento.is_set():
            raise CargaCancelada

    def esperar(self, segundos: float) -> None:
        """Como `time.sleep`, pero se despierta en cuanto se cancela."""
        self._evento.wait(segundos)
