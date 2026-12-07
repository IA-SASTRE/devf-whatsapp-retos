"""Memoria de conversación y locks por número de teléfono.

Memoria: en memoria (dict), recortada a los últimos 6 mensajes por
teléfono. Es la memoria del reto: Llama Stack la persistiría en
producción; aquí es local y explícita para poder probarla sin servicios.
Lock: un threading.Lock por teléfono para que dos mensajes del mismo
número no se procesen a la vez (orden de llegada garantizado por número).
"""
from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Iterator

MAX_MENSAJES = 6


class ConversationMemory:
    """Historial corto por teléfono, recortado a los últimos 6 mensajes."""

    def __init__(self, max_mensajes: int = MAX_MENSAJES) -> None:
        self.max_mensajes = max_mensajes
        self._historial: dict[str, list[dict[str, str]]] = {}
        self._lock = threading.Lock()

    def agregar(self, telefono: str, rol: str, contenido: str) -> None:
        with self._lock:
            lista = self._historial.setdefault(telefono, [])
            lista.append({"role": rol, "content": contenido})
            # Recorte: solo los últimos N mensajes.
            del lista[: max(0, len(lista) - self.max_mensajes)]

    def obtener(self, telefono: str) -> list[dict[str, str]]:
        with self._lock:
            return list(self._historial.get(telefono, []))

    def limpiar(self, telefono: str) -> None:
        with self._lock:
            self._historial.pop(telefono, None)


class LockManager:
    """Un lock por teléfono; el mismo número siempre usa el mismo lock."""

    def __init__(self) -> None:
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()

    def lock_para(self, telefono: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(telefono, threading.Lock())

    @contextmanager
    def adquirir(self, telefono: str) -> Iterator[None]:
        lock = self.lock_para(telefono)
        lock.acquire()
        try:
            yield
        finally:
            lock.release()
