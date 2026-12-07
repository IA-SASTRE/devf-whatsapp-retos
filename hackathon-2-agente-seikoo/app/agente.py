"""Orquestación del agente Seikoo por WhatsApp.

Flujo de `procesar_mensaje(telefono, texto)`:
1. Lock por teléfono (un número no se procesa dos veces a la vez).
2. Reglas fijas, en orden: urgencia > escalamiento > saludo.
   Responden con mensaje fijo, sin LLM, y se guardan en memoria.
3. Function calling: el LLM (Llama 3.1 8B vía Llama Stack/Ollama, o
   SimulatedLLM en modo local) decide si llama a `consultar_cotizacion`
   o a `buscar_pregunta_frecuente`; el resultado REAL de la herramienta
   se devuelve al LLM y la respuesta final lo incluye.
4. Cualquier excepción -> mensaje genérico (errores_procesamiento),
   nunca se filtra el error interno al cliente.
"""
from __future__ import annotations

import logging
from typing import Any

from .herramientas import ESQUEMAS_HERRAMIENTAS, despachar
from .llm_client import LLMClient, SimulatedLLM, crear_llm_desde_env
from .memoria import ConversationMemory, LockManager
from .reglas import MENSAJE_ERROR_GENERICO, clasificar, mensaje_fijo

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "Eres el asistente de Seikoo Grupo de Consultorías por WhatsApp. "
    "Responde en español, de forma breve, clara y profesional. "
    "Para el estatus de una cotización usa SIEMPRE la herramienta "
    "consultar_cotizacion con el folio COT-SKO-... y nunca inventes "
    "folios, montos ni estatus. Para dudas generales usa "
    "buscar_pregunta_frecuente. Si no sabes algo, dilo y ofrece "
    "conectar con un asesor."
)

MAX_ITERACIONES_HERRAMIENTAS = 2


class AgenteSeikoo:
    def __init__(
        self,
        llm: LLMClient | None = None,
        memoria: ConversationMemory | None = None,
        locks: LockManager | None = None,
    ) -> None:
        self.llm = llm if llm is not None else crear_llm_desde_env()
        self.memoria = memoria if memoria is not None else ConversationMemory()
        self.locks = locks if locks is not None else LockManager()

    def procesar_mensaje(self, telefono: str, texto: str) -> str:
        """Procesa un mensaje entrante y devuelve la respuesta a enviar."""
        telefono = str(telefono or "").strip()
        texto = str(texto or "").strip()
        if not texto:
            return MENSAJE_ERROR_GENERICO
        with self.locks.adquirir(telefono):
            try:
                return self._procesar_bajo_lock(telefono, texto)
            except Exception:  # noqa: BLE001 - error genérico al cliente
                logger.exception("Error procesando mensaje de %s", telefono)
                return MENSAJE_ERROR_GENERICO

    def _procesar_bajo_lock(self, telefono: str, texto: str) -> str:
        # 1) Reglas fijas (prioridad sobre el LLM).
        tipo_regla = clasificar(texto)
        if tipo_regla is not None:
            respuesta = mensaje_fijo(tipo_regla)
            self.memoria.agregar(telefono, "user", texto)
            self.memoria.agregar(telefono, "assistant", respuesta)
            return respuesta

        # 2) Function calling con memoria (últimos 6 mensajes).
        self.memoria.agregar(telefono, "user", texto)
        mensajes: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            *self.memoria.obtener(telefono),
        ]
        respuesta = self._llamar_llm_con_herramientas(mensajes)
        self.memoria.agregar(telefono, "assistant", respuesta)
        return respuesta

    def _llamar_llm_con_herramientas(
        self, mensajes: list[dict[str, Any]]
    ) -> str:
        for _ in range(MAX_ITERACIONES_HERRAMIENTAS + 1):
            resultado = self.llm.generate(mensajes, ESQUEMAS_HERRAMIENTAS)
            tool_calls = resultado.get("tool_calls") or []
            if not tool_calls:
                return str(resultado.get("content") or MENSAJE_ERROR_GENERICO)
            for llamada in tool_calls:
                nombre = llamada.get("name", "")
                argumentos = llamada.get("arguments") or {}
                salida = despachar(nombre, argumentos)
                mensajes.append({
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [llamada],
                })
                mensajes.append({
                    "role": "tool",
                    "name": nombre,
                    "content": _a_json(salida),
                })
        return MENSAJE_ERROR_GENERICO


def _a_json(valor: Any) -> str:
    import json

    return json.dumps(valor, ensure_ascii=False)


# Instancia por defecto (modo simulado si no hay URL de LLM en el entorno).
agente = AgenteSeikoo(llm=SimulatedLLM())


def procesar_mensaje(
    telefono: str, texto: str, llm: LLMClient | None = None
) -> str:
    """Atajo: procesa con la instancia por defecto (o con un LLM dado)."""
    if llm is not None:
        return AgenteSeikoo(llm=llm).procesar_mensaje(telefono, texto)
    return agente.procesar_mensaje(telefono, texto)
