"""Memoria de conversación (Llama Stack) y locks por número de teléfono.

Challenge 3 — DEV.F · Automatización Inteligente con WhatsApp
Módulo 2: Diseño de agentes conversacionales.

Diseño copiado del reto 2 (challenge-2-agente-veterinaria/memoria.py),
self-contained: no importa nada de otras carpetas.

* La memoria es por número de teléfono: cada cliente tiene su propio
  historial, independiente del resto.
* El historial se recorta a los últimos 6 mensajes (3 intercambios) para
  mantener acotado el contexto que se envía a Llama Stack / Ollama.
* LockManager da un ``threading.Lock`` por número: dos mensajes del mismo
  usuario nunca se procesan en paralelo (evita respuestas cruzadas y
  condiciones de carrera sobre el historial), pero usuarios distintos sí
  pueden procesarse a la vez.
"""
from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Dict, Iterator, List

# Límite de historial: 6 mensajes = 3 intercambios (usuario + asistente).
MAX_MENSAJES_HISTORIAL = 6


class ConversationMemory:
    """Historial de conversación por número de teléfono.

    Cada mensaje es un dict con ``role`` (``"user"`` o ``"assistant"``) y
    ``content``. Al añadir un mensaje, si el historial supera
    ``MAX_MENSAJES_HISTORIAL`` se conservan solo los últimos 6.
    """

    def __init__(self, max_mensajes: int = MAX_MENSAJES_HISTORIAL) -> None:
        self._max = max_mensajes
        self._historiales: Dict[str, List[Dict[str, str]]] = {}
        self._lock = threading.Lock()

    def add(self, telefono: str, role: str, content: str) -> None:
        """Añade un mensaje al historial del teléfono (con recorte a 6)."""
        with self._lock:
            historial = self._historiales.setdefault(telefono, [])
            historial.append({"role": role, "content": content})
            if len(historial) > self._max:
                self._historiales[telefono] = historial[-self._max :]

    def get(self, telefono: str) -> List[Dict[str, str]]:
        """Devuelve una copia del historial del teléfono (vacío si no existe)."""
        with self._lock:
            return list(self._historiales.get(telefono, []))

    def clear(self, telefono: str) -> None:
        """Borra el historial de un teléfono."""
        with self._lock:
            self._historiales.pop(telefono, None)


class LockManager:
    """Locks por número de teléfono.

    El mismo teléfono devuelve siempre el mismo ``threading.Lock``;
    teléfonos distintos tienen locks distintos, así que sus procesamientos
    no se bloquean entre sí.
    """

    def __init__(self) -> None:
        self._locks: Dict[str, threading.Lock] = {}
        self._guard = threading.Lock()

    def get_lock(self, telefono: str) -> threading.Lock:
        """Devuelve (creándolo si hace falta) el lock de ese teléfono."""
        with self._guard:
            lock = self._locks.get(telefono)
            if lock is None:
                lock = threading.Lock()
                self._locks[telefono] = lock
            return lock

    @contextmanager
    def lock(self, telefono: str) -> Iterator[None]:
        """Context manager: ``with lock_manager.lock(telefono): ...``."""
        with self.get_lock(telefono):
            yield
