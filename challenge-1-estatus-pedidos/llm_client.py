"""Cliente LLM abstraído + generación de respuestas del asistente.

Challenge 1 — Asistente de Estatus de Pedidos
DEV.F · Módulo 2: Automatización Inteligente con WhatsApp
Alumno: Eduardo Sastre Flores — Seikoo Grupo de Consultorías (México)

Diseño (regla clave del reto): el modelo SOLO interpreta la intención
del mensaje y extrae el número de pedido. El estado NUNCA lo genera el
modelo: siempre viene de ``pedidos.get_estado_pedido``. Así el asistente
no puede inventar estados ni números.

Backends:
  1. ``LlamaStackClient``: Llama 3.1 (llama3.1:8b) vía Llama Stack /
     Ollama. Lee ``LLAMA_STACK_URL`` o ``OLLAMA_URL``
     (por defecto http://localhost:11434). Falla limpio (``LLMError``)
     si no hay servidor: en esta máquina NO hay Ollama/Llama Stack en
     vivo, por lo que este cliente no se ejecutó contra un modelo real.
  2. ``SimulatedLLM``: implementación DETERMINISTA y documentada como
     SIMULADA. Detecta la intención por reglas simples (saludo, patrón
     PED-NNNN, palabras de consulta). Solo para demo local y tests;
     no es un modelo real.

Memoria de conversación: un historial por número de teléfono
(``HISTORIAL``), como pide el reto.
"""

from __future__ import annotations

import json
import os
import re
from typing import Protocol

from pedidos import get_estado_pedido

MODEL_DEFAULT = "llama3.1:8b"
SYSTEM_PROMPT = (
    "Eres un clasificador de intenciones para un asistente de estatus de pedidos. "
    "Responde ÚNICAMENTE con un JSON: "
    '{"intencion": "saludo" | "consulta_estado" | "otra", "numero_pedido": "<PED-NNNN o null>"}. '
    "Si el mensaje pide el estado de un pedido, extrae su número (formato PED-NNNN). "
    "Si no hay número, usa null. No inventes números ni estados."
)

# Memoria de conversación por número de teléfono: {telefono: [mensajes]}
HISTORIAL: dict[str, list[dict[str, str]]] = {}

_PATRON_PEDIDO = re.compile(r"PED-\d{4}", re.IGNORECASE)
_PALABRAS_CONSULTA = ("pedido", "estatus", "estado", "donde", "dónde", "llegó", "llega", "rastrear", "seguimiento", "paquete", "envío")
_SALUDOS = ("hola", "buenas", "buenos días", "buenas tardes", "buenas noches", "hey", "qué tal")


class LLMError(Exception):
    """Error al comunicarse con el modelo (sin servidor, timeout, etc.)."""


class LLMClient(Protocol):
    """Interfaz mínima: interpretar un mensaje -> intención + número."""

    def interpretar(self, mensaje: str, historial: list[dict[str, str]] | None = None) -> dict:
        """Devuelve {"intencion": ..., "numero_pedido": ... | None}."""
        ...


class LlamaStackClient:
    """Llama 3.1 vía Llama Stack / Ollama (endpoint /api/chat).

    Lee la URL de ``LLAMA_STACK_URL`` o ``OLLAMA_URL`` y el modelo de
    ``LLAMA_MODEL`` (por defecto ``llama3.1:8b``). No hay credenciales
    hardcodeadas. Si el servidor no responde, lanza ``LLMError`` con un
    mensaje claro en lugar de fallar de forma extraña.
    """

    def __init__(self, base_url: str | None = None, model: str | None = None, timeout: int = 60) -> None:
        self.base_url = (base_url or os.getenv("LLAMA_STACK_URL") or os.getenv("OLLAMA_URL") or "http://localhost:11434").rstrip("/")
        self.model = model or os.getenv("LLAMA_MODEL", MODEL_DEFAULT)
        self.timeout = timeout

    def interpretar(self, mensaje: str, historial: list[dict[str, str]] | None = None) -> dict:
        import urllib.request

        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        if historial:
            messages.extend(historial[-6:])
        messages.append({"role": "user", "content": mensaje})
        payload = json.dumps({
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": 0.0},
        }).encode()
        req = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read())
        except Exception as exc:
            raise LLMError(
                f"No se pudo conectar con Llama Stack/Ollama en {self.base_url}. "
                "¿Está corriendo? Inícialo con 'ollama serve' y descarga el modelo con "
                f"'ollama pull {self.model}'. Detalle: {exc}"
            ) from exc
        contenido = data.get("message", {}).get("content", "")
        try:
            resultado = json.loads(contenido[contenido.index("{"):contenido.rindex("}") + 1])
        except Exception:
            # Si el modelo no devolvió JSON válido, no inventar: sin número.
            return {"intencion": "otra", "numero_pedido": None}
        numero = resultado.get("numero_pedido")
        return {
            "intencion": resultado.get("intencion", "otra"),
            "numero_pedido": (str(numero).strip().upper() if numero else None),
        }


