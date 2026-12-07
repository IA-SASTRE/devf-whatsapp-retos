"""Herramientas del agente de atención a pedidos (function calling).

Challenge 3 — DEV.F · Automatización Inteligente con WhatsApp

Dos herramientas reales, ejecutadas de verdad en ``agente.py``:

1. ``consultar_pedido(numero_pedido)``: busca el pedido en el catálogo
   local ``data/pedidos_ejemplo.json`` (datos ficticios de ejemplo, mismo
   formato que el reto 1 + campo ``total``). Nunca inventa un estado:
   si el número no está en el catálogo, el estado es ``"no existe"``.
2. ``buscar_pregunta_frecuente(pregunta)``: busca en la base real de
   preguntas frecuentes ``data/faq.json`` por coincidencia de palabras
   clave (con normalización sin tildes). Devuelve la mejor respuesta
   o indica que no encontró coincidencia.

Cada herramienta tiene su esquema JSON Schema (formato OpenAI function
calling), que es lo que se le pasa al modelo para que decida llamarla.
``REGISTRO_HERRAMIENTAS`` reúne esquema + función, y ``despachar()``
ejecuta la herramienta pedida por el modelo con sus argumentos.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from typing import Any, Callable, Dict

_BASE = os.path.dirname(__file__)
_RUTA_PEDIDOS = os.path.join(_BASE, "data", "pedidos_ejemplo.json")
_RUTA_FAQ = os.path.join(_BASE, "data", "faq.json")

ESTADOS_VALIDOS = ("enviado", "en tránsito", "entregado", "no existe")
_PATRON_NUMERO = re.compile(r"^PED-\d{4}$")


# ---------------------------------------------------------------------------
# Carga de datos
# ---------------------------------------------------------------------------

def _cargar_json(ruta: str) -> dict:
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def cargar_pedidos(ruta: str | None = None) -> Dict[str, dict]:
    """Carga el catálogo de ejemplo y devuelve {numero: pedido}."""
    datos = _cargar_json(ruta or _RUTA_PEDIDOS)
    return {str(p["numero"]).strip().upper(): dict(p) for p in datos["pedidos"]}


def cargar_faq(ruta: str | None = None) -> list:
    """Carga la base de preguntas frecuentes (lista de entradas)."""
    return _cargar_json(ruta or _RUTA_FAQ)["faq"]


# ---------------------------------------------------------------------------
# Herramienta 1: consultar_pedido
# ---------------------------------------------------------------------------

def normalizar_numero(numero: object) -> str:
    """Normaliza un número de pedido: strip + upper. No inventa números."""
    if numero is None:
        return ""
    return str(numero).strip().upper()


def consultar_pedido(numero_pedido: str) -> dict:
    """Devuelve el pedido con su estado real del catálogo local.

    - Número existente: dict del pedido (numero, estado, cliente, fecha,
      articulos, total).
    - Número inexistente o con formato inválido: ``{"numero": ..., "estado":
      "no existe"}``. Nunca inventa un estado ni un número.
    """
    numero = normalizar_numero(numero_pedido)
    if not _PATRON_NUMERO.match(numero):
        return {"numero": numero, "estado": "no existe"}
    pedido = cargar_pedidos().get(numero)
    if pedido is None:
        return {"numero": numero, "estado": "no existe"}
    return pedido


ESQUEMA_CONSULTAR_PEDIDO: Dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "consultar_pedido",
        "description": (
            "Consulta el estado real de un pedido en el catálogo de la tienda. "
            "Úsala cuando el usuario pregunte por el estado, la entrega o el "
            "seguimiento de un pedido y te haya dado su número (formato PED-NNNN). "
            "Si el usuario no ha dado ningún número de pedido, NO la llames: "
            "primero pídele el número."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "numero_pedido": {
                    "type": "string",
                    "description": "Número del pedido, formato PED-NNNN (por ejemplo PED-1001).",
                }
            },
            "required": ["numero_pedido"],
            "additionalProperties": False,
        },
    },
}


# ---------------------------------------------------------------------------
# Herramienta 2: buscar_pregunta_frecuente
# ---------------------------------------------------------------------------

def _normalizar(texto: str) -> str:
    """Minúsculas, sin tildes y sin puntuación, para comparar palabras."""
    texto = texto.strip().lower()
    texto = "".join(
        c for c in unicodedata.normalize("NFD", texto)
        if unicodedata.category(c) != "Mn"
    )
    texto = re.sub(r"[^a-z0-9\s]", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def _palabras(texto: str) -> set:
    return set(_normalizar(texto).split())


def buscar_pregunta_frecuente(pregunta: str) -> dict:
    """Busca la mejor respuesta en la base FAQ por coincidencia de palabras.

    Puntaje: número de palabras clave (y palabras de la pregunta) de cada
    entrada que aparecen en la pregunta del usuario. Devuelve la entrada
    ganadora con su ``puntaje``; si ninguna entrada coincide,
    ``{"encontrada": False}``. La búsqueda es sobre la base real de
    ``data/faq.json`` (mínimo 8 entradas: envíos, devoluciones, formas de
    pago y facturas).
    """
    palabras_usuario = _palabras(pregunta)
    mejor: dict | None = None
    mejor_puntaje = 0
    for entrada in cargar_faq():
        claves = set()
        for kw in entrada.get("palabras_clave", []):
            claves |= _palabras(kw)
        # Solo palabras clave: las palabras de la pregunta ("cuál", "cómo"...)
        # generan falsos positivos con preguntas fuera de tema.
        puntaje = len(palabras_usuario & claves)
        if puntaje > mejor_puntaje:
            mejor_puntaje = puntaje
            mejor = entrada
    if mejor is None:
        return {"encontrada": False, "pregunta": pregunta, "puntaje": 0}
    return {
        "encontrada": True,
        "pregunta_faq": mejor["pregunta"],
        "respuesta": mejor["respuesta"],
        "puntaje": mejor_puntaje,
    }


ESQUEMA_BUSCAR_FAQ: Dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "buscar_pregunta_frecuente",
        "description": (
            "Busca la respuesta a una pregunta frecuente de la tienda en la "
            "base de preguntas frecuentes (envíos, devoluciones, formas de "
            "pago y facturas). Úsala cuando el usuario pregunte por políticas "
            "generales de la tienda. Si no encuentra coincidencia, dilo y "
            "ofrece ayuda de un asesor."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "pregunta": {
                    "type": "string",
                    "description": "La pregunta del usuario, tal como la escribió.",
                }
            },
            "required": ["pregunta"],
            "additionalProperties": False,
        },
    },
}


# ---------------------------------------------------------------------------
# Registro y despacho real de herramientas
# ---------------------------------------------------------------------------

REGISTRO_HERRAMIENTAS: Dict[str, Dict[str, Any]] = {
    "consultar_pedido": {
        "esquema": ESQUEMA_CONSULTAR_PEDIDO,
        "funcion": consultar_pedido,
    },
    "buscar_pregunta_frecuente": {
        "esquema": ESQUEMA_BUSCAR_FAQ,
        "funcion": buscar_pregunta_frecuente,
    },
}


def esquemas_herramientas() -> list:
    """Devuelve la lista de esquemas JSON Schema para pasarle al modelo."""
    return [info["esquema"] for info in REGISTRO_HERRAMIENTAS.values()]


def despachar(nombre: str, argumentos: dict) -> Any:
    """Ejecuta DE VERDAD la herramienta pedida con sus argumentos.

    Levanta ``ValueError`` si la herramienta no existe: el agente lo
    registra en ``errores_procesamiento`` y responde con el mensaje
    genérico, nunca se queda mudo.
    """
    info = REGISTRO_HERRAMIENTAS.get(nombre)
    if info is None:
        raise ValueError(f"Herramienta desconocida: {nombre}")
    funcion: Callable = info["funcion"]
    return funcion(**argumentos)
