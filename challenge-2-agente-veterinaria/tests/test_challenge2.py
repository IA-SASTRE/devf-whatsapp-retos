"""Tests del Challenge 2 — Agente de una Veterinaria.

Se ejecutan solo localmente, sin WhatsApp/Meta/Ollama en vivo:
el LLM real se sustituye por SimulatedLLM o por dobles de prueba.
"""
import sys
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agente import AgenteVeterinaria, errores_procesamiento  # noqa: E402
from llm_client import LLM, SimulatedLLM  # noqa: E402
from memoria import ConversationMemory, LockManager  # noqa: E402
from reglas import (  # noqa: E402
    MENSAJE_ERROR_GENERICO,
    MENSAJE_ESCALAMIENTO,
    MENSAJE_SALUDO,
    MENSAJE_URGENCIA,
    detectar_escalamiento,
    detectar_saludo,
    detectar_urgencia_medica,
)
from webhook import crear_app  # noqa: E402

TEL = "5215500000001"  # número ficticio, solo para pruebas
TEL2 = "5215500000002"


@pytest.fixture(autouse=True)
def limpiar_errores():
    errores_procesamiento.clear()
    yield
    errores_procesamiento.clear()


# ---------------------------------------------------------------------------
# Memoria: recorte del historial a 6 mensajes
# ---------------------------------------------------------------------------

def test_historial_se_recorta_a_6_mensajes():
    memoria = ConversationMemory()
    for i in range(10):
        memoria.add(TEL, "user" if i % 2 == 0 else "assistant", f"mensaje {i}")
    historial = memoria.get(TEL)
    assert len(historial) == 6
    assert historial[0]["content"] == "mensaje 4"
    assert historial[-1]["content"] == "mensaje 9"


def test_historiales_independientes_por_telefono():
    memoria = ConversationMemory()
    memoria.add(TEL, "user", "hola desde TEL")
    memoria.add(TEL2, "user", "hola desde TEL2")
    assert memoria.get(TEL)[0]["content"] == "hola desde TEL"
    assert memoria.get(TEL2)[0]["content"] == "hola desde TEL2"
    assert memoria.get("5215500000003") == []


# ---------------------------------------------------------------------------
# Reglas fijas (sin LLM)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("texto", [
    "Mi perro se tragó algo",
    "Mi gato no respira",
    "¡Ayuda! Mi perro sangra mucho",
    "Se tragó una moneda",
    "Mi perrita está convulsionando",
    "Creo que comió veneno",
])
def test_urgencia_medica(texto):
    assert detectar_urgencia_medica(texto) is True


@pytest.mark.parametrize("texto", [
    "Quiero agendar una cita",
    "¿Cuánto cuesta la consulta?",
    "Mi perro está bien, solo pregunto por vacunas",
])
def test_no_urgencia_medica(texto):
    assert detectar_urgencia_medica(texto) is False


@pytest.mark.parametrize("texto", [
    "Quiero hablar con una persona",
    "Pásame con un asesor",
    "¿Hay algún humano disponible?",
    "Necesito hablar con alguien real",
])
def test_escalamiento(texto):
    assert detectar_escalamiento(texto) is True


def test_no_escalamiento():
    assert detectar_escalamiento("¿Tienen vacunas para gatos?") is False


@pytest.mark.parametrize("texto", [
    "Hola", "hola", "Buenas tardes", "buenos días", "Buenas noches",
])
def test_saludo(texto):
    assert detectar_saludo(texto) is True


@pytest.mark.parametrize("texto", [
    "Hola, quiero agendar una cita",
    "Hola, ¿cuánto cuesta la vacuna?",
    "Buenas tardes, mi perro no respira",
])
def test_no_saludo_cuando_hay_mas_contenido(texto):
    assert detectar_saludo(texto) is False


# ---------------------------------------------------------------------------
# Agente: reglas primero, mensaje fijo, y prioridad urgencia > escalamiento
# ---------------------------------------------------------------------------

