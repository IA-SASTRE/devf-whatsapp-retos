"""Catálogo de pedidos de ejemplo y consulta de estado.

Challenge 1 — Asistente de Estatus de Pedidos
DEV.F · Módulo 2: Automatización Inteligente con WhatsApp
Alumno: Eduardo Sastre Flores — Seikoo Grupo de Consultorías (México)

Los datos son FICTICIOS y viven en ``data/pedidos_ejemplo.json``.
Estados posibles: ``enviado``, ``en tránsito``, ``entregado`` o
``no existe`` (número inválido o inexistente).
"""

from __future__ import annotations

import json
import os
import re

ESTADOS_VALIDOS = ("enviado", "en tránsito", "entregado", "no existe")

# Formato esperado de los números de ejemplo: PED-1001, PED-1002, ...
_PATRON_NUMERO = re.compile(r"^PED-\d{4}$")


def _ruta_datos() -> str:
    return os.path.join(os.path.dirname(__file__), "data", "pedidos_ejemplo.json")


def cargar_pedidos(ruta: str | None = None) -> dict[str, dict]:
    """Carga el JSON de ejemplo y devuelve {numero_normalizado: pedido}."""
    ruta = ruta or _ruta_datos()
    with open(ruta, encoding="utf-8") as f:
        datos = json.load(f)
    pedidos = {}
    for pedido in datos["pedidos"]:
        pedidos[normalizar_numero(pedido["numero"])] = pedido
    return pedidos


def normalizar_numero(numero: object) -> str:
    """Normaliza un número de pedido: strip + upper. No inventa números."""
    if numero is None:
        return ""
    return str(numero).strip().upper()


def numero_valido(numero: object) -> bool:
    """True solo si el número tiene el formato PED-NNNN."""
    return bool(_PATRON_NUMERO.match(normalizar_numero(numero)))


def get_estado_pedido(numero_pedido: object, ruta: str | None = None) -> dict:
    """Devuelve el pedido con su estado.

    - Número válido y existente: dict del pedido con su estado real
      (``enviado`` / ``en tránsito`` / ``entregado``).
    - Número inválido o inexistente: ``{"numero": ..., "estado": "no existe"}``.
    Nunca inventa un estado ni un número: si no está en el catálogo,
    el estado es ``no existe``.
    """
    numero = normalizar_numero(numero_pedido)
    if not numero_valido(numero):
        return {"numero": numero, "estado": "no existe"}
    pedidos = cargar_pedidos(ruta)
    pedido = pedidos.get(numero)
    if pedido is None:
        return {"numero": numero, "estado": "no existe"}
    return dict(pedido)
