"""Agente de atención a pedidos — Challenge 3.

DEV.F · Automatización Inteligente con WhatsApp · Módulo 2

Flujo de ``procesar_mensaje(telefono, texto, wamid=None) -> str``:

1. Dedupe por ``wamid`` (id de mensaje de WhatsApp): un mensaje ya
   procesado se ignora (devuelve ``""``) y no vuelve a ejecutar herramientas.
2. Lock por teléfono (``LockManager``): un mismo cliente nunca se procesa
   en paralelo.
3. Reglas fijas SIN pasar por Llama (en orden: urgencia > escalamiento >
   saludo):
   (a) urgencia por problema con un cargo ("me cobraron dos veces",
       "cargo no reconocido", "fraude" y variantes) → mensaje fijo de
       prioridad; (b) escalamiento si pide una persona; (c) saludo fijo
   si el mensaje es solo un saludo.
4. Si el usuario habla de su pedido pero no da número → se le pide el
   número, sin inventarlo.
5. Si no, LLM con herramientas: si el modelo pide una herramienta, se
   ejecuta DE VERDAD con ``despachar()``, el resultado se devuelve al
   modelo y se genera la respuesta final con los datos reales.
6. Ante cualquier falla, se registra en ``errores_procesamiento`` (con la
   causa) y se devuelve un mensaje genérico: el bot nunca se queda mudo.

La memoria es por teléfono y se recorta a los últimos 6 mensajes
(ver ``memoria.py``). Sin credenciales reales de Meta/WhatsApp ni
servidor Ollama/Llama Stack en vivo en esta máquina: por defecto el
agente usa ``SimulatedLLM`` (documentado como simulado); con
``LLAMA_STACK_URL``/``OLLAMA_URL`` usa el cliente real.
"""
from __future__ import annotations

import json
import re
import threading
import unicodedata
from typing import List, Optional

from herramientas import despachar, esquemas_herramientas
from llm_client import LLMClient, SimulatedLLM, crear_cliente_llm
from memoria import ConversationMemory, LockManager

# ---------------------------------------------------------------------------
# Mensajes fijos
# ---------------------------------------------------------------------------

MENSAJE_URGENCIA_CARGO = (
    "⚠️ Esto es prioritario: un cargo duplicado o no reconocido se trata "
    "de inmediato. Ya registré tu caso con prioridad alta y un asesor de "
    "pagos te contactará en cuanto esté disponible. Por favor, no compartas "
    "por este chat los datos completos de tu tarjeta; solo tu número de "
    "pedido, si lo tienes. Si el cargo sigue apareciendo, repórtalo también "
    "a tu banco."
)

MENSAJE_ESCALAMIENTO = (
    "Claro, te paso con una persona de nuestro equipo. "
    "Un asesor te atenderá en cuanto esté disponible. "
    "Si prefieres, también puedes escribirnos tu número de pedido para "
    "adelantar la revisión."
)

MENSAJE_SALUDO = (
    "¡Hola! 👋 Soy el asistente virtual de la tienda. "
    "¿En qué puedo ayudarte? Puedo consultar el estado de tu pedido "
    "(dime tu número PED-XXXX) o resolver dudas sobre envíos, "
    "devoluciones, formas de pago y facturas."
)

MENSAJE_PEDIR_NUMERO = (
    "Claro, te ayudo con tu pedido. ¿Me compartes tu número de pedido? "
    "Tiene el formato PED-XXXX, por ejemplo PED-1001."
)

MENSAJE_ERROR_GENERICO = (
    "Lo siento, en este momento no puedo procesar tu mensaje. "
    "Por favor, inténtalo de nuevo en unos minutos o contacta directamente "
    "a la tienda. Gracias por tu paciencia."
)

SYSTEM_PROMPT = (
    "Eres el asistente virtual de una tienda en México. Respondes en español, "
    "de forma clara y directa. Usa las herramientas cuando el usuario pregunte "
    "por el estado de un pedido (consultar_pedido) o por políticas de la tienda "
    "(buscar_pregunta_frecuente). Nunca inventes números de pedido, estados, "
    "fechas ni montos: si no tienes el dato, pídelo o dilo."
)

# ---------------------------------------------------------------------------
# Estado global del agente (instancias compartidas)
# ---------------------------------------------------------------------------

memoria = ConversationMemory()
locks = LockManager()
_wamids_procesados: set = set()
_wamids_lock = threading.Lock()
# Registro de fallas: [{"telefono", "causa", "texto"}]. El bot nunca se queda
# mudo: ante una falla se responde con MENSAJE_ERROR_GENERICO.
errores_procesamiento: List[dict] = []