def test_agente_responde_urgencia_con_mensaje_fijo():
    agente = AgenteVeterinaria(llm=SimulatedLLM())
    respuesta = agente.procesar_mensaje(TEL, "Mi perro se tragó algo")
    assert respuesta == MENSAJE_URGENCIA


def test_agente_responde_escalamiento_con_mensaje_fijo():
    agente = AgenteVeterinaria(llm=SimulatedLLM())
    respuesta = agente.procesar_mensaje(TEL, "Quiero hablar con una persona")
    assert respuesta == MENSAJE_ESCALAMIENTO


def test_agente_responde_saludo_con_mensaje_fijo():
    agente = AgenteVeterinaria(llm=SimulatedLLM())
    respuesta = agente.procesar_mensaje(TEL, "Hola")
    assert respuesta == MENSAJE_SALUDO


def test_urgencia_tiene_prioridad_sobre_saludo():
    agente = AgenteVeterinaria(llm=SimulatedLLM())
    respuesta = agente.procesar_mensaje(TEL, "Buenas tardes, mi perro sangra")
    assert respuesta == MENSAJE_URGENCIA


def test_agente_recuerda_contexto_en_turnos_siguientes():
    """El agente recuerda nombre/raza de la mascota en turnos siguientes."""
    agente = AgenteVeterinaria(llm=SimulatedLLM())
    agente.procesar_mensaje(TEL, "Mi perro se llama Max, es un labrador")
    respuesta = agente.procesar_mensaje(TEL, "Quiero una cita para él")
    assert "Max" in respuesta or "labrador" in respuesta.lower()


# ---------------------------------------------------------------------------
# Lock por teléfono
# ---------------------------------------------------------------------------

def test_mismo_telefono_mismo_lock_y_distinto_telefono_distinto_lock():
    manager = LockManager()
    assert manager.get_lock(TEL) is manager.get_lock(TEL)
    assert manager.get_lock(TEL) is not manager.get_lock(TEL2)


def test_procesamiento_serializado_por_telefono():
    """Dos mensajes del mismo teléfono no se procesan en paralelo."""
    entrando, saliendo, dentro = [], [], []

    class LLMLento(LLM):
        def generar(self, mensajes):
            dentro.append(len(dentro))
            time.sleep(0.05)
            return "respuesta lenta"

    agente = AgenteVeterinaria(llm=LLMLento())
    resultados = {}

    def procesar(i):
        resultados[i] = agente.procesar_mensaje(TEL, f"mensaje {i}")

    hilos = [threading.Thread(target=procesar, args=(i,)) for i in range(2)]
    t0 = time.time()
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    duracion = time.time() - t0

    # Si corrieran en paralelo tardarían ~0.05 s; en serie, ~0.10 s.
    assert duracion >= 0.09
    assert len(dentro) == 2
    assert set(resultados.values()) == {"respuesta lenta"}


