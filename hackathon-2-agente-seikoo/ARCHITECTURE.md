# Arquitectura — Agente de WhatsApp Seikoo (Hackathon 2)

**Curso:** DEV.F · Automatización Inteligente con WhatsApp (Módulo 2)
**Alumno:** Eduardo Sastre Flores — Seikoo Grupo de Consultorías (México)

## Diagrama del flujo

```
Cliente en WhatsApp
        │  mensaje de texto (wamid, from, body)
        ▼
Meta / WhatsApp Cloud API ──▶ POST /webhook  (FastAPI, app/webhook.py)
        │                              │
        │                              ├─ Dedupe por wamid: si el id ya
        │                              │  se procesó, se ignora (Meta
        │                              │  puede reenviar el mismo mensaje)
        │                              └─ BackgroundTasks: responde 200
        │                                 rápido y procesa en segundo plano
        ▼
AgenteSeikoo.procesar_mensaje  (app/agente.py)
        │
        ├─ 1. Lock por teléfono (app/memoria.py, LockManager):
        │     un número no se procesa dos veces a la vez.
        │
        ├─ 2. Reglas fijas (app/reglas.py) — prioridad sobre el LLM:
        │     urgencia (accidente/grave/emergencia/ayuda urgente)
        │       → mensaje fijo de PRIORIDAD con 911 y contacto
        │     escalamiento ("asesor", "hablar con alguien")
        │       → mensaje fijo de conexión con asesor
        │     saludo ("hola", "buenos días")
        │       → mensaje fijo de bienvenida
        │
        ├─ 3. Memoria (app/memoria.py, ConversationMemory):
        │     últimos 6 mensajes del número, incluidos en el prompt.
        │
        ├─ 4. LLM + function calling (app/llm_client.py):
        │     Llama 3.1 8B (llama3.1:8b) vía Llama Stack (LLAMA_STACK_URL)
        │     u Ollama (OLLAMA_URL); sin ellos, SimulatedLLM (simulado,
        │     determinista, documentado como tal).
        │       │
        │       ├─ consultar_cotizacion(folio) ──▶ data/cotizaciones_ejemplo.json
        │       │     DATOS DE EJEMPLO FICTICIOS (no son clientes reales)
        │       └─ buscar_pregunta_frecuente(pregunta)
        │             ──▶ data/faq_seikoo.json (10 FAQ con palabras clave)
        │       El resultado REAL de la herramienta vuelve al LLM y la
        │       respuesta final lo incluye (folio + estatus + monto).
        │
        └─ 5. Errores (errores_procesamiento): cualquier excepción en
              el flujo → mensaje genérico, sin filtrar el error interno.
        ▼
Envío de la respuesta (app/webhook.py, enviar_mensaje_whatsapp)
        ├─ Con WHATSAPP_TOKEN + WHATSAPP_PHONE_NUMBER_ID:
        │  POST https://graph.facebook.com/v21.0/{phone-number-id}/messages
        └─ Sin credenciales: envío SIMULADO registrado en
           ENVIOS_SIMULADOS (nunca se afirma un envío real que no ocurrió).
           La función de envío es inyectable (set_sender) para tests.
```

## Componentes

| Componente | Archivo | Responsabilidad |
|---|---|---|
| Webhook | `app/webhook.py` | FastAPI: GET `/` (health), GET `/webhook` (verificación Meta), POST `/webhook` (recepción + dedupe + background) |
| Agente | `app/agente.py` | Orquesta reglas → memoria → LLM + herramientas → respuesta; errores → mensaje genérico |
| Reglas | `app/reglas.py` | Urgencia, escalamiento, saludo; mensajes fijos y detección |
| Herramientas | `app/herramientas.py` | `consultar_cotizacion`, `buscar_pregunta_frecuente`, esquemas OpenAI-function-calling y `despachar` |
| Memoria | `app/memoria.py` | `ConversationMemory` (últimos 6 mensajes) y `LockManager` por teléfono |
| LLM | `app/llm_client.py` | Interfaz `LLMClient`, `LlamaStackClient` (Llama 3.1 8B) y `SimulatedLLM` (simulado) |
| Datos | `data/*.json` | 4 cotizaciones de ejemplo ficticias y 10 FAQ |
| Demo web | `app_streamlit.py` | Chat simulado en Streamlit, sin WhatsApp real |
| Tests | `tests/test_hackathon.py` | 20 tests locales con pytest + TestClient |

## Decisiones

- **Reglas antes que LLM.** Urgencia, escalamiento y saludo son mensajes
  fijos y deterministas: en una emergencia no se puede depender de que
  el modelo "decida" responder bien. El LLM solo entra para consultas
  y FAQ.
- **Function calling real, no texto libre.** El estatus de una
  cotización nunca lo inventa el modelo: lo devuelve la herramienta
  desde el JSON de ejemplo y el LLM solo lo redacta. Si el folio no
  existe, la herramienta lo dice y la respuesta también.
- **Dedupe por wamid.** Meta reenvía webhooks; sin dedupe el cliente
  recibiría la misma respuesta dos veces. El set es en memoria (en
  producción sería persistente, p. ej. una tabla con TTL).
- **Lock por teléfono, no global.** Dos clientes distintos se procesan
  en paralelo; dos mensajes del mismo número, en orden.
- **Memoria de 6 mensajes.** Suficiente para el contexto de una
  consulta ("¿y el monto?" tras preguntar por un folio) sin crecer
  sin límite ni inflar el prompt.
- **LLM abstraído.** `LLMClient` es una interfaz; `LlamaStackClient`
  habla con un endpoint OpenAI-compatible y `SimulatedLLM` es un
  fallback determinista basado en reglas. Cambiar de proveedor es
  cambiar una clase, no el agente.
- **Envío inyectable.** `set_sender(fn)` permite probar el webhook
  sin red y conectar el envío real sin tocar `webhook.py`.

## Límites (honestidad)

- **No hay WhatsApp/Meta/Ollama/Llama Stack en vivo en esta máquina.**
  El webhook se verificó localmente con TestClient y con uvicorn +
  curl a `/`; los envíos son simulados y se etiquetan como tales.
- Los datos de cotizaciones son **ficticios** (folios de ejemplo,
  clientes inventados). En producción se sustituirían por la base
  real de cotizaciones de Seikoo, con autenticación del cliente.
- La memoria y el dedupe son en memoria: se pierden al reiniciar.
- `SimulatedLLM` no es un modelo: es un conjunto de reglas
  deterministas para demo y tests. Las respuestas "reales" requieren
  Llama Stack u Ollama con `llama3.1:8b`.
- El agente no verifica la identidad del remitente: cualquiera con el
  número de WhatsApp de Seikoo que escriba un folio vería su estatus.
  En producción habría que autenticar al cliente antes de revelar
  montos.
