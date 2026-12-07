"""Tests del Hackathon 2 — Agente de WhatsApp Seikoo.

Cobertura exigida por el reto:
- consultar_cotizacion: folio existente e inexistente.
- FAQ: cursos y normas.
- Urgencia grave, escalamiento, saludo.
- Lock por teléfono.
- Dedupe por wamid.
- Flujo del agente con herramienta (folio -> estado real en la respuesta).
- Webhook verify/receive con TestClient (200 y background).

Todo es local y simulado: SimulatedLLM, datos de ejemplo ficticios,
TestClient (sin servidor real ni WhatsApp/Meta/Ollama en vivo).
"""
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient

from app.agente import AgenteSeikoo
from app.herramientas import buscar_pregunta_frecuente, consultar_cotizacion
from app.llm_client import SimulatedLLM
from app.memoria import ConversationMemory, LockManager
from app.webhook import ENVIOS_SIMULADOS, _reset_estado_pruebas, app, set_sender


def _agente() -> AgenteSeikoo:
    return AgenteSeikoo(llm=SimulatedLLM())


# --- Herramientas -----------------------------------------------------------

def test_consultar_cotizacion_existente():
    r = consultar_cotizacion("COT-SKO-86-2026")
    assert r["encontrada"] is True
    assert r["folio"] == "COT-SKO-86-2026"
    assert r["estatus"] == "enviada"
    assert r["monto_mxn"] == 34800


def test_consultar_cotizacion_inexistente():
    r = consultar_cotizacion("COT-SKO-00-0000")
    assert r["encontrada"] is False
    assert r["folio"] == "COT-SKO-00-0000"


def test_consultar_cotizacion_insensible_a_mayusculas():
    r = consultar_cotizacion("cot-sko-91-2026")
    assert r["encontrada"] is True
    assert r["estatus"] == "en revisión"


def test_faq_cursos():
    r = buscar_pregunta_frecuente("¿Qué cursos ofrecen?")
    assert r["encontrada"] is True
    assert "curso" in r["respuesta"].lower()


def test_faq_normas():
    r = buscar_pregunta_frecuente("¿Qué es la NOM-036-1?")
    assert r["encontrada"] is True
    assert "NOM-036-1" in r["respuesta"]


def test_faq_sin_coincidencia():
    r = buscar_pregunta_frecuente("zzzzqqq wwww")
    assert r["encontrada"] is False


# --- Reglas fijas -----------------------------------------------------------

def test_urgencia_grave():
    respuesta = _agente().procesar_mensaje(
        "5215500000001", "Hubo un accidente grave en la planta, ayuda urgente")
    assert "PRIORIDAD" in respuesta
    assert "911" in respuesta


def test_escalamiento():
    respuesta = _agente().procesar_mensaje(
        "5215500000002", "Quiero hablar con un asesor, por favor")
    assert "asesor" in respuesta.lower()
    assert "horario de oficina" in respuesta.lower()


def test_saludo():
    respuesta = _agente().procesar_mensaje("5215500000003", "Hola")
    assert "Seikoo" in respuesta
    assert "cotización" in respuesta.lower()


def test_error_generico_con_llm_que_falla():
    class LLMRoto:
        def generate(self, mensajes, herramientas=None):
            raise RuntimeError("falla simulada del LLM")

    respuesta = AgenteSeikoo(llm=LLMRoto()).procesar_mensaje(
        "5215500000004", "¿Cuál es el estatus de mi cotización?")
    assert "problema al procesar" in respuesta.lower()


# --- Memoria y locks --------------------------------------------------------

def test_memoria_recorta_a_6_mensajes():
    memoria = ConversationMemory()
    for i in range(10):
        memoria.agregar("5215500000005", "user", f"mensaje {i}")
    historial = memoria.obtener("5215500000005")
    assert len(historial) == 6
    assert historial[0]["content"] == "mensaje 4"
    assert historial[-1]["content"] == "mensaje 9"


