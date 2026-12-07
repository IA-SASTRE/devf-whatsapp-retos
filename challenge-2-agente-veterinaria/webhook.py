"""Webhook de WhatsApp (Meta Cloud API) — FastAPI.

Challenge 2 — DEV.F · Automatización Inteligente con WhatsApp
Módulo 2: Diseño de agentes conversacionales.

Endpoints
---------
* ``GET /webhook``: verificación de Meta (``hub.mode=subscribe``,
  ``hub.verify_token`` contra ``WHATSAPP_VERIFY_TOKEN`` y
  ``hub.challenge``).
* ``POST /webhook``: recibe mensajes entrantes, ignora reenvíos con el
  mismo ``wamid`` (dedupe, en el agente) y procesa en segundo plano con
  ``BackgroundTasks`` para responder a Meta en < 1 s.

Envío de respuestas: función ``enviar_mensaje_whatsapp`` (usa
``WHATSAPP_TOKEN`` y ``WHATSAPP_PHONE_NUMBER_ID`` contra
``graph.facebook.com``). La función de envío es INYECTABLE
(``app.state.enviar_mensaje``) para que los tests la sustituyan por un
doble sin tocar la red. Sin token configurado, el envío falla limpio con
``WhatsAppError`` y el error queda registrado en ``errores_procesamiento``.

En esta máquina NO hay credenciales reales de Meta/WhatsApp: el webhook
solo se ha probado localmente con ``TestClient`` y un envío inyectado.
"""
from __future__ import annotations

import os
from typing import Any, Callable, Dict, Optional

import httpx
from fastapi import BackgroundTasks, FastAPI, Query, Request
from fastapi.responses import PlainTextResponse

from agente import AgenteVeterinaria, errores_procesamiento, _registrar_error
from reglas import MENSAJE_ERROR_GENERICO

GRAPH_API_URL = "https://graph.facebook.com/v21.0"


class WhatsAppError(Exception):
    """Falla al enviar un mensaje por la API de WhatsApp."""


def enviar_mensaje_whatsapp(
    telefono: str, texto: str, token: Optional[str] = None,
    phone_number_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Envía un mensaje de texto por la Cloud API de WhatsApp.

    Lee ``WHATSAPP_TOKEN`` y ``WHATSAPP_PHONE_NUMBER_ID`` del entorno si no
    se pasan como argumentos. Sin token, falla limpio.
    """
    token = token or os.getenv("WHATSAPP_TOKEN")
    phone_number_id = phone_number_id or os.getenv("WHATSAPP_PHONE_NUMBER_ID")
    if not token or not phone_number_id:
        raise WhatsAppError(
            "Sin credenciales de WhatsApp: define WHATSAPP_TOKEN y "
            "WHATSAPP_PHONE_NUMBER_ID."
        )
    try:
        resp = httpx.post(
            f"{GRAPH_API_URL}/{phone_number_id}/messages",
            headers={"Authorization": f"Bearer {token}",
                     "Content-Type": "application/json"},
            json={"messaging_product": "whatsapp", "to": telefono,
                  "type": "text", "text": {"body": texto}},
            timeout=30,
        )
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise WhatsAppError(f"Fallo al enviar a WhatsApp: {exc}") from exc
    return resp.json()


def crear_app(
    agente: Optional[AgenteVeterinaria] = None,
    enviar: Optional[Callable[[str, str], Dict[str, Any]]] = None,
) -> FastAPI:
    """Crea la app FastAPI. ``enviar`` permite inyectar el envío (tests)."""
    app = FastAPI(title="Agente Veterinaria Huellitas — Challenge 2")
    app.state.agente = agente if agente is not None else AgenteVeterinaria()
    app.state.enviar_mensaje = enviar or enviar_mensaje_whatsapp
    # WAMIDs ya recibidos: un reenvío de WhatsApp con el mismo wamid se
    # ignora por completo (no se procesa ni se vuelve a enviar).
    app.state.wamids_vistos: set = set()

    # ------------------------------------------------------------------
    @app.get("/webhook")
    def verificar_webhook(
        hub_mode: Optional[str] = Query(None, alias="hub.mode"),
        hub_verify_token: Optional[str] = Query(None, alias="hub.verify_token"),
        hub_challenge: Optional[str] = Query(None, alias="hub.challenge"),
    ):
        """Verificación del webhook por parte de Meta."""
        esperado = os.getenv("WHATSAPP_VERIFY_TOKEN", "")
        if (hub_mode == "subscribe" and hub_verify_token
                and hub_verify_token == esperado):
            return PlainTextResponse(hub_challenge or "", status_code=200)
        return PlainTextResponse("Token de verificación inválido",
                                 status_code=403)

    # ------------------------------------------------------------------
    def _procesar_y_responder(telefono: str, texto: str, wamid: str) -> None:
        """Tarea en segundo plano: procesa y envía la respuesta."""
        agente_local: AgenteVeterinaria = app.state.agente
        try:
            respuesta = agente_local.procesar_mensaje(telefono, texto, wamid=wamid)
        except Exception as exc:  # noqa: BLE001 - nunca quedarse mudo
            _registrar_error(telefono, "whatsapp",
                             f"{type(exc).__name__}: {exc}")
            respuesta = MENSAJE_ERROR_GENERICO
        try:
            app.state.enviar_mensaje(telefono, respuesta)
        except Exception as exc:  # noqa: BLE001 - registrar, no propagar
            _registrar_error(telefono, "whatsapp",
                             f"Envío fallido: {type(exc).__name__}: {exc}")

    # ------------------------------------------------------------------
    @app.post("/webhook")
    async def recibir_webhook(request: Request, background: BackgroundTasks):
        """Recibe notificaciones de mensajes entrantes de WhatsApp."""
        payload = await request.json()
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                for mensaje in value.get("messages", []):
                    if mensaje.get("type") != "text":
                        continue
                    telefono = mensaje.get("from", "")
                    texto = mensaje.get("text", {}).get("body", "")
                    wamid = mensaje.get("id", "")
                    if not telefono or not texto:
                        continue
                    # Dedupe: ignorar reenvíos con el mismo wamid.
                    if wamid and wamid in app.state.wamids_vistos:
                        continue
                    if wamid:
                        app.state.wamids_vistos.add(wamid)
                    # El procesamiento va a segundo plano para responder
                    # rápido a Meta (el agente también hace dedupe por wamid).
                    background.add_task(_procesar_y_responder,
                                        telefono, texto, wamid)
        return {"status": "ok"}

    @app.get("/salud")
    def salud():
        """Salud del servicio + errores de procesamiento registrados."""
        return {"status": "ok",
                "errores_procesamiento": errores_procesamiento}

    return app


app = crear_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("webhook:app", host="0.0.0.0", port=8000, reload=False)
