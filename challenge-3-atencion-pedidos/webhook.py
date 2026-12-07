"""Webhook de WhatsApp (FastAPI) — Challenge 3.

DEV.F · Automatización Inteligente con WhatsApp · Módulo 2

* ``GET /webhook``: verificación de Meta (``hub.mode=subscribe``,
  ``hub.verify_token`` contra ``WHATSAPP_VERIFY_TOKEN`` y
  ``hub.challenge``). Sin token configurado, la verificación falla limpio.
* ``POST /webhook``: recepción de notificaciones de WhatsApp. Extrae los
  mensajes entrantes, ignora ``wamid`` duplicados (el dedupe vive en
  ``agente.procesar_mensaje``) y procesa cada mensaje en
  ``BackgroundTasks`` para responder 200 de inmediato a Meta.
* La función de envío es inyectable (``set_sender``): por defecto solo
  registra el envío en el log (no hay credenciales reales de Meta en esta
  máquina); en tests se inyecta un capturador. Para envío real, inyectar
  una función que llame a la Graph API de WhatsApp con
  ``WHATSAPP_TOKEN`` y ``WHATSAPP_PHONE_NUMBER_ID``.
"""
from __future__ import annotations

import logging
import os
from typing import Callable, Optional

from fastapi import BackgroundTasks, FastAPI, Query, Request
from fastapi.responses import PlainTextResponse

from agente import procesar_mensaje

logger = logging.getLogger(__name__)

# Función de envío inyectable: enviar(telefono, texto) -> None.
# Por defecto: solo log (sin credenciales reales de Meta/WhatsApp).
def _envio_por_defecto(telefono: str, texto: str) -> None:
    logger.info("[webhook] envío (simulado, sin Meta en vivo) a %s: %s", telefono, texto[:200])


_enviar: Callable[[str, str], None] = _envio_por_defecto


def set_sender(funcion: Callable[[str, str], None]) -> None:
    """Inyecta la función real de envío (Graph API) o un capturador de tests."""
    global _enviar
    _enviar = funcion


def _procesar_y_enviar(telefono: str, texto: str, wamid: Optional[str]) -> None:
    respuesta = procesar_mensaje(telefono, texto, wamid=wamid)
    if respuesta:  # "" = wamid duplicado: no se reenvía nada
        _enviar(telefono, respuesta)


def extraer_mensajes(payload: dict) -> list:
    """Extrae [(telefono, texto, wamid)] de un payload de WhatsApp Cloud API."""
    mensajes = []
    for entry in payload.get("entry", []) or []:
        for change in entry.get("changes", []) or []:
            value = change.get("value", {}) or {}
            for msg in value.get("messages", []) or []:
                if msg.get("type") != "text":
                    continue
                texto = (msg.get("text") or {}).get("body", "")
                mensajes.append((msg.get("from", ""), texto, msg.get("id")))
    return mensajes


app = FastAPI(title="Challenge 3 — Agente de Atención a Pedidos (WhatsApp)")


@app.get("/webhook")
def verificar_webhook(
    hub_mode: Optional[str] = Query(None, alias="hub.mode"),
    hub_verify_token: Optional[str] = Query(None, alias="hub.verify_token"),
    hub_challenge: Optional[str] = Query(None, alias="hub.challenge"),
):
    """Verificación de Meta: devuelve el challenge solo si el token coincide."""
    token_esperado = os.getenv("WHATSAPP_VERIFY_TOKEN", "")
    if hub_mode == "subscribe" and token_esperado and hub_verify_token == token_esperado:
        return PlainTextResponse(hub_challenge or "")
    return PlainTextResponse("Forbidden", status_code=403)


@app.post("/webhook")
async def recibir_webhook(request: Request, background_tasks: BackgroundTasks):
    """Recepción: 200 inmediato; el procesamiento va en BackgroundTasks."""
    payload = await request.json()
    for telefono, texto, wamid in extraer_mensajes(payload):
        background_tasks.add_task(_procesar_y_enviar, telefono, texto, wamid)
    return {"status": "ok"}