class SimulatedLLM:
    """LLM SIMULADO (determinista, por reglas) — SOLO para demo local y tests.

    No llama a ningún modelo: clasifica por reglas simples. Está
    documentado como simulado en el README y en ejemplo-sesion.md.
    """

    def interpretar(self, mensaje: str, historial: list[dict[str, str]] | None = None) -> dict:
        texto = (mensaje or "").strip()
        bajo = texto.lower()
        match = _PATRON_PEDIDO.search(texto)
        numero = match.group(0).upper() if match else None
        if numero or any(p in bajo for p in _PALABRAS_CONSULTA):
            return {"intencion": "consulta_estado", "numero_pedido": numero}
        if any(s in bajo for s in _SALUDOS):
            return {"intencion": "saludo", "numero_pedido": None}
        return {"intencion": "otra", "numero_pedido": None}


def _es_solo_saludo(mensaje: str) -> bool:
    """True si el mensaje es solo un saludo (mejora 1 del reto)."""
    texto = re.sub(r"[¡!¿?.,\s]+", " ", (mensaje or "").strip().lower()).strip()
    return texto in ("hola", "buenas", "buenos dias", "buenos días", "buenas tardes", "buenas noches", "hey", "que tal", "qué tal")


def generar_respuesta(telefono: str, mensaje: str, llm: LLMClient | None = None) -> str:
    """Genera la respuesta del asistente para un mensaje de WhatsApp.

    Flujo: el LLM solo interpreta intención/número -> el estado se
    consulta SIEMPRE con ``get_estado_pedido`` -> se redacta la respuesta.
    La memoria se guarda por teléfono en ``HISTORIAL``.
    """
    llm = llm or SimulatedLLM()
    telefono = str(telefono or "").strip()
    historial = HISTORIAL.setdefault(telefono, [])
    historial.append({"role": "user", "content": mensaje})

    if _es_solo_saludo(mensaje):
        respuesta = (
            "¡Hola! 👋 Soy el asistente de estatus de pedidos. "
            "Escríbeme tu número de pedido (por ejemplo, PED-1002) y te digo "
            "en qué estado está: enviado, en tránsito o entregado."
        )
    else:
        interpretacion = llm.interpretar(mensaje, historial)
        numero = interpretacion.get("numero_pedido")
        if interpretacion.get("intencion") == "saludo" and not numero:
            respuesta = (
                "¡Hola! 👋 Soy el asistente de estatus de pedidos. "
                "Escríbeme tu número de pedido (por ejemplo, PED-1002) y te digo "
                "en qué estado está: enviado, en tránsito o entregado."
            )
        elif not numero:
            respuesta = (
                "Claro, con gusto te ayudo con el estatus de tu pedido. "
                "¿Me compartes tu número de pedido? Tiene el formato PED-1001, "
                "por ejemplo: PED-1002."
            )
        else:
            pedido = get_estado_pedido(numero)
            estado = pedido["estado"]
            if estado == "no existe":
                respuesta = (
                    f"No encontré el pedido {numero}. ¿Podrías verificar el número? "
                    "Tiene el formato PED-1001, por ejemplo: PED-1002."
                )
            elif estado == "entregado":
                # Mejora 2 del reto: mensaje especial para pedido entregado.
                respuesta = (
                    f"¡Buenas noticias! 🎉 Tu pedido {numero} ya fue entregado "
                    f"el {pedido.get('fecha', '')}. Esperamos que disfrutes tu compra. "
                    "Si algo no está bien con tu pedido, escríbenos y con gusto te ayudamos."
                )
            elif estado == "en tránsito":
                respuesta = (
                    f"Tu pedido {numero} está en tránsito 🚚. "
                    f"Fue enviado el {pedido.get('fecha', '')} y va en camino. "
                    "Te avisaremos cuando sea entregado."
                )
            else:  # enviado
                respuesta = (
                    f"Tu pedido {numero} ya fue enviado 📦 "
                    f"el {pedido.get('fecha', '')}. En cuanto esté en tránsito "
                    "te compartiremos la actualización."
                )

    historial.append({"role": "assistant", "content": respuesta})
    return respuesta
