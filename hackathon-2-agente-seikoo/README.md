# 🦺 Agente de WhatsApp Seikoo — Hackathon 2

**Curso:** DEV.F · Automatización Inteligente con WhatsApp (Módulo 2)
**Alumno:** Eduardo Sastre Flores — Seikoo Grupo de Consultorías (México)

Agente de WhatsApp que resuelve un problema real de Seikoo: los clientes
preguntan por el estatus de su cotización, por los servicios (cursos,
estudios, normas) y piden hablar con un asesor. Integra todo el módulo:
webhook de WhatsApp Cloud API, memoria (Llama Stack) + lock por número,
function calling con `consultar_cotizacion` y `buscar_pregunta_frecuente`,
reglas fijas (urgencia, escalamiento, saludo), manejo de errores y dedupe
por `wamid`.

## Qué hace

- Responde el **estatus de una cotización** por folio (`COT-SKO-...`):
  estatus, servicio, monto y fecha — datos reales de la herramienta,
  nunca inventados por el modelo.
- Responde **preguntas frecuentes** de Seikoo (cursos, estudios, normas
  NOM-035/NOM-036-1, cotizaciones, formas de pago).
- **Urgencia:** si el cliente reporta un accidente o pide ayuda urgente,
  responde un mensaje fijo de prioridad (911 + contacto con asesor).
- **Escalamiento:** si pide un asesor, lo conecta con el mensaje fijo.
- **Saludo:** mensaje fijo de bienvenida con las opciones del asistente.
- Recuerda los **últimos 6 mensajes** de cada número y procesa un número
  a la vez (lock por teléfono). Ignora mensajes duplicados (dedupe por
  `wamid`).
- Si algo falla al procesar, responde un **mensaje genérico** sin filtrar
  el error interno.

## Cómo correrlo

```bash
cd hackathon-2-agente-seikoo
# Usa el entorno del módulo (ya tiene fastapi, httpx, pytest):
~/workspace/devf-whatsapp/.venv/bin/python -m pytest tests/ -q
# o, con un venv propio:
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # opcional: pon tus credenciales reales
```

### Webhook (FastAPI)

```bash
~/workspace/devf-whatsapp/.venv/bin/python -m uvicorn app.webhook:app --port 8000
# Health:   curl http://localhost:8000/
# Verificar: curl "http://localhost:8000/webhook?hub.mode=subscribe&hub.verify_token=seikoo-dev-token&hub.challenge=abc123"
```

En Meta Developers el webhook es `https://tu-dominio/webhook` con el
`WHATSAPP_VERIFY_TOKEN` de tu `.env`.

### Demo web (Streamlit, simulada)

```bash
~/workspace/devf-whatsapp/.venv/bin/streamlit run app_streamlit.py
```

Abre http://localhost:8501. Es un chat **simulado**: usa el LLM simulado
y datos de ejemplo ficticios; ningún mensaje sale a WhatsApp.

## Variables de entorno

Ver `.env.example` (solo placeholders, sin valores reales):

| Variable | Para qué |
|---|---|
| `WHATSAPP_VERIFY_TOKEN` | Verificación del webhook en Meta |
| `WHATSAPP_TOKEN` | Token de WhatsApp Cloud API (envío real) |
| `WHATSAPP_PHONE_NUMBER_ID` | ID del número de WhatsApp Business |
| `LLAMA_STACK_URL` | Base de Llama Stack (p. ej. `http://localhost:8321`) |
| `OLLAMA_URL` | Base de Ollama (p. ej. `http://localhost:11434`) |
| `LLAMA_MODEL` | Modelo (por defecto `llama3.1:8b`) |

Sin `WHATSAPP_TOKEN` el envío es **simulado** (se registra, no sale a
WhatsApp). Sin `LLAMA_STACK_URL` ni `OLLAMA_URL` se usa `SimulatedLLM`.

## Qué se ejecutó de verdad y qué es simulado

**Ejecutado de verdad (local, en esta máquina):**
- Los 20 tests de `tests/test_hackathon.py` con pytest (pasan).
- El webhook con TestClient: GET `/` (200), verificación GET `/webhook`
  (200 con token correcto, 403 con token incorrecto) y POST `/webhook`
  con un mensaje de ejemplo (200, procesamiento en background y envío
  registrado).
- Arranque local de uvicorn y `curl` a `/` (ver reporte de verificación
  en la entrega; el puerto se cerró tras la prueba).
- `python -m py_compile` de todos los archivos `.py`.

**Simulado (etiquetado como tal en el código y en la demo):**
- No hay WhatsApp, Meta, Ollama ni Llama Stack en vivo en esta máquina:
  no se envió ningún mensaje real a WhatsApp ni se llamó a ningún LLM
  real. `SimulatedLLM` es un fallback determinista basado en reglas.
- Las 4 cotizaciones de `data/cotizaciones_ejemplo.json` son **datos de
  ejemplo ficticios** (clientes inventados; los folios COT-SKO-86-2026 y
  COT-SKO-91-2026 se reutilizan solo como ejemplos). No son datos reales
  de clientes de Seikoo.

## Estructura

```
app/
  __init__.py        paquete
  webhook.py         FastAPI: verificación, recepción, dedupe, background
  agente.py          orquestación: reglas → memoria → LLM + herramientas
  herramientas.py    consultar_cotizacion, buscar_pregunta_frecuente, despacho
  reglas.py          urgencia, escalamiento, saludo (mensajes fijos)
  memoria.py         ConversationMemory (últimos 6) + LockManager por teléfono
  llm_client.py      interfaz LLM + LlamaStackClient + SimulatedLLM
data/
  cotizaciones_ejemplo.json   4 cotizaciones FICTICIAS
  faq_seikoo.json             10 preguntas frecuentes
tests/test_hackathon.py       20 tests (pytest)
demo/
  guion-demo.md      guion de presentación de 5 minutos
  ejemplo-sesion.md  4 intercambios SIMULADOS
app_streamlit.py     demo web (chat simulado)
ARCHITECTURE.md      arquitectura y decisiones
```

Ver el detalle en [ARCHITECTURE.md](ARCHITECTURE.md) y el guion en
[demo/guion-demo.md](demo/guion-demo.md).
