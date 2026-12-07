"""Tests del Challenge 1 — Asistente de Estatus de Pedidos.

Se ejecutan 100 % en local, sin WhatsApp/Meta/Ollama en vivo:
- La búsqueda de pedidos usa data/pedidos_ejemplo.json (ficticio).
- El LLM es SimulatedLLM (determinista, documentado como simulado).
- El envío de WhatsApp se sustituye por un doble (monkeypatch) que
  registra los mensajes sin llamar a Meta.
- El webhook se prueba con TestClient (FastAPI en proceso).
"""

import os
import sys

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("WHATSAPP_VERIFY_TOKEN", "token_prueba")

import webhook as webhook_mod
from llm_client import HISTORIAL, SimulatedLLM, generar_respuesta
from pedidos import get_estado_pedido
from webhook import PROCESSED, app

LLM = SimulatedLLM()


@pytest.fixture(autouse=True)
def _limpiar_estado():
    HISTORIAL.clear()
    webhook_mod.MENSAJES_PROCESADOS.clear()
    PROCESSED.clear()
    yield
    HISTORIAL.clear()
    webhook_mod.MENSAJES_PROCESADOS.clear()
    PROCESSED.clear()


# --- pedidos.py -------------------------------------------------------

def test_buscar_pedido_existente():
    pedido = get_estado_pedido("PED-1002")
    assert pedido["estado"] == "en tránsito"
    assert pedido["cliente"] == "Cliente Ejemplo 2"


def test_buscar_pedido_normaliza_numero():
    # strip + upper: "  ped-1001 " debe encontrar el pedido.
    assert get_estado_pedido("  ped-1001 ").get("estado") == "enviado"


def test_numero_inexistente_devuelve_no_existe():
    assert get_estado_pedido("PED-9999")["estado"] == "no existe"


def test_numero_invalido_devuelve_no_existe():
    assert get_estado_pedido("hola")["estado"] == "no existe"
    assert get_estado_pedido("")["estado"] == "no existe"
    assert get_estado_pedido(None)["estado"] == "no existe"
    assert get_estado_pedido("12345")["estado"] == "no existe"


# --- generar_respuesta -------------------------------------------------

def test_saludo_hola():
    respuesta = generar_respuesta("5215500000001", "hola", llm=LLM)
    assert "Hola" in respuesta
    assert "PED-" in respuesta  # invita a compartir el número de pedido


def test_pedido_en_transito():
    respuesta = generar_respuesta("5215500000001", "¿Cuál es el estatus de mi pedido PED-1002?", llm=LLM)
    assert "PED-1002" in respuesta
    assert "en tránsito" in respuesta


def test_pedido_entregado_mensaje_especial():
    respuesta = generar_respuesta("5215500000001", "¿Ya llegó mi pedido PED-1003?", llm=LLM)
    assert "PED-1003" in respuesta
    assert "entregado" in respuesta.lower()
    assert "Buenas noticias" in respuesta or "🎉" in respuesta


def test_consulta_sin_numero_pide_el_numero():
    respuesta = generar_respuesta("5215500000001", "¿Cuál es el estatus de mi pedido?", llm=LLM)
    assert "PED-" in respuesta
    assert "número" in respuesta.lower()


def test_pedido_no_existe_no_inventa_estado():
    respuesta = generar_respuesta("5215500000001", "Estatus del pedido PED-9999", llm=LLM)
    assert "PED-9999" in respuesta
    assert "No encontré" in respuesta


def test_memoria_por_telefono():
    generar_respuesta("5215500000001", "hola", llm=LLM)
    generar_respuesta("5215500000002", "hola", llm=LLM)
    assert "5215500000001" in HISTORIAL
    assert "5215500000002" in HISTORIAL
    assert len(HISTORIAL["5215500000001"]) == 2  # user + assistant


# --- webhook: verificación ----------------------------------------------

def test_webhook_verify_token_correcto():
    client = TestClient(app)
    r = client.get("/webhook", params={
        "hub.mode": "subscribe",
        "hub.verify_token": "token_prueba",
        "hub.challenge": "reto123",
    })
    assert r.status_code == 200
    assert r.text == "reto123"


def test_webhook_verify_token_incorrecto():
    client = TestClient(app)
    r = client.get("/webhook", params={
        "hub.mode": "subscribe",
        "hub.verify_token": "token_equivocado",
        "hub.challenge": "reto123",
    })
    assert r.status_code == 403


# --- webhook: recepción + dedupe -----------------------------------------

def _payload_whatsapp(wamid, telefono="5215500000001", texto="¿Estatus del pedido PED-1005?"):
    return {"entry": [{"changes": [{"value": {
        "messages": [{"id": wamid, "from": telefono, "type": "text",
                      "text": {"body": texto}}]}}]}]}


def test_webhook_receive_200_y_procesa_en_background(monkeypatch):
    enviados = []
    monkeypatch.setattr(webhook_mod, "enviar_mensaje_whatsapp",
                        lambda telefono, texto: enviados.append((telefono, texto)) or {"ok": True})
    client = TestClient(app)
    r = client.post("/webhook", json=_payload_whatsapp("wamid.TEST1"))
    assert r.status_code == 200
    # TestClient ejecuta las BackgroundTasks antes de devolver la respuesta.
    assert len(PROCESSED) == 1
    assert PROCESSED[0]["respuesta"] and "PED-1005" in PROCESSED[0]["respuesta"]
    assert "en tránsito" in PROCESSED[0]["respuesta"]
    assert enviados and enviados[0][0] == "5215500000001"


def test_webhook_dedupe_mismo_wamid(monkeypatch):
    enviados = []
    monkeypatch.setattr(webhook_mod, "enviar_mensaje_whatsapp",
                        lambda telefono, texto: enviados.append((telefono, texto)) or {"ok": True})
    client = TestClient(app)
    payload = _payload_whatsapp("wamid.DUP1")
    assert client.post("/webhook", json=payload).status_code == 200
    assert client.post("/webhook", json=payload).status_code == 200
    assert len(PROCESSED) == 1  # el duplicado se ignoró
    assert len(enviados) == 1
