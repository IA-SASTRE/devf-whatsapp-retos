"""Agente conversacional de la Veterinaria Huellitas.

Challenge 2 — DEV.F · Automatización Inteligente con WhatsApp
Módulo 2: Diseño de agentes conversacionales.

Flujo de ``procesar_mensaje(telefono, texto, wamid=None)``:

1. Dedupe: si el ``wamid`` ya se procesó, se devuelve la respuesta
   guardada sin volver a procesar (WhatsApp puede reenviar el mismo mensaje).
2. Lock por teléfono: dos mensajes del mismo usuario nunca se procesan en
   paralelo.
3. Reglas fijas SIN pasar por Llama (en orden): urgencia médica,
   escalamiento a una persona, saludo. Las respuestas de reglas también se
   guardan en memoria.
4. LLM con memoria: se añade el mensaje del usuario al historial y se
   genera la respuesta con el historial completo (máx. 6 mensajes).
5. Errores: CUALQUIER excepción (Llama Stack, Ollama o WhatsApp) se registra
   en ``errores_procesamiento`` (lista de dicts con ``telefono``, ``causa``,
   ``detalle`` y ``timestamp``) y se devuelve el mensaje genérico, para que
   el bot nunca se quede mudo.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Dict, List, Optional

from llm_client import LLM, LLMError, LlamaStackClient, SimulatedLLM
from memoria import ConversationMemory, LockManager
from reglas import (
    MENSAJE_ERROR_GENERICO,
    MENSAJE_ESCALAMIENTO,
    MENSAJE_SALUDO,
    MENSAJE_URGENCIA,
    detectar_escalamiento,
    detectar_saludo,
    detectar_urgencia_medica,
)

# Registro de errores de procesamiento (inspeccionable desde fuera).
# Cada entrada: {"telefono", "causa", "detalle", "timestamp"}.
# Causa: "llama_stack" | "ollama" | "whatsapp" | "interna".
errores_procesamiento: List[Dict[str, str]] = []

SYSTEM_PROMPT = (
    "Eres el asistente virtual de la Veterinaria Huellitas, una clínica "
    "veterinaria en México. Respondes en español, con tono amable y claro. "
    "Ayudas a agendar citas, resolver dudas sobre vacunas, desparasitación "
    "y cuidados de mascotas. Si el usuario describe una urgencia médica, "
    "indícale que acuda de inmediato a la clínica. Nunca inventes precios "
    "ni horarios distintos a los de la clínica."
)


def _registrar_error(telefono: str, causa: str, detalle: str) -> None:
    errores_procesamiento.append({
        "telefono": telefono,
        "causa": causa,
        "detalle": detalle,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })


def crear_llm() -> LLM:
    """Fabrica el LLM según el entorno.

    Si hay ``OLLAMA_URL`` o ``LLAMA_STACK_URL``, usa ``LlamaStackClient``;
    si no, usa ``SimulatedLLM`` (documentado como simulado).
    """
    if os.getenv("OLLAMA_URL") or os.getenv("LLAMA_STACK_URL"):
        return LlamaStackClient()
    return SimulatedLLM()


class AgenteVeterinaria:
    """Agente con memoria, locks por teléfono y dedupe por wamid."""

    def __init__(
        self,
        llm: Optional[LLM] = None,
        memoria: Optional[ConversationMemory] = None,
        locks: Optional[LockManager] = None,
    ) -> None:
        self.llm = llm if llm is not None else crear_llm()
        self.memoria = memoria if memoria is not None else ConversationMemory()
        self.locks = locks if locks is not None else LockManager()
        # wamid -> respuesta ya entregada (dedupe de reenvíos de WhatsApp).
        self._respuestas_por_wamid: Dict[str, str] = {}

    # ------------------------------------------------------------------
    def procesar_mensaje(
        self, telefono: str, texto: str, wamid: Optional[str] = None
    ) -> str:
        """Procesa un mensaje entrante y devuelve la respuesta a enviar."""
        if wamid and wamid in self._respuestas_por_wamid:
            return self._respuestas_por_wamid[wamid]

        with self.locks.lock(telefono):
            try:
                respuesta = self._procesar(telefono, texto)
            except LLMError as exc:
                causa = ("ollama" if "ollama" in str(exc).lower()
                         else "llama_stack")
                _registrar_error(telefono, causa, str(exc))
                respuesta = MENSAJE_ERROR_GENERICO
            except Exception as exc:  # noqa: BLE001 - el bot nunca se queda mudo
                _registrar_error(telefono, "interna", f"{type(exc).__name__}: {exc}")
                respuesta = MENSAJE_ERROR_GENERICO

        if wamid:
            self._respuestas_por_wamid[wamid] = respuesta
        return respuesta

    # ------------------------------------------------------------------
    def _procesar(self, telefono: str, texto: str) -> str:
        usuario_ya_guardado = False
        # 1) Reglas fijas, SIN pasar por Llama (urgencia > escalamiento > saludo).
        if detectar_urgencia_medica(texto):
            respuesta = MENSAJE_URGENCIA
        elif detectar_escalamiento(texto):
            respuesta = MENSAJE_ESCALAMIENTO
        elif detectar_saludo(texto):
            respuesta = MENSAJE_SALUDO
        else:
            # 2) LLM con memoria (historial de máx. 6 mensajes).
            self.memoria.add(telefono, "user", texto)
            mensajes = ([{"role": "system", "content": SYSTEM_PROMPT}]
                        + self.memoria.get(telefono))
            respuesta = self.llm.generar(mensajes)
            usuario_ya_guardado = True

        # Guardar el intercambio en memoria (también las respuestas de reglas).
        if not usuario_ya_guardado:
            self.memoria.add(telefono, "user", texto)
        self.memoria.add(telefono, "assistant", respuesta)
        return respuesta


# Instancia por defecto, usada por webhook.py.
agente = AgenteVeterinaria()
