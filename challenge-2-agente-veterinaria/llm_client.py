"""Cliente LLM: interfaz + Llama Stack (Ollama) + fallback simulado.

Challenge 2 — DEV.F · Automatización Inteligente con WhatsApp
Módulo 2: Diseño de agentes conversacionales.

Arquitectura
------------
* ``LLM``: interfaz mínima (``generar(mensajes) -> str``). El agente solo
  depende de esta interfaz, nunca de una implementación concreta.
* ``LlamaStackClient``: implementación real contra Llama Stack / Ollama.
  Lee ``OLLAMA_URL`` o ``LLAMA_STACK_URL`` (variable de entorno) y el modelo
  ``llama3.1:8b``. Si no hay URL configurada o el servidor no responde,
  lanza ``LLMError`` (falla limpio, sin colgarse).
* ``SimulatedLLM``: implementación DETERMINISTA y documentada como
  SIMULADA. No llama a ningún modelo: responde con plantillas según
  palabras clave y recuerda el contexto que recibe en ``mensajes``. Sirve
  para desarrollar y probar sin servidor, y para demostrar el flujo
  completo en el notebook. NUNCA debe presentarse como una respuesta real
  de Llama.

En esta máquina NO hay credenciales reales de Meta/WhatsApp ni un servidor
Ollama/Llama Stack en ejecución: ``LlamaStackClient`` falla limpio si no
hay servidor, y las pruebas y el ejemplo de sesión usan ``SimulatedLLM``.
"""
from __future__ import annotations

import os
import re
from abc import ABC, abstractmethod
from typing import Dict, List, Optional

import httpx

MODELO_POR_DEFECTO = "llama3.1:8b"
TIMEOUT_SEGUNDOS = 30


class LLMError(Exception):
    """Falla del cliente LLM (configuración, red o servidor)."""


class LLM(ABC):
    """Interfaz mínima de un modelo de lenguaje."""

    @abstractmethod
    def generar(self, mensajes: List[Dict[str, str]]) -> str:
        """Genera una respuesta a partir del historial (lista de dicts
        ``{"role": ..., "content": ...}``)."""
        raise NotImplementedError


class LlamaStackClient(LLM):
    """Cliente contra Llama Stack / Ollama (API compatible con Ollama).

    Configuración por variables de entorno:
    * ``OLLAMA_URL`` o ``LLAMA_STACK_URL``: URL base del servidor
      (p. ej. ``http://localhost:11434``). Sin ella, falla limpio.
    * ``LLAMA_MODEL``: modelo a usar (por defecto ``llama3.1:8b``).
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        modelo: Optional[str] = None,
        timeout: float = TIMEOUT_SEGUNDOS,
    ) -> None:
        self.base_url = (base_url or os.getenv("OLLAMA_URL")
                         or os.getenv("LLAMA_STACK_URL") or "").rstrip("/")
        self.modelo = modelo or os.getenv("LLAMA_MODEL", MODELO_POR_DEFECTO)
        self.timeout = timeout
        if not self.base_url:
            raise LLMError(
                "Sin servidor LLM configurado: define OLLAMA_URL o "
                "LLAMA_STACK_URL (p. ej. http://localhost:11434)."
            )

    def generar(self, mensajes: List[Dict[str, str]]) -> str:
        try:
            resp = httpx.post(
                f"{self.base_url}/api/chat",
                json={"model": self.modelo, "messages": mensajes,
                      "stream": False},
                timeout=self.timeout,
            )
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise LLMError(f"No se pudo contactar al servidor LLM en "
                           f"{self.base_url}: {exc}") from exc
        try:
            data = resp.json()
            return data["message"]["content"].strip()
        except (KeyError, TypeError, ValueError) as exc:
            raise LLMError(f"Respuesta inesperada del servidor LLM: {exc}") from exc


class SimulatedLLM(LLM):
    """LLM SIMULADO y determinista — solo para desarrollo, pruebas y demo.

    NO es un modelo real: responde con plantillas según palabras clave del
    último mensaje del usuario y usa el historial recibido para recordar
    datos (p. ej. el nombre y la raza de la mascota). Su salida siempre
    lleva el prefijo ``[SIMULADO]`` para que nunca se confunda con una
    respuesta real de Llama.
    """

    _PREFIJO = "[SIMULADO] "

    def generar(self, mensajes: List[Dict[str, str]]) -> str:
        ultimo = next(
            (m["content"] for m in reversed(mensajes) if m["role"] == "user"),
            "",
        )
        texto = ultimo.lower()
        historial = " ".join(m["content"] for m in mensajes)

        # Recordar nombre/raza de la mascota mencionados antes en el historial.
        nombre = re.search(r"(?:se llama|mi (?:perro|perra|gato|gata) (?:se llama )?)\s*([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)",
                           historial)
        raza = re.search(r"(?:raza|es un|es una)\s+([a-záéíóúñ]+)", historial, re.I)
        nombre_txt = f" {nombre.group(1)}" if nombre else ""
        raza_txt = f" ({raza.group(1)})" if raza and "raza" in historial.lower() else ""

        if any(p in texto for p in ("cita", "agendar", "reservar", "consulta")):
            para = f" para{nombre_txt}" if nombre_txt else ""
            if "mañana" in texto or "manana" in texto:
                return (self._PREFIJO + f"Perfecto, te agendo la cita{para} "
                        "para mañana. ¿Prefieres por la mañana o por la tarde?")
            return (self._PREFIJO + f"Claro, puedo agendarte una cita{para}. "
                    "¿Para qué día y a qué hora te conviene?")
        if "vacuna" in texto:
            return (self._PREFIJO + "Las vacunas se aplican con cita previa. "
                    "¿Quieres que te agende una para la vacunación?")
        if "horario" in texto or "abren" in texto or "cierran" in texto:
            return (self._PREFIJO + "Nuestro horario es de lunes a sábado "
                    "de 9:00 a 19:00.")
        if "precio" in texto or "cuesta" in texto or "costo" in texto:
            return (self._PREFIJO + "El costo de la consulta general es de "
                    "$350 MXN. ¿Te agendo una cita?")
        if nombre_txt or raza_txt:
            return (self._PREFIJO + f"Anotado: tu mascota{nombre_txt}{raza_txt}. "
                    "¿En qué más puedo ayudarte?")
        return (self._PREFIJO + "Gracias por tu mensaje. ¿Podrías contarme "
                "un poco más para ayudarte mejor?")
