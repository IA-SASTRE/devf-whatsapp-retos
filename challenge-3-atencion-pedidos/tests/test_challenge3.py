"""Tests del Challenge 3 — Agente de Atención a Pedidos.

Se ejecutan en local con pytest y el LLM SIMULADO (SimulatedLLM): no hay
WhatsApp/Meta/Ollama en vivo. El despacho de herramientas sí es real:
el agente ejecuta consultar_pedido / buscar_pregunta_frecuente contra
los JSON locales y devuelve el resultado al modelo antes de responder.
"""
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agente import (  # noqa: E402
    MENSAJE_ERROR_GENERICO,
    errores_procesamiento,
    locks,
    procesar_mensaje,
)
from herramientas import buscar_pregunta_frecuente, consultar_pedido  # noqa: E402
from llm_client import SimulatedLLM  # noqa: E402
from memoria import ConversationMemory  # noqa: E402

LLM = SimulatedLLM()


# ---------------------------------------------------------------------------
# Herramienta 1: consultar_pedido con dato real
# ---------------------------------------------------------------------------

def test_consultar_pedido_existente_dato_real():
    pedido = consultar_pedido("PED-1002")
    assert pedido["estado"] == "en tránsito"
    assert pedido["cliente"] == "Cliente Ejemplo 2"
    assert pedido["total"] == 1299.0
    assert "Tenis deportivos talla 27" in pedido["articulos"]


def test_consultar_pedido_inexistente_no_inventa_estado():
    assert consultar_pedido("PED-9999") == {"numero": "PED-9999", "estado": "no existe"}
    assert consultar_pedido("1001")["estado"] == "no existe"  # formato inválido


# ---------------------------------------------------------------------------
# Herramienta 2: buscar_pregunta_frecuente
# ---------------------------------------------------------------------------

def test_buscar_faq_envios():
    resultado = buscar_pregunta_frecuente("¿Cuánto tarda en llegar mi envío?")
    assert resultado["encontrada"] is True
    assert "2 a 5 días hábiles" in resultado["respuesta"]


def test_buscar_faq_devoluciones():
    resultado = buscar_pregunta_frecuente("¿Cómo puedo devolver un producto?")
    assert resultado["encontrada"] is True
    assert "30 días" in resultado["respuesta"]


def test_buscar_faq_sin_coincidencia():
    resultado = buscar_pregunta_frecuente("¿Cuál es el clima en Marte?")
    assert resultado["encontrada"] is False


# ---------------------------------------------------------------------------
# Reglas fijas (sin Llama)
# ---------------------------------------------------------------------------

def test_cargo_duplicado_urgencia_fija():
    respuesta = procesar_mensaje("521550000001", "Me cobraron dos veces en mi tarjeta", llm=LLM)
    assert "prioritario" in respuesta
    assert "asesor de pagos" in respuesta


def test_cargo_no_reconocido_tambien_es_urgencia():
    respuesta = procesar_mensaje("521550000002", "Hay un cargo no reconocido en mi cuenta", llm=LLM)
    assert "prioritario" in respuesta


def test_escalamiento_a_persona():
    respuesta = procesar_mensaje("521550000003", "Quiero hablar con una persona", llm=LLM)
    assert "una persona" in respuesta or "asesor" in respuesta


def test_saludo_fijo():
    respuesta = procesar_mensaje("521550000004", "Hola", llm=LLM)
    assert respuesta.startswith("¡Hola!")
    assert "PED-XXXX" in respuesta


def test_pedir_numero_si_no_lo_da():
    respuesta = procesar_mensaje("521550000005", "¿Dónde está mi pedido?", llm=LLM)
    assert "PED-XXXX" in respuesta


# ---------------------------------------------------------------------------
# Memoria (recorte a 6) y lock por teléfono
# ---------------------------------------------------------------------------

def test_memoria_recorta_a_ultimos_6():
    memoria = ConversationMemory()
    for i in range(9):
        memoria.add("521550000010", "user" if i % 2 == 0 else "assistant", f"mensaje {i}")
    historial = memoria.get("521550000010")
    assert len(historial) == 6
    assert historial[0]["content"] == "mensaje 3"
    assert historial[-1]["content"] == "mensaje 8"


