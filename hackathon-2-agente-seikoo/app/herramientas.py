"""Herramientas (function calling) del agente Seikoo.

- consultar_cotizacion(folio): busca en data/cotizaciones_ejemplo.json.
  DATOS DE EJEMPLO FICTICIOS: no son cotizaciones reales de clientes.
- buscar_pregunta_frecuente(pregunta): recupera la FAQ más parecida
  por coincidencia de palabras clave (sin acentos, sin stopwords).
- despachar(nombre, argumentos): despacho real por nombre, usado por
  el agente y por los tests. Herramienta desconocida -> error explícito.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

from .llm_client import MODELO  # noqa: F401  (modelo documentado del reto)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

ESTATUS_VALIDOS = {"enviada", "en revisión", "aprobada", "rechazada"}

ESQUEMA_CONSULTAR_COTIZACION = {
    "type": "function",
    "function": {
        "name": "consultar_cotizacion",
        "description": (
            "Consulta el estatus de una cotización Seikoo por su folio "
            "(por ejemplo COT-SKO-86-2026). Datos de ejemplo ficticios."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "folio": {
                    "type": "string",
                    "description": "Folio de la cotización, formato COT-SKO-NN-AAAA.",
                }
            },
            "required": ["folio"],
        },
    },
}

ESQUEMA_BUSCAR_FAQ = {
    "type": "function",
    "function": {
        "name": "buscar_pregunta_frecuente",
        "description": (
            "Busca la pregunta frecuente de Seikoo más parecida a la "
            "pregunta del usuario (cursos, estudios, normas, cotizaciones, pagos)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "pregunta": {
                    "type": "string",
                    "description": "Pregunta del usuario en texto libre.",
                }
            },
            "required": ["pregunta"],
        },
    },
}

ESQUEMAS_HERRAMIENTAS = [ESQUEMA_CONSULTAR_COTIZACION, ESQUEMA_BUSCAR_FAQ]

_STOPWORDS = {
    "el", "la", "los", "las", "de", "del", "en", "y", "a", "que", "qué",
    "con", "por", "para", "un", "una", "unos", "unas", "su", "sus", "se",
    "me", "mi", "es", "son", "como", "cómo", "cuanto", "cuánto", "cuesta",
    "tienen", "tiene", "hay", "al", "lo", "sobre", "o", "si", "no",
}


def _norm(texto: str) -> str:
    texto = texto.lower()
    texto = "".join(
        c for c in unicodedata.normalize("NFD", texto)
        if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"[^a-z0-9\- ]", " ", texto)


def _tokens(texto: str) -> set[str]:
    return {t for t in _norm(texto).split() if t and t not in _STOPWORDS}


def _cargar_json(nombre: str) -> dict:
    ruta = DATA_DIR / nombre
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def consultar_cotizacion(folio: str) -> dict:
    """Devuelve la cotización de ejemplo o {'encontrada': False, ...}."""
    folio_norm = str(folio or "").strip().upper()
    datos = _cargar_json("cotizaciones_ejemplo.json")
    for cot in datos["cotizaciones"]:
        if str(cot["folio"]).upper() == folio_norm:
            return {
                "encontrada": True,
                "folio": cot["folio"],
                "cliente": cot["cliente"],
                "servicio": cot["servicio"],
                "monto_mxn": cot["monto_mxn"],
                "estatus": cot["estatus"],
                "fecha": cot["fecha"],
            }
    return {"encontrada": False, "folio": folio_norm}


def buscar_pregunta_frecuente(pregunta: str) -> dict:
    """Mejor FAQ por solapamiento de tokens con pregunta + palabras clave.

    Devuelve {'encontrada': True, 'pregunta': ..., 'respuesta': ...} o
    {'encontrada': False, 'pregunta': ...} si no hay coincidencia.
    """
    datos = _cargar_json("faq_seikoo.json")
    tokens_usuario = _tokens(pregunta or "")
    mejor: dict | None = None
    mejor_puntaje = 0
    for faq in datos["faq"]:
        texto_faq = " ".join([faq["pregunta"], *faq["palabras_clave"]])
        puntaje = len(tokens_usuario & _tokens(texto_faq))
        # Bonus: coincidencia de palabra clave compuesta (p. ej. "nom-035").
        for clave in faq["palabras_clave"]:
            if _norm(clave) in _norm(pregunta or ""):
                puntaje += 1
        if puntaje > mejor_puntaje:
            mejor, mejor_puntaje = faq, puntaje
    if mejor is None or mejor_puntaje == 0:
        return {"encontrada": False, "pregunta": pregunta}
    return {
        "encontrada": True,
        "id": mejor["id"],
        "pregunta": mejor["pregunta"],
        "respuesta": mejor["respuesta"],
    }


def despachar(nombre: str, argumentos: dict) -> dict:
    """Despacho real de herramientas por nombre."""
    if nombre == "consultar_cotizacion":
        return consultar_cotizacion(str(argumentos.get("folio", "")))
    if nombre == "buscar_pregunta_frecuente":
        return buscar_pregunta_frecuente(str(argumentos.get("pregunta", "")))
    return {"error": f"Herramienta desconocida: {nombre}"}
