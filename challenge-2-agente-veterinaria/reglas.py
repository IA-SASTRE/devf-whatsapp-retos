"""Reglas fijas del agente de la veterinaria — SIN pasar por Llama.

Challenge 2 — DEV.F · Automatización Inteligente con WhatsApp
Módulo 2: Diseño de agentes conversacionales.

Estas tres reglas se evalúan con funciones puras, ANTES de llamar al LLM.
Son deterministas y no dependen de ningún modelo, por lo que no pueden
fallar por un error de Llama Stack / Ollama:

* Urgencia médica: el usuario describe un problema de salud de su mascota.
* Escalamiento: el usuario pide hablar con una persona.
* Saludo: el mensaje es solo un saludo.

El orden de prioridad en ``agente.py`` es: urgencia > escalamiento > saludo.
"""
from __future__ import annotations

import re
import unicodedata

# ---------------------------------------------------------------------------
# Mensajes fijos (constantes)
# ---------------------------------------------------------------------------

MENSAJE_URGENCIA = (
    "⚠️ Esto suena como una urgencia médica para tu mascota. "
    "Por favor, ven de inmediato a la clínica o llama al veterinario de guardia. "
    "Si tu mascota no respira, sangra mucho o se tragó algo peligroso, "
    "no esperes: acude cuanto antes. Estamos en Av. Ejemplo 123, "
    "abiertos de lunes a sábado de 9:00 a 19:00."
)

MENSAJE_ESCALAMIENTO = (
    "Claro, te paso con una persona de nuestro equipo. "
    "Un asesor de la veterinaria te atenderá en cuanto esté disponible. "
    "Si prefieres, también puedes llamarnos directamente al teléfono de la clínica."
)

MENSAJE_SALUDO = (
    "¡Hola! 👋 Soy el asistente virtual de la Veterinaria Huellitas. "
    "¿En qué puedo ayudarte? Puedo agendar citas, resolver dudas sobre "
    "vacunas, desparasitación y cuidados de tu mascota."
)

MENSAJE_ERROR_GENERICO = (
    "Lo siento, en este momento no puedo procesar tu mensaje. "
    "Por favor, inténtalo de nuevo en unos minutos o contacta directamente "
    "a la clínica. Gracias por tu paciencia."
)

# ---------------------------------------------------------------------------
# Normalización de texto
# ---------------------------------------------------------------------------


def _normalizar(texto: str) -> str:
    """Minúsculas, sin tildes y sin signos de puntuación, para comparar."""
    texto = texto.strip().lower()
    texto = "".join(
        c for c in unicodedata.normalize("NFD", texto)
        if unicodedata.category(c) != "Mn"
    )
    texto = re.sub(r"[^a-z0-9\s]", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


# ---------------------------------------------------------------------------
# (a) Urgencia médica
# ---------------------------------------------------------------------------

# Patrones de urgencia (sobre el texto normalizado). Se usan expresiones
# regulares con fronteras de palabra para evitar falsos positivos.
_PATRONES_URGENCIA = [
    r"se trago algo",            # "se tragó algo" / "se tragó una moneda"
    r"trag[oa] (algo|una|un|un objeto|una moneda)",
    r"no respira",
    r"no puede respirar",
    r"sangra",
    r"est[aá] sangrando",
    r"convulsion",
    r"esta convulsionando",
    r"envenen",
    r"comio veneno",
    r"no se mueve",
    r"no despierta",
    r"vomit[oa] sangre",
    r"vomitando sangre",
    r"fractur",
    r"hueso roto",
    r"atropell",
    r"se cayo de",
    r"dificultad para respirar",
    r"no puede caminar",
    r"esta muy mal",
    r"se esta muriendo",
    r"emergencia",
    r"urgencia",
]


def detectar_urgencia_medica(texto: str) -> bool:
    """True si el texto describe un problema de salud urgente de la mascota."""
    normalizado = _normalizar(texto)
    return any(re.search(p, normalizado) for p in _PATRONES_URGENCIA)


# ---------------------------------------------------------------------------
# (b) Escalamiento a una persona
# ---------------------------------------------------------------------------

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
    r"quiero hablar con (una persona|alguien|un asesor|un humano)",
]


def detectar_escalamiento(texto: str) -> bool:
    """True si el usuario pide hablar con una persona."""
    normalizado = _normalizar(texto)
    return any(re.search(p, normalizado) for p in _PATRONES_ESCALAMIENTO)


# ---------------------------------------------------------------------------
# (c) Saludo
# ---------------------------------------------------------------------------

_SALUDOS_EXACTOS = {
    "hola",
    "buenas tardes",
    "buenos dias",
    "buenas noches",
    "buenas",
    "hola buenas tardes",
    "hola buenos dias",
    "hola buenas noches",
    "que tal",
    "que onda",
    "saludos",
}


def detectar_saludo(texto: str) -> bool:
    """True si el mensaje es SOLO un saludo (nada más)."""
    return _normalizar(texto) in _SALUDOS_EXACTOS