def test_lock_por_telefono_mismo_objeto_distintos_telefonos():
    assert locks.get_lock("521550000011") is locks.get_lock("521550000011")
    assert locks.get_lock("521550000011") is not locks.get_lock("521550000012")


def test_lock_serializa_mensajes_del_mismo_telefono():
    resultados = []

    def _procesar(i):
        resultados.append(procesar_mensaje("521550000013", "Hola", llm=LLM))

    hilos = [threading.Thread(target=_procesar, args=(i,)) for i in range(5)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert len(resultados) == 5
    assert all(r.startswith("¡Hola!") for r in resultados)


# ---------------------------------------------------------------------------
# Dedupe por wamid
# ---------------------------------------------------------------------------

def test_dedupe_por_wamid():
    primera = procesar_mensaje("521550000014", "Hola", wamid="wamid.DEDUPE1", llm=LLM)
    assert primera.startswith("¡Hola!")
    segunda = procesar_mensaje("521550000014", "Hola", wamid="wamid.DEDUPE1", llm=LLM)
    assert segunda == ""  # duplicado: se ignora, no se reprocesa


# ---------------------------------------------------------------------------
# Flujo completo del agente con herramienta real
# ---------------------------------------------------------------------------

def test_flujo_completo_consulta_pedido_con_herramienta():
    respuesta = procesar_mensaje(
        "521550000015",
        "¿Cuál es el estado de mi pedido PED-1002?",
        wamid="wamid.FLUJO1",
        llm=LLM,
    )
    # El agente ejecutó consultar_pedido de verdad: la respuesta final
    # incluye el estado REAL del catálogo local.
    assert "PED-1002" in respuesta
    assert "en tránsito" in respuesta


def test_flujo_completo_pregunta_frecuente_con_herramienta():
    respuesta = procesar_mensaje(
        "521550000016",
        "¿Cuánto tarda en llegar mi envío?",
        wamid="wamid.FLUJO2",
        llm=LLM,
    )
    assert "2 a 5 días hábiles" in respuesta


def test_flujo_pedido_inexistente_no_inventa():
    respuesta = procesar_mensaje(
        "521550000017",
        "¿Cuál es el estado de mi pedido PED-9999?",
        wamid="wamid.FLUJO3",
        llm=LLM,
    )
    assert "No encontré el pedido PED-9999" in respuesta


# ---------------------------------------------------------------------------
# Errores: el bot nunca se queda mudo
# ---------------------------------------------------------------------------

class _LLMRoto:
    def chat(self, mensajes, herramientas=None):
        raise RuntimeError("modelo caído (simulado)")


def test_error_del_llm_devuelve_mensaje_generico_y_registra_causa():
    antes = len(errores_procesamiento)
    respuesta = procesar_mensaje("521550000018", "¿Cuánto cuesta el envío?", llm=_LLMRoto())
    assert respuesta == MENSAJE_ERROR_GENERICO
    assert len(errores_procesamiento) == antes + 1
    assert "modelo caído" in errores_procesamiento[-1]["causa"]


# ---------------------------------------------------------------------------
# Webhook (TestClient, local)
# ---------------------------------------------------------------------------

def test_webhook_verificacion_y_recepcion():
    import os

    os.environ["WHATSAPP_VERIFY_TOKEN"] = "token-prueba"
    from fastapi.testclient import TestClient

    import webhook

    enviados = []
    webhook.set_sender(lambda telefono, texto: enviados.append((telefono, texto)))
    cliente = TestClient(webhook.app)

    r = cliente.get("/webhook", params={
        "hub.mode": "subscribe",
        "hub.verify_token": "token-prueba",
        "hub.challenge": "abc123",
    })
    assert r.status_code == 200 and r.text == "abc123"

    r = cliente.get("/webhook", params={
        "hub.mode": "subscribe",
        "hub.verify_token": "token-incorrecto",
        "hub.challenge": "abc123",
    })
    assert r.status_code == 403

    payload = {"entry": [{"changes": [{"value": {"messages": [
        {"type": "text", "from": "521550000019", "id": "wamid.WEB1",
         "text": {"body": "Hola"}}
    ]}}]}]}
    r = cliente.post("/webhook", json=payload)
    assert r.status_code == 200
    assert enviados and enviados[0][0] == "521550000019"
    assert enviados[0][1].startswith("¡Hola!")