def test_procesamiento_paralelo_entre_telefonos_distintos():
    """Teléfonos distintos NO se bloquean entre sí."""

    class LLMLento(LLM):
        def generar(self, mensajes):
            time.sleep(0.05)
            return "ok"

    agente = AgenteVeterinaria(llm=LLMLento())
    t0 = time.time()
    hilos = [threading.Thread(target=agente.procesar_mensaje,
                              args=(tel, "mensaje"))
             for tel in (TEL, TEL2)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert time.time() - t0 < 0.09


# ---------------------------------------------------------------------------
# Dedupe por wamid
# ---------------------------------------------------------------------------

def test_dedupe_por_wamid_no_reprocesa():
    llamadas = []

    class LLMContador(LLM):
        def generar(self, mensajes):
            llamadas.append(1)
            return "respuesta única"

    agente = AgenteVeterinaria(llm=LLMContador())
    r1 = agente.procesar_mensaje(TEL, "Quiero una cita", wamid="wamid_123")
    r2 = agente.procesar_mensaje(TEL, "Quiero una cita", wamid="wamid_123")
    assert r1 == r2 == "respuesta única"
    assert len(llamadas) == 1  # el segundo envío no volvió a llamar al LLM


def test_wamid_distinto_si_reprocesa():
    agente = AgenteVeterinaria(llm=SimulatedLLM())
    r1 = agente.procesar_mensaje(TEL, "Hola", wamid="wamid_1")
    r2 = agente.procesar_mensaje(TEL, "Hola", wamid="wamid_2")
    assert r1 == r2 == MENSAJE_SALUDO


# ---------------------------------------------------------------------------
# Error genérico cuando el LLM falla + registro en errores_procesamiento
# ---------------------------------------------------------------------------

class LLMRoto(LLM):
    def generar(self, mensajes):
        raise RuntimeError("conexión con Ollama rechazada (simulado)")


def test_error_generico_cuando_llm_falla_y_se_registra():
    agente = AgenteVeterinaria(llm=LLMRoto())
    respuesta = agente.procesar_mensaje(TEL, "Quiero agendar una cita")
    assert respuesta == MENSAJE_ERROR_GENERICO
    assert len(errores_procesamiento) == 1
    registro = errores_procesamiento[0]
    assert registro["telefono"] == TEL
    assert registro["causa"] in ("llama_stack", "ollama", "interna")
    assert "timestamp" in registro
    assert registro["detalle"]  # la causa queda registrada


def test_reglas_siguen_funcionando_si_llm_falla():
    """Las reglas fijas no pasan por el LLM: funcionan aunque falle."""
    agente = AgenteVeterinaria(llm=LLMRoto())
    assert agente.procesar_mensaje(TEL, "Hola") == MENSAJE_SALUDO
    assert agente.procesar_mensaje(TEL, "Mi perro sangra") == MENSAJE_URGENCIA
    assert errores_procesamiento == []


# ---------------------------------------------------------------------------
# Webhook (local, con TestClient y envío inyectado)
# ---------------------------------------------------------------------------

def _payload_whatsapp(telefono, texto, wamid):
    return {
        "entry": [{
            "changes": [{
                "value": {
                    "messages": [{
                        "from": telefono, "id": wamid, "type": "text",
                        "text": {"body": texto},
                    }]
                }
            }]
        }]
    }


def test_webhook_verificacion_ok(monkeypatch):
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "token_secreto_ficticio")
    client = TestClient(crear_app())
    resp = client.get("/webhook", params={
        "hub.mode": "subscribe",
        "hub.verify_token": "token_secreto_ficticio",
        "hub.challenge": "12345",
    })
    assert resp.status_code == 200
    assert resp.text == "12345"


def test_webhook_verificacion_rechaza_token_incorrecto(monkeypatch):
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "token_secreto_ficticio")
    client = TestClient(crear_app())
    resp = client.get("/webhook", params={
        "hub.mode": "subscribe",
        "hub.verify_token": "token_incorrecto",
        "hub.challenge": "12345",
    })
    assert resp.status_code == 403


def test_webhook_procesa_mensaje_y_envia_respuesta():
    enviados = []

    def enviar_falso(telefono, texto):
        enviados.append((telefono, texto))
        return {"messages": [{"id": "wamid_enviado_ficticio"}]}

    agente = AgenteVeterinaria(llm=SimulatedLLM())
    client = TestClient(crear_app(agente=agente, enviar=enviar_falso))
    resp = client.post("/webhook", json=_payload_whatsapp(
        TEL, "Hola", "wamid_test_1"))
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
    assert len(enviados) == 1
    assert enviados[0][0] == TEL
    assert enviados[0][1] == MENSAJE_SALUDO


def test_webhook_ignora_reenvio_con_mismo_wamid():
    enviados = []

    def enviar_falso(telefono, texto):
        enviados.append((telefono, texto))
        return {"messages": [{"id": "wamid_enviado_ficticio"}]}

    agente = AgenteVeterinaria(llm=SimulatedLLM())
    client = TestClient(crear_app(agente=agente, enviar=enviar_falso))
    payload = _payload_whatsapp(TEL, "Hola", "wamid_dup")
    client.post("/webhook", json=payload)
    client.post("/webhook", json=payload)  # reenvío de WhatsApp
    assert len(enviados) == 1
