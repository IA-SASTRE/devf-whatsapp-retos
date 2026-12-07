"""Webhook de WhatsApp Cloud API (FastAPI).

- GET /              -> health ({"status": "ok", "modo": ...}).
- GET /webhook       -> verificación de Meta (hub.mode=subscribe,
                       hub.verify_token, hub.challenge). El token se lee
                       de WHATSAPP_VERIFY_TOKEN; sin él se usa el valor
                       de desarrollo "seikoo-dev-token" (NO es un token
                       real de Meta). Token incorrecto -> 403.
- POST /webhook      -> recepción de mensajes. Dedupe por `wamid`
                       (message id): un wamid ya procesado se ignora.
                       El procesamiento va en BackgroundTasks para
                       responder 200 rápido a Meta; la función de envío
                       es inyectable (`set_sender`) para tests y para
                       cambiar el envío real sin tocar el webhook.

Sin credenciales reales (WHATSAPP_TOKEN, WHATSAPP_PHONE_NUMBER_ID)
el envío real falla limpio; en modo local el envío se registra en
`ENVIOS_SIMULADOS` y se marca como simulado. NUNCA se afirma un envío
real a WhatsApp si no ocurrió.
"""
from __future__ import annotations

import logging
import os
from typing import Any, Callable

import httpx
from fastapi import BackgroundTasks, FastAPI, Query, Request
from fastapi.responses import PlainTextResponse

from .agente import AgenteSeikoo
from .llm_client import SimulatedLLM

logger = logging.getLogger(__name__)

VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", "seikoo-dev-token")
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN", "")
PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")

app = FastAPI(title="Seikoo WhatsApp Agent — Hackathon 2")

# Dedupe por wamid (id de mensaje de WhatsApp). En producción sería
# persistente (base de datos); aquí es en memoria, suficiente para
# la demo y los tests.
_wamids_procesados: set[str] = set()

# Envíos simulados registrados (modo local sin credenciales reales).
ENVIOS_SIMULADOS: list[dict[str, str]] = []

# Función de envío inyectable: f(telefono, texto) -> None.
# Si es None, se usa el envío real (si hay credenciales) o el simulado.
_enviar_fn: Callable[[str, str], None] | None = None


def set_sender(fn: Callable[[str, str], None] | None) -> None:
    """Inyecta la función de envío (tests / envío real)."""
    global _enviar_fn  # noqa: PLW0603 - inyección explícita del reto
    _enviar_fn = fn


def enviar_mensaje_whatsapp(telefono: str, texto: str) -> None:
    """Envía por WhatsApp Cloud API si hay credenciales; si no, simula.

    En modo simulado registra el envío en ENVIOS_SIMULADOS y lo marca
    como tal. Nunca afirma un envío real que no ocurrió.
    """
    if _enviar_fn is not None:
        _enviar_fn(telefono, texto)
        return
    if not WHATSAPP_TOKEN or not PHONE_NUMBER_ID:
        ENVIOS_SIMULADOS.append(
            {"telefono": telefono, "texto": texto, "modo": "simulado"}
        )
        logger.info("Envío SIMULADO a %s: %s", telefono, texto[:80])
        return
    url = (
        f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/messages"
    )
    resp = httpx.post(
        url,
        headers={"Authorization": f"Bearer {WHATSAPP_TOKEN}"},
        json={
            "messaging_product": "whatsapp",
            "to": telefono,
            "type": "text",
            "text": {"body": texto},
        },
        timeout=30.0,
    )
    resp.raise_for_status()


def _extraer_mensajes(payload: dict[str, Any]) -> list[dict[str, str]]:
    """Extrae {wamid, telefono, texto} de un payload de WhatsApp."""
    mensajes: list[dict[str, str]] = []
    for entry in payload.get("entry", []) or []:
        for change in entry.get("changes", []) or []:
            value = change.get("value", {}) or {}
            for msg in value.get("messages", []) or []:
                if msg.get("type") != "text":
                    continue
                body = (msg.get("text") or {}).get("body", "")
                mensajes.append({
                    "wamid": str(msg.get("id", "")),
                    "telefono": str(msg.get("from", "")),
                    "texto": str(body),
                })
    return mensajes


# El agente del webhook: modo simulado por defecto (sin Ollama aquí).
agente_webhook = AgenteSeikoo(llm=SimulatedLLM())


def _procesar_y_responder(telefono: str, texto: str) -> None:
    respuesta = agente_webhook.procesar_mensaje(telefono, texto)
    enviar_mensaje_whatsapp(telefono, respuesta)


@app.get("/")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "servicio": "seikoo-whatsapp-agent",
        "modo": "simulado" if not WHATSAPP_TOKEN else "whatsapp",
    }


@app.get("/webhook")
def verificar_webhook(
    hub_mode: str | None = Query(None, alias="hub.mode"),
    hub_verify_token: str | None = Query(None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(None, alias="hub.challenge"),
):
    if hub_mode == "subscribe" and hub_verify_token == VERIFY_TOKEN:
        return PlainTextResponse(hub_challenge or "", status_code=200)
    return PlainTextResponse("Forbidden", status_code=403)


@app.post("/webhook")
async def recibir_webhook(request: Request, background: BackgroundTasks):
    payload = await request.json()
    mensajes = _extraer_mensajes(payload if isinstance(payload, dict) else {})
    for msg in mensajes:
        wamid = msg["wamid"]
        # Dedupe por wamid: Meta puede reenviar el mismo mensaje.
        if wamid and wamid in _wamids_procesados:
            logger.info("Mensaje duplicado ignorado (wamid=%s)", wamid)
            continue
        if wamid:
            _wamids_procesados.add(wamid)
        background.add_task(
            _procesar_y_responder, msg["telefono"], msg["texto"]
        )
    return {"status": "ok"}


def _reset_estado_pruebas() -> None:
    """Solo para tests: limpia dedupe y envíos simulados."""
    _wamids_procesados.clear()
    ENVIOS_SIMULADOS.clear()
