# Challenge 3 — Agente de Atención a Pedidos

**Curso:** DEV.F · Automatización Inteligente con WhatsApp (Módulo 2)
**Alumno:** Eduardo Sastre Flores — Seikoo Grupo de Consultorías (México)

Agente de WhatsApp con **function calling de Llama**: consulta el estado real de un pedido y responde preguntas frecuentes de la tienda, con reglas fijas deterministas para los casos sensibles.

## Qué hace

- **Function calling real**: dos herramientas con su esquema JSON Schema (formato OpenAI) que se le pasan al modelo:
  - `consultar_pedido(numero_pedido)`: busca el pedido en `data/pedidos_ejemplo.json` (6 pedidos ficticios, mismo formato que el reto 1 + campo `total`). Si el número no existe, el estado es `"no existe"`: nunca inventa estados ni números.
  - `buscar_pregunta_frecuente(pregunta)`: busca en `data/faq.json` (10 entradas reales: envíos, devoluciones, formas de pago, facturas) por coincidencia de palabras clave.
- **Despacho real**: si el modelo pide una herramienta, `agente.py` la ejecuta de verdad con `despachar()`, devuelve el resultado al modelo (mensaje `role="tool"`) y genera la respuesta final con los datos reales.
- **Reglas fijas SIN pasar por Llama** (orden: urgencia > escalamiento > saludo):
  - (a) **Urgencia por problema con un cargo** ("me cobraron dos veces", "cargo no reconocido", "fraude" y variantes) → mensaje fijo de prioridad alta.
  - (b) **Escalamiento** si pide hablar con una persona → mensaje fijo.
  - (c) **Saludo** si el mensaje es solo un saludo → saludo fijo.
  - Si habla de su pedido sin dar número, se le pide el número (nunca se inventa).
- **Memoria Llama Stack + lock por número**: historial por teléfono recortado a los últimos 6 mensajes (`memoria.py`, mismo diseño que el reto 2) y un `threading.Lock` por teléfono.
- **Errores**: cualquier falla queda registrada en `errores_procesamiento` con su causa y el bot responde con un mensaje genérico: nunca se queda mudo.
- **Webhook FastAPI** (`webhook.py`): `GET /webhook` verifica el token de Meta; `POST /webhook` recibe los mensajes, ignora `wamid` duplicados y procesa en `BackgroundTasks`. La función de envío es inyectable (`set_sender`) para tests o para la Graph API real.

## Cómo correrlo

```bash
cd challenge-3-atencion-pedidos
# Entorno del módulo (ya incluye fastapi, httpx, pytest, nbformat):
~/workspace/devf-whatsapp/.venv/bin/python -m pytest tests/ -v
# Servidor local del webhook:
~/workspace/devf-whatsapp/.venv/bin/uvicorn webhook:app --reload --port 8000
# Regenerar el notebook:
~/workspace/devf-whatsapp/.venv/bin/python build_notebook.py
```

## Variables de entorno

Copia `.env.example` a `.env` y completa (solo placeholders, sin valores reales):

| Variable | Uso |
|---|---|
| `LLAMA_STACK_URL` o `OLLAMA_URL` | URL del servidor Llama Stack / Ollama (modelo `llama3.1:8b`, configurable con `LLAMA_MODEL`). Sin URL, el agente usa el LLM simulado. |
| `WHATSAPP_TOKEN` | Token de WhatsApp Cloud API (Meta) para el envío real. |
| `WHATSAPP_PHONE_NUMBER_ID` | ID del número de teléfono de WhatsApp Business. |
| `WHATSAPP_VERIFY_TOKEN` | Token de verificación del webhook de Meta. |

## Honestidad: qué se ejecutó de verdad y qué es simulado

**Ejecutado de verdad (local):**
- Los 19 tests de `tests/test_challenge3.py` con pytest (pasan).
- El despacho de herramientas: `consultar_pedido` y `buscar_pregunta_frecuente` se ejecutan de verdad contra los JSON locales y su resultado se devuelve al modelo antes de la respuesta final.
- El webhook local con `TestClient` (verificación GET y recepción POST con dedupe).
- `py_compile` de todos los `.py` y compilación de todas las celdas de código del `.ipynb`.

**Simulado / no ejecutado en vivo:**
- No hay credenciales reales de Meta/WhatsApp ni servidor Ollama/Llama Stack en esta máquina: **no se ejecutó nada en vivo contra WhatsApp, Meta, Ollama o Llama Stack**.
- El LLM por defecto es `SimulatedLLM` (documentado como simulado en `llm_client.py`): decide la herramienta por reglas (número `PED-NNNN` presente → `consultar_pedido`; palabras de FAQ → `buscar_pregunta_frecuente`). Con `LLAMA_STACK_URL`/`OLLAMA_URL` configurada, `crear_cliente_llm()` usa el cliente real `LlamaStackClient`.
- Todos los pedidos, clientes, fechas y teléfonos son **datos ficticios de ejemplo**, etiquetados como tales.
- Los intercambios de `ejemplo-sesion.md` son **simulados** y están etiquetados como tales.

## Archivos

| Archivo | Contenido |
|---|---|
| `herramientas.py` | Las dos herramientas, sus esquemas, `REGISTRO_HERRAMIENTAS` y `despachar()`. |
| `data/pedidos_ejemplo.json` | 6 pedidos ficticios. |
| `data/faq.json` | 10 preguntas frecuentes reales. |
| `memoria.py` | `ConversationMemory` (recorte a 6) y `LockManager` por teléfono. |
| `llm_client.py` | Interfaz LLM con tool calling, `LlamaStackClient` y `SimulatedLLM`. |
| `agente.py` | `procesar_mensaje()`: reglas fijas, LLM con herramientas, dedupe, errores. |
| `webhook.py` | App FastAPI con verificación, recepción y `BackgroundTasks`. |
| `tests/test_challenge3.py` | 19 pruebas pytest. |
| `build_notebook.py` | Genera `challenge-3-atencion-pedidos.ipynb` con nbformat. |
| `ejemplo-sesion.md` | Intercambios simulados etiquetados. |
| `requirements.txt`, `.env.example` | Dependencias y placeholders de entorno. |
