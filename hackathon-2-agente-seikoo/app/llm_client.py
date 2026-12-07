"""Cliente LLM con tool calling.

Interfaz común `LLMClient.generate(mensajes, herramientas) -> dict` con
`{"content": str, "tool_calls": [{"name": str, "arguments": dict}]}`.

Implementaciones:
- `LlamaStackClient`: Llama 3.1 8B (`llama3.1:8b`) vía endpoint
  OpenAI-compatible de Llama Stack (`LLAMA_STACK_URL`) o de Ollama
  (`OLLAMA_URL`). Falla limpio (RuntimeError) si no hay URL configurada.
  NO se ejecutó en vivo en esta máquina: no hay Ollama ni Llama Stack
  aquí (ver README, sección de honestidad).
- `SimulatedLLM`: fallback SIMULADO y documentado como tal. Es
  determinista y basado en reglas: detecta folios COT-SKO-*, preguntas
  de FAQ por palabras clave, y compone la respuesta final a partir del
  resultado real de la herramienta. Sirve para demo y tests sin red.
"""
from __future__ import annotations

import json
import os
import re
from typing import Any

import httpx

MODELO = "llama3.1:8b"

_FOLIO_RE = re.compile(r"COT-SKO-[\w-]+", re.IGNORECASE)


class LLMClient:
    """Interfaz: todo cliente LLM del agente implementa `generate`."""

    def generate(
        self, mensajes: list[dict[str, Any]],
        herramientas: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        raise NotImplementedError


class LlamaStackClient(LLMClient):
    """Llama 3.1 8B vía Llama Stack u Ollama (endpoint OpenAI-compatible).

    Variables de entorno (ver .env.example):
    - LLAMA_STACK_URL: base de Llama Stack, p. ej. http://localhost:8321
    - OLLAMA_URL: base de Ollama, p. ej. http://localhost:11434
    - LLAMA_MODEL: modelo (por defecto llama3.1:8b)
    """

    def __init__(
        self, base_url: str | None = None, modelo: str | None = None,
        timeout: float = 60.0,
    ) -> None:
        self.base_url = (
            base_url
            or os.getenv("LLAMA_STACK_URL")
            or os.getenv("OLLAMA_URL")
        )
        if not self.base_url:
            raise RuntimeError(
                "Sin cliente LLM en vivo: define LLAMA_STACK_URL u "
                "OLLAMA_URL. Sin ellas usa SimulatedLLM (modo simulado)."
            )
        self.base_url = self.base_url.rstrip("/")
        self.modelo = modelo or os.getenv("LLAMA_MODEL", MODELO)
        self.timeout = timeout

    def generate(
        self, mensajes: list[dict[str, Any]],
        herramientas: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.modelo,
            "messages": mensajes,
            "temperature": 0.2,
        }
        if herramientas:
            payload["tools"] = herramientas
            payload["tool_choice"] = "auto"
        # Endpoint OpenAI-compatible: Llama Stack lo expone en /v1 y
        # Ollama en /api/chat; se intenta /v1/chat/completions primero.
        url = f"{self.base_url}/v1/chat/completions"
        try:
            resp = httpx.post(url, json=payload, timeout=self.timeout)
            resp.raise_for_status()
        except httpx.HTTPError as exc:  # noqa: BLE001 - se reporta arriba
            raise RuntimeError(f"Error al llamar al LLM en {url}: {exc}") from exc
        data = resp.json()
        choice = data["choices"][0]["message"]
        tool_calls = []
        for tc in choice.get("tool_calls") or []:
            fn = tc.get("function", {})
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            tool_calls.append({"name": fn.get("name", ""), "arguments": args})
        return {"content": choice.get("content") or "", "tool_calls": tool_calls}


# --- Fallback simulado (documentado como simulado) -------------------------

_PALABRAS_FAQ = (
    "curso", "cursos", "capacitacion", "norma", "normas", "estudio",
    "estudios", "cotizacion", "cotizar", "precio", "costo", "pago",
    "pagar", "dc-3", "dc3", "constancia", "diplomado", "horario",
    "duracion", "nom-035", "nom-036", "atex", "ergonom",
)


class SimulatedLLM(LLMClient):
    """LLM SIMULADO (no es un modelo real): reglas deterministas.

    - Si el último mensaje trae el resultado de una herramienta, redacta
      la respuesta final a partir de ese resultado REAL (folio/estatus
      o respuesta de FAQ).
    - Si el mensaje del usuario trae un folio COT-SKO-*, emite la
      tool call `consultar_cotizacion`.
    - Si trae palabras de FAQ, emite `buscar_pregunta_frecuente`.
    - En otro caso responde con texto genérico ofreciendo ayuda.
    """

    def generate(
        self, mensajes: list[dict[str, Any]],
        herramientas: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        if not mensajes:
            return {"content": "¿En qué te ayudo?", "tool_calls": []}
        ultimo = mensajes[-1]

        # 1) El LLM "ve" el resultado de la herramienta y redacta con él.
        if ultimo.get("role") == "tool":
            return {"content": self._redactar_desde_herramienta(ultimo),
                    "tool_calls": []}

        texto = str(ultimo.get("content") or "")
        folio = _FOLIO_RE.search(texto)
        if folio and herramientas is not None:
            return {"content": "", "tool_calls": [{
                "name": "consultar_cotizacion",
                "arguments": {"folio": folio.group(0).upper()},
            }]}
        normalizado = texto.lower()
        if any(p in normalizado for p in _PALABRAS_FAQ) and herramientas is not None:
            return {"content": "", "tool_calls": [{
                "name": "buscar_pregunta_frecuente",
                "arguments": {"pregunta": texto},
            }]}
        return {
            "content": (
                "Gracias por tu mensaje. Puedo ayudarte con el estatus "
                "de tu cotización (dime tu folio COT-SKO-...), con "
                "preguntas sobre nuestros cursos, estudios y normas, o "
                "conectarte con un asesor (escribe \"asesor\")."
            ),
            "tool_calls": [],
        }

    @staticmethod
    def _redactar_desde_herramienta(mensaje_tool: dict[str, Any]) -> str:
        try:
            resultado = json.loads(str(mensaje_tool.get("content") or "{}"))
        except json.JSONDecodeError:
            return str(mensaje_tool.get("content") or "")
        if isinstance(resultado, dict) and resultado.get("encontrada") is False:
            folio = resultado.get("folio", "")
            return (
                f"No encontré ninguna cotización con el folio {folio} en "
                "nuestros registros de ejemplo. ¿Podrías verificar el "
                "folio? Debe verse como COT-SKO-86-2026. Si el problema "
                "continúa, escribe \"asesor\" y te ayudamos."
            )
        if isinstance(resultado, dict) and "folio" in resultado:
            return (
                f"Tu cotización {resultado.get('folio')} está en estatus: "
                f"*{resultado.get('estatus')}*. "
                f"Servicio: {resultado.get('servicio')}. "
                f"Monto: ${resultado.get('monto_mxn', 0):,.2f} MXN. "
                f"Fecha: {resultado.get('fecha')}. "
                "¿Te ayudo con algo más?"
            )
        if isinstance(resultado, dict) and "respuesta" in resultado:
            return str(resultado["respuesta"])
        return json.dumps(resultado, ensure_ascii=False)


def crear_llm_desde_env() -> LLMClient:
    """LlamaStackClient si hay URL configurada, si no SimulatedLLM."""
    if os.getenv("LLAMA_STACK_URL") or os.getenv("OLLAMA_URL"):
        return LlamaStackClient()
    return SimulatedLLM()
