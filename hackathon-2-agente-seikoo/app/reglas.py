"""Reglas fijas del agente Seikoo por WhatsApp.

Estas respuestas NO pasan por el LLM: son mensajes fijos, deterministas,
y tienen prioridad sobre cualquier generación. Es un requisito del reto:
urgencia, escalamiento y saludo siempre responden igual.
"""
from __future__ import annotations

import re
import unicodedata


def _norm(texto: str) -> str:
    texto = texto.strip().lower()
    texto = "".join(
        c for c in unicodedata.normalize("NFD", texto)
        if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"\s+", " ", texto)


# --- Mensajes fijos -------------------------------------------------------

SALUDO = (
    "¡Hola! 👋 Soy el asistente de Seikoo Grupo de Consultorías. "
    "Puedo ayudarte con el estatus de tu cotización (dime tu folio, "
    "por ejemplo COT-SKO-86-2026), con preguntas frecuentes sobre "
    "nuestros cursos, estudios y normas, o conectarte con un asesor. "
    "¿En qué te ayudo?"
)

ESCALAMIENTO = (
    "Claro, te conecto con un asesor de Seikoo. Un asesor te atenderá "
    "en horario de oficina (lunes a viernes, 9:00 a 18:00 h, hora del "
    "centro de México). Por favor cuéntame brevemente tu caso para "
    "que el asesor llegue con contexto. 🙏"
)

URGENCIA = (
    "⚠️ PRIORIDAD: Entendemos que reportas una situación grave o "
    "urgente. Por favor, si hay riesgo para personas, llama de inmediato "
    "a los servicios de emergencia (911 en México) y sigue tu plan "
    "interno de emergencias. Un asesor de Seikoo te contactará con "
    "prioridad en horario de oficina. Si puedes, describe brevemente "
    "qué ocurrió y en qué planta o sitio."
)

MENSAJE_ERROR_GENERICO = (
    "Lo siento, tuvimos un problema al procesar tu mensaje. "
    "Por favor inténtalo de nuevo en unos minutos o escribe "
    "\"asesor\" para hablar con un asesor de Seikoo."
)

# --- Detección -------------------------------------------------------------

_SALUDOS = {
    "hola", "buenos dias", "buenas tardes", "buenas noches",
    "buen dia", "que tal", "hola seikoo", "saludos",
}
_PALABRAS_ESCALAMIENTO = (
    "asesor", "humano", "persona real", "hablar con alguien",
    "quiero hablar", "atencion personal", "agente humano",
    "me atiendes tu", "pasame con", "comunicame con",
)
_PALABRAS_URGENCIA = (
    "accidente", "emergencia", "grave", "lesion", "lesionado",
    "herido", "heridos", "explosion", "incendio", "derrame",
    "ayuda urgente", "urgente", "fallecido", "muerte",
    "intoxicado", "intoxicacion", "colapso", "derrumbe",
)


def es_saludo(texto: str) -> bool:
    n = _norm(texto)
    if n in _SALUDOS:
        return True
    # Saludos cortos al inicio del mensaje ("Hola, quiero saber...")
    if n.startswith("hola") and len(n.split()) <= 3:
        return True
    return n in {"hola!", "buenos dias!", "buenas tardes!", "buenas noches!"}


def es_escalamiento(texto: str) -> bool:
    n = _norm(texto)
    return any(p in n for p in _PALABRAS_ESCALAMIENTO)


def es_urgencia(texto: str) -> bool:
    n = _norm(texto)
    if "ayuda urgente" in n or "es urgente" in n:
        return True
    return any(p in n for p in _PALABRAS_URGENCIA)


def clasificar(texto: str) -> str | None:
    """Devuelve 'urgencia' | 'escalamiento' | 'saludo' | None.

    Orden de prioridad: urgencia > escalamiento > saludo.
    """
    if es_urgencia(texto):
        return "urgencia"
    if es_escalamiento(texto):
        return "escalamiento"
    if es_saludo(texto):
        return "saludo"
    return None


def mensaje_fijo(tipo: str) -> str:
    return {"urgencia": URGENCIA, "escalamiento": ESCALAMIENTO,
            "saludo": SALUDO}[tipo]
