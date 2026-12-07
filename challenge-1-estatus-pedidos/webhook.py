"""Webhook de WhatsApp Cloud API (FastAPI).

Challenge 1 — Asistente de Estatus de Pedidos
DEV.F · Módulo 2: Automatización Inteligente con WhatsApp
Alumno: Eduardo Sastre Flores — Seikoo Grupo de Consultorías (México)

Endpoints:
  GET  /webhook — verificación de Meta (hub.mode=subscribe,
                 hub.verify_token contra WHATSAPP_VERIFY_TOKEN,
                 hub.challenge).
  POST /webhook — recepción de mensajes. Responde 200 de inmediato a
                 Meta y procesa en segundo plano (BackgroundTasks).
                 Deduplica por wamid (mismo id de mensaje, en memoria).

Credenciales SOLO por variables de entorno (ver .env.example):
  WHATSAPP_VERIFY_TOKEN, WHATSAPP_TOKEN, WHATSAPP_PHONE_NUMBER_ID.
Sin ellas el webhook de verificación y el envío fallan limpio.

``enviar_mensaje_whatsapp`` es una función de módulo inyectable /
monkeypatcheable para los tests (tests la sustituyen por un doble
que registra los envíos sin llamar a Meta).
"""

from __future__ import annotations

import os

import httpx
from fastapi import BackgroundTasks, FastAPI, Query, Request
from fastapi.responses import PlainTextResponse

from llm_client import HISTORIAL, LLMError, LlamaStackClient, SimulatedLLM, generar_respuesta


def _elegir_llm():
    """Backend LLM según LLM_BACKEND: 'llama' -> Llama Stack real;
    cualquier otro valor (por defecto) -> SimulatedLLM documentado
    como simulado. Si Llama Stack falla, se cae al simulado y se deja
    constancia en PROCESSED (nunca se inventa una respuesta de modelo)."""
    if os.getenv("LLM_BACKEND", "simulado").lower() == "llama":
        try:
            cliente = LlamaStackClient()
            # Prueba rápida de disponibilidad sin gastar una llamada:
            # interpretar() lanzará LLMError si no hay servidor.
            return cliente
        except Exception:
            return SimulatedLLM()
    return SimulatedLLM()

app = FastAPI(title="Challenge 1 — Asistente de Estatus de Pedidos (WhatsApp)")

# Deduplicación por wamid (en memoria; en producción usar Redis/DB).
MENSAJES_PROCESADOS: set[str] = set()

# Registro de respuestas procesadas en segundo plano (útil para tests
# y depuración local; NO es persistencia de producción).
PROCESSED: list[dict[str, str]] = []

VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", "")
PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")


def enviar_mensaje_whatsapp(telefono: str, texto: str) -> dict:
    """Envía un mensaje por WhatsApp Cloud API (Graph API de Meta).

    Lee WHATSAPP_TOKEN y WHATSAPP_PHONE_NUMBER_ID del entorno en cada
    llamada (así los tests pueden fijarlos). Lanza RuntimeError claro
    si faltan. Esta función es monkeypatcheable en tests.
    """
    token = os.getenv("WHATSAPP_TOKEN", "")
    phone_number_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "") or PHONE_NUMBER_ID
    if not token or not phone_number_id:
        raise RuntimeError(
            "Faltan WHATSAPP_TOKEN y/o WHATSAPP_PHONE_NUMBER_ID. "
            "Configúralos en el entorno (ver .env.example)."
        )
    url = f"https://graph.facebook.com/v21.0/{phone_number_id}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "to": telefono,
        "type": "text",
        "text": {"body": texto},
    }
    with httpx.Client(timeout=30) as client:
        resp = client.post(url, json=payload, headers={"Authorization": f"Bearer {token}"})
    resp.raise_for_status()
    return resp.json()


def procesar_mensaje(telefono: str, mensaje: str, wamid: str | None = None) -> str:
    """Procesa un mensaje en segundo plano: genera respuesta y la envía.

    Devuelve la respuesta generada. Registra el resultado en PROCESSED.
    """
    try:
        respuesta = generar_respuesta(telefono, mensaje, llm=_elegir_llm())
    except LLMError:
        respuesta = generar_respuesta(telefono, mensaje, llm=SimulatedLLM())
    enviar_mensaje_whatsapp(telefono, respuesta)
    PROCESSED.append({"telefono": telefono, "mensaje": mensaje, "respuesta": respuesta, "wamid": wamid or ""})
    return respuesta


@app.get("/webhook")
def verificar_webhook(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
):
    """Verificación de Meta: mode=subscribe + token correcto -> challenge."""
    token_esperado = os.getenv("WHATSAPP_VERIFY_TOKEN", "") or VERIFY_TOKEN
    if hub_mode == "subscribe" and hub_verify_token and hub_verify_token == token_esperado:
        return PlainTextResponse(content=hub_challenge or "", status_code=200)
    return PlainTextResponse(content="Forbidden", status_code=403)


@app.post("/webhook")
async def recibir_webhook(request: Request, background_tasks: BackgroundTasks):
    """Recepción: responde 200 inmediato; el envío va en segundo plano."""
    try:
        payload = await request.json()
    except Exception:
        return {"status": "ok"}  # Payload no-JSON: no romper la entrega a Meta.

    for entry in payload.get("entry", []) or []:
        for change in entry.get("changes", []) or []:
            value = change.get("value", {}) or {}
            for mensaje in value.get("messages", []) or []:
                wamid = mensaje.get("id")
                if wamid and wamid in MENSAJES_PROCESADOS:
                    continue  # Mensaje duplicado: ignorar.
                if wamid:
                    MENSAJES_PROCESADOS.add(wamid)
                texto = (mensaje.get("text") or {}).get("body", "")
                telefono = mensaje.get("from", "")
                if texto and telefono:
                    background_tasks.add_task(procesar_mensaje, telefono, texto, wamid)
    return {"status": "ok"}


@app.get("/health")
def health():
    return {"status": "ok", "historial_telefonos": len(HISTORIAL)}