_PATRON_PEDIDO = re.compile(r"PED-\d{4}", re.IGNORECASE)
_MENCION_PEDIDO = re.compile(
    r"\b(pedido|mi compra|mi orden|seguimiento|estatus|estado del pedido|donde esta mi pedido)\b",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Reglas fijas (sin Llama) — normalización y patrones
# ---------------------------------------------------------------------------

def _normalizar(texto: str) -> str:
    texto = texto.strip().lower()
    texto = "".join(
        c for c in unicodedata.normalize("NFD", texto)
        if unicodedata.category(c) != "Mn"
    )
    texto = re.sub(r"[^a-z0-9\s]", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


# (a) Urgencia por problema con un cargo.
_PATRONES_URGENCIA_CARGO = [
    r"me cobraron dos veces",
    r"me cobraron doble",
    r"doble cargo",
    r"cargo duplicado",
    r"cobro duplicado",
    r"cargo no reconocido",
    r"no reconozco (el|este|un) cargo",
    r"cargo que no reconozco",
    r"me cobraron de mas",
    r"fraude",
    r"me clonaron (la )?tarjeta",
    r"cargo indebido",
    r"me hicieron un cargo",
]

# (b) Escalamiento a una persona.
_PATRONES_ESCALAMIENTO = [
    r"hablar con una persona",
    r"hablar con un humano",
    r"quiero (hablar|que me atienda) (con )?(una persona|un humano|alguien)",
    r"asesor",
    r"humano",
    r"alguien real",
    r"persona real",
    r"agente",
    r"operador",
    r"pasame con (una persona|alguien|un asesor)",
]

_SALUDOS_EXACTOS = {
    "hola", "buenas tardes", "buenos dias", "buenas noches", "buenas",
    "hola buenas tardes", "hola buenos dias", "hola buenas noches",
    "que tal", "que onda", "saludos",
}


def detectar_urgencia_cargo(texto: str) -> bool:
    """True si el texto describe un problema con un cargo (doble, no reconocido, fraude)."""
    normalizado = _normalizar(texto)
    return any(re.search(p, normalizado) for p in _PATRONES_URGENCIA_CARGO)


def detectar_escalamiento(texto: str) -> bool:
    """True si el usuario pide hablar con una persona."""
    normalizado = _normalizar(texto)
    return any(re.search(p, normalizado) for p in _PATRONES_ESCALAMIENTO)


def detectar_saludo(texto: str) -> bool:
    """True si el mensaje es SOLO un saludo (nada más)."""
    return _normalizar(texto) in _SALUDOS_EXACTOS


def _es_duplicado(wamid: Optional[str]) -> bool:
    if not wamid:
        return False
    with _wamids_lock:
        if wamid in _wamids_procesados:
            return True
        _wamids_procesados.add(wamid)
        return False


# ---------------------------------------------------------------------------
# Agente
# ---------------------------------------------------------------------------

def procesar_mensaje(
    telefono: str,
    texto: str,
    wamid: Optional[str] = None,
    llm: Optional[LLMClient] = None,
) -> str:
    """Procesa un mensaje de WhatsApp y devuelve la respuesta a enviar.

    ``wamid`` duplicado → ``""`` (mensaje ignorado, no se reprocesa).
    Ante cualquier falla interna → mensaje genérico + registro en
    ``errores_procesamiento`` con la causa.
    """
    if _es_duplicado(wamid):
        return ""
    with locks.lock(telefono):
        try:
            return _procesar(telefono, texto, llm)
        except Exception as exc:  # noqa: BLE001 - el bot nunca se queda mudo
            errores_procesamiento.append(
                {"telefono": telefono, "causa": f"{type(exc).__name__}: {exc}",
                 "texto": texto}
            )
            return MENSAJE_ERROR_GENERICO


def _procesar(telefono: str, texto: str, llm: Optional[LLMClient]) -> str:
    memoria.add(telefono, "user", texto)

    # --- Reglas fijas, SIN pasar por Llama (urgencia > escalamiento > saludo)
    if detectar_urgencia_cargo(texto):
        respuesta = MENSAJE_URGENCIA_CARGO
    elif detectar_escalamiento(texto):
        respuesta = MENSAJE_ESCALAMIENTO
    elif detectar_saludo(texto):
        respuesta = MENSAJE_SALUDO
    elif _MENCION_PEDIDO.search(texto) and not _PATRON_PEDIDO.search(texto):
        # Habla de su pedido pero no da número: pedirlo, sin inventarlo.
        respuesta = MENSAJE_PEDIR_NUMERO
    else:
        respuesta = _responder_con_llm(telefono, texto, llm)

    memoria.add(telefono, "assistant", respuesta)
    return respuesta


def _responder_con_llm(telefono: str, texto: str, llm: Optional[LLMClient]) -> str:
    cliente = llm or crear_cliente_llm()
    mensajes = [{"role": "system", "content": SYSTEM_PROMPT}]
    mensajes += memoria.get(telefono)
    herramientas = esquemas_herramientas()

    # Primera llamada: el modelo decide si llamar a una herramienta.
    primera = cliente.chat(mensajes, herramientas)
    if primera.tool_call is None:
        return primera.content or MENSAJE_ERROR_GENERICO

    # Despacho REAL de la herramienta pedida por el modelo.
    resultado = despachar(primera.tool_call.name, primera.tool_call.arguments)

    # El resultado real se devuelve al modelo antes de la respuesta final.
    mensajes.append({
        "role": "assistant",
        "content": "",
        "tool_calls": [{
            "id": "call_1",
            "type": "function",
            "function": {
                "name": primera.tool_call.name,
                "arguments": json.dumps(primera.tool_call.arguments, ensure_ascii=False),
            },
        }],
    })
    mensajes.append({
        "role": "tool",
        "tool_call_id": "call_1",
        "content": json.dumps(resultado, ensure_ascii=False),
    })
    final = cliente.chat(mensajes, herramientas)
    return final.content or MENSAJE_ERROR_GENERICO