def test_lock_por_telefono_mismo_lock_y_distinto_por_numero():
    locks = LockManager()
    assert locks.lock_para("5215500000006") is locks.lock_para("5215500000006")
    assert locks.lock_para("5215500000006") is not locks.lock_para("5215500000007")


def test_lock_por_telefono_serializa_mismo_numero():
    locks = LockManager()
    orden: list[str] = []

    def trabajo(nombre: str):
        with locks.adquirir("5215500000008"):
            orden.append(f"entra-{nombre}")
            time.sleep(0.05)
            orden.append(f"sale-{nombre}")

    hilos = [threading.Thread(target=trabajo, args=(n,)) for n in ("a", "b")]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    # Nunca se solapan: entra-a sale-a entra-b sale-b (o al revés).
    assert orden in (
        ["entra-a", "sale-a", "entra-b", "sale-b"],
        ["entra-b", "sale-b", "entra-a", "sale-a"],
    )


# --- Flujo del agente con herramienta ---------------------------------------

def test_agente_folio_devuelve_estado_real():
    respuesta = _agente().procesar_mensaje(
        "5215500000009",
        "¿Cuál es el estatus de mi cotización COT-SKO-92-2026?")
    assert "COT-SKO-92-2026" in respuesta
    assert "aprobada" in respuesta.lower()
    assert "74,704" in respuesta or "74704" in respuesta


def test_agente_folio_inexistente_lo_dice():
    respuesta = _agente().procesar_mensaje(
        "5215500000010", "Estatus de la COT-SKO-00-0000 por favor")
    assert "No encontré" in respuesta


def test_agente_faq_cursos_por_flujo():
    respuesta = _agente().procesar_mensaje(
        "5215500000011", "¿Qué cursos ofrecen?")
    assert "curso" in respuesta.lower()


# --- Webhook ----------------------------------------------------------------

def _payload(wamid: str, texto: str, telefono: str = "5215500000012"):
    return {
        "entry": [{
            "changes": [{
                "value": {
                    "messages": [{
                        "id": wamid,
                        "from": telefono,
                        "type": "text",
                        "text": {"body": texto},
                    }]
                }
            }]
        }]
    }


def test_webhook_health():
    with TestClient(app) as client:
        r = client.get("/")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_webhook_verify_ok_y_rechazado():
    with TestClient(app) as client:
        r = client.get("/webhook", params={
            "hub.mode": "subscribe",
            "hub.verify_token": "seikoo-dev-token",
            "hub.challenge": "abc123",
        })
        assert r.status_code == 200
        assert r.text == "abc123"
        r2 = client.get("/webhook", params={
            "hub.mode": "subscribe",
            "hub.verify_token": "token-incorrecto",
            "hub.challenge": "abc123",
        })
        assert r2.status_code == 403


def test_webhook_receive_200_y_background():
    _reset_estado_pruebas()
    enviados: list[tuple[str, str]] = []
    set_sender(lambda tel, txt: enviados.append((tel, txt)))
    try:
        with TestClient(app) as client:
            r = client.post("/webhook", json=_payload("wamid-001", "Hola"))
            assert r.status_code == 200
            assert r.json()["status"] == "ok"
        # BackgroundTasks se ejecutan al salir del contexto del cliente.
        assert len(enviados) == 1
        assert enviados[0][0] == "5215500000012"
        assert "Seikoo" in enviados[0][1]
    finally:
        set_sender(None)


def test_webhook_dedupe_por_wamid():
    _reset_estado_pruebas()
    enviados: list[tuple[str, str]] = []
    set_sender(lambda tel, txt: enviados.append((tel, txt)))
    try:
        with TestClient(app) as client:
            client.post("/webhook", json=_payload("wamid-dup", "Hola"))
            client.post("/webhook", json=_payload("wamid-dup", "Hola"))
            client.post("/webhook", json=_payload("wamid-otro", "Hola"))
        # wamid-dup procesado una vez; wamid-otro, una vez: 2 envíos.
        assert len(enviados) == 2
    finally:
        set_sender(None)
        _reset_estado_pruebas()
