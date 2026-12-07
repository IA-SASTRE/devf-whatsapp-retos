"""Cliente LLM con soporte de function calling.

Challenge 3 — DEV.F · Automatización Inteligente con WhatsApp

Interfaz común ``LLMClient.chat(mensajes, herramientas)`` que puede
devolver texto plano o una llamada a herramienta (``ToolCall``).

Implementaciones:

* ``LlamaStackClient``: Llama 3.1 (``llama3.1:8b``) vía Llama Stack / Ollama
  (API compatible con OpenAI, ``/v1/chat/completions``). Lee la URL de
  ``LLAMA_STACK_URL`` o ``OLLAMA_URL`` y el modelo de ``LLAMA_MODEL``.
  Si no hay URL configurada, falla limpio con ``RuntimeError`` (nunca
  inventa una respuesta del modelo). No hay credenciales reales de
  Meta/WhatsApp ni de Ollama en esta máquina.
* ``SimulatedLLM``: LLM SIMULADO (documentado como tal). No llama a ningún
  modelo: decide la herramienta por reglas deterministas — número de
  pedido presente (``PED-NNNN``) → ``consultar_pedido``; palabras de
  FAQ (envío, devolución, pago, factura...) → ``buscar_pregunta_frecuente``;
  si el historial ya trae un resultado de herramienta, redacta la
  respuesta final a partir de ese resultado real. Sirve para probar el
  despacho de herramientas y el flujo completo sin un modelo en vivo.
  NUNCA debe presentarse como ejecución real contra Llama/Ollama.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, List, Optional

MODELO_POR_DEFECTO = "llama3.1:8b"


@dataclass
class ToolCall:
    """Una llamada a herramienta pedida por el modelo."""

    name: str
    arguments: dict


@dataclass
class LLMResponse:
    """Respuesta del modelo: texto, llamada a herramienta, o ambos."""

    content: str = ""
    tool_call: Optional[ToolCall] = None


class LLMClient:
    """Interfaz: chat con herramientas opcionales."""

    def chat(self, mensajes: List[dict], herramientas: Optional[list] = None) -> LLMResponse:
        raise NotImplementedError


# ---------------------------------------------------------------------------
# Llama Stack / Ollama (real, pero sin servidor en vivo en esta máquina)
# ---------------------------------------------------------------------------

class LlamaStackClient(LLMClient):
    """Llama 3.1 vía Llama Stack u Ollama (endpoint OpenAI-compatible).

    Variables de entorno:
    - ``LLAMA_STACK_URL`` o ``OLLAMA_URL``: URL base (p. ej. http://localhost:11434).
    - ``LLAMA_MODEL``: modelo (por defecto ``llama3.1:8b``).
    Sin URL configurada, ``chat()`` levanta ``RuntimeError`` (falla limpio).
    """

    def __init__(self, base_url: str | None = None, model: str | None = None) -> None:
        self.base_url = (base_url or os.getenv("LLAMA_STACK_URL") or os.getenv("OLLAMA_URL") or "").rstrip("/")
        self.model = model or os.getenv("LLAMA_MODEL", MODELO_POR_DEFECTO)

    def chat(self, mensajes: List[dict], herramientas: Optional[list] = None) -> LLMResponse:
        if not self.base_url:
            raise RuntimeError(
                "Falta LLAMA_STACK_URL u OLLAMA_URL. Sin servidor Llama Stack / "
                "Ollama en vivo no se puede llamar al modelo real."
            )
        import httpx

        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": mensajes,
            "temperature": 0.2,
        }
        if herramientas:
            payload["tools"] = herramientas
            payload["tool_choice"] = "auto"
        resp = httpx.post(
            f"{self.base_url}/v1/chat/completions", json=payload, timeout=120.0
        )
        resp.raise_for_status()
        mensaje = resp.json()["choices"][0]["message"]
        tool_call = None
        llamadas = mensaje.get("tool_calls") or []
        if llamadas:
            llamada = llamadas[0]
            tool_call = ToolCall(
                name=llamada["function"]["name"],
                arguments=json.loads(llamada["function"].get("arguments") or "{}"),
            )
        return LLMResponse(content=(mensaje.get("content") or "").strip(), tool_call=tool_call)


# ---------------------------------------------------------------------------
# LLM simulado (SOLO para pruebas locales; decide por reglas)
# ---------------------------------------------------------------------------

_PATRON_PEDIDO = re.compile(r"PED-\d{4}", re.IGNORECASE)
_PALABRAS_FAQ = (
    "envio", "envios", "entrega", "tarda", "llegar", "devolver", "devolucion",
    "devoluciones", "reembolso", "pago", "pagos", "tarjeta", "factura",
    "facturar", "facturacion", "meses sin intereses", "oxxo", "transferencia",
)


@dataclass
class SimulatedLLM(LLMClient):
    """LLM SIMULADO: decide la herramienta por detección de patrones.

    - Si hay un número ``PED-NNNN`` en el último mensaje del usuario y
      aún no se ejecutó la herramienta → pide ``consultar_pedido``.
    - Si el texto trae palabras de FAQ → pide ``buscar_pregunta_frecuente``.
    - Si el historial ya contiene un resultado de herramienta (mensaje
      ``role="tool"``), redacta la respuesta final a partir de ese
      resultado REAL (estado del pedido o respuesta FAQ).
    - En cualquier otro caso devuelve una respuesta genérica de ayuda.
    """

    def chat(self, mensajes: List[dict], herramientas: Optional[list] = None) -> LLMResponse:
        # 1) ¿Ya hay un resultado de herramienta? -> respuesta final con datos reales.
        for m in reversed(mensajes):
            if m.get("role") == "tool":
                resultado = json.loads(m["content"])
                return LLMResponse(content=self._respuesta_final(resultado))
        ultimo_usuario = next(
            (m["content"] for m in reversed(mensajes) if m.get("role") == "user"), ""
        )
        # 2) Número de pedido presente -> consultar_pedido.
        match = _PATRON_PEDIDO.search(ultimo_usuario or "")
        if match:
            return LLMResponse(tool_call=ToolCall(
                name="consultar_pedido",
                arguments={"numero_pedido": match.group(0).upper()},
            ))
        # 3) Palabras de FAQ -> buscar_pregunta_frecuente.
        texto = (ultimo_usuario or "").lower()
        if any(p in texto for p in _PALABRAS_FAQ):
            return LLMResponse(tool_call=ToolCall(
                name="buscar_pregunta_frecuente",
                arguments={"pregunta": ultimo_usuario},
            ))
        return LLMResponse(
            content="Claro, ¿me puedes dar más detalles? Puedo ayudarte con el "
                    "estado de tu pedido (dime tu número PED-XXXX) o con dudas "
                    "sobre envíos, devoluciones, pagos y facturas."
        )

    @staticmethod
    def _respuesta_final(resultado: dict) -> str:
        if "estado" in resultado:  # resultado de consultar_pedido
            if resultado["estado"] == "no existe":
                return (
                    f"No encontré el pedido {resultado.get('numero', '')} en "
                    "nuestro sistema. ¿Podrías revisar el número? Debe tener "
                    "el formato PED-XXXX."
                )
            articulos = ", ".join(resultado.get("articulos", []))
            return (
                f"Tu pedido {resultado['numero']} está {resultado['estado']}. "
                f"Cliente: {resultado['cliente']}. Fecha: {resultado['fecha']}. "
                f"Artículos: {articulos}. Total: ${resultado.get('total', 0):,.2f} MXN."
            )
        if resultado.get("encontrada"):  # resultado de buscar_pregunta_frecuente
            return resultado["respuesta"]
        return (
            "No encontré esa información en nuestras preguntas frecuentes. "
            "¿Quieres que te pase con un asesor?"
        )


def crear_cliente_llm() -> LLMClient:
    """Fábrica: Llama Stack real si hay URL configurada, si no SIMULADO.

    El fallback simulado está documentado: solo se usa en local / pruebas.
    """
    if os.getenv("LLAMA_STACK_URL") or os.getenv("OLLAMA_URL"):
        return LlamaStackClient()
    return SimulatedLLM()
