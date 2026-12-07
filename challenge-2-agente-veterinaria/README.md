# Challenge 2 — Agente de una Veterinaria (WhatsApp + Llama Stack)

**Curso:** DEV.F · Automatización Inteligente con WhatsApp (Módulo 2: Diseño de agentes conversacionales)
**Alumno:** Eduardo Sastre Flores — Seikoo Grupo de Consultorías (México)

Agente conversacional de una veterinaria que atiende por WhatsApp con:

- **Memoria de conversación por número de teléfono** (Llama Stack): historial recortado a los últimos **6 mensajes (3 intercambios)**.
- **Lock por número de teléfono**: dos mensajes del mismo usuario nunca se procesan en paralelo; usuarios distintos sí.
- **Reglas fijas SIN pasar por Llama** (en orden de prioridad): urgencia médica, escalamiento a una persona, saludo.
- **Registro de errores**: cada falla (Llama Stack, Ollama o WhatsApp) queda en `errores_procesamiento` y el bot responde con un mensaje genérico — nunca se queda mudo.
- **Webhook FastAPI**: verificación `GET /webhook`, recepción `POST /webhook` con `BackgroundTasks` y dedupe por `wamid` (reenvíos de WhatsApp ignorados).

## Archivos

| Archivo | Contenido |
|---|---|
| `memoria.py` | `ConversationMemory` (add/get por teléfono, recorte a 6) y `LockManager` (lock por teléfono, context manager) |
| `reglas.py` | `detectar_urgencia_medica`, `detectar_escalamiento`, `detectar_saludo` y los mensajes fijos |
| `llm_client.py` | Interfaz `LLM`, `LlamaStackClient` (Ollama/Llama Stack, modelo `llama3.1:8b`) y `SimulatedLLM` (simulado, determinista) |
| `agente.py` | `AgenteVeterinaria.procesar_mensaje(telefono, texto, wamid=None) -> str`; expone `errores_procesamiento` |
| `webhook.py` | App FastAPI (`GET /webhook`, `POST /webhook`, `GET /salud`); envío inyectable para tests |
| `tests/test_challenge2.py` | 40 pruebas (pytest) |
| `build_notebook.py` | Genera `challenge-2-agente-veterinaria.ipynb` con nbformat |
| `ejemplo-sesion.md` | Sesión simulada con contexto, emergencia, escalamiento y saludo |
| `requirements.txt` / `.env.example` | Dependencias y variables de entorno (placeholders) |

## Cómo correrlo

```bash
cd challenge-2-agente-veterinaria
cp .env.example .env   # edita con tus valores reales (no se versiona)
python -m pytest tests/ -q          # pruebas locales
python webhook.py                   # servidor en http://localhost:8000
```

Para usar el LLM real, define `OLLAMA_URL` (o `LLAMA_STACK_URL`) apuntando a un servidor Ollama/Llama Stack con el modelo `llama3.1:8b`. Sin esa variable, el agente usa `SimulatedLLM`.

## Variables de entorno

| Variable | Descripción |
|---|---|
| `OLLAMA_URL` o `LLAMA_STACK_URL` | URL base del servidor LLM (p. ej. `http://localhost:11434`) |
| `LLAMA_MODEL` | Modelo a usar (por defecto `llama3.1:8b`) |
| `WHATSAPP_TOKEN` | Token de acceso de la Cloud API de WhatsApp (Meta) |
| `WHATSAPP_PHONE_NUMBER_ID` | ID del número de teléfono de WhatsApp Business |
| `WHATSAPP_VERIFY_TOKEN` | Token de verificación del webhook |

## Honestidad: qué se ejecutó de verdad y qué es simulado

**Ejecutado de verdad (local, en esta máquina):**
- `python -m py_compile` de todos los `.py` — correcto.
- `pytest tests/` — **40 pruebas, todas pasan** (memoria, reglas, locks, dedupe, error genérico, webhook local con `TestClient`).
- Webhook probado localmente con `TestClient` y función de envío inyectada (doble de prueba, sin tocar la red).
- Notebook generado con `build_notebook.py`; JSON válido y todas sus celdas de código compilan.

**Simulado / no ejecutado en vivo:**
- No hay credenciales reales de Meta/WhatsApp ni servidor Ollama/Llama Stack en esta máquina: **no hubo ninguna ejecución en vivo contra WhatsApp, Meta, Ollama o Llama Stack**.
- Las respuestas del agente en el notebook y en `ejemplo-sesion.md` usan `SimulatedLLM` (respuestas deterministas por plantilla, con prefijo `[SIMULADO]`). No son respuestas de un modelo real.
- Los números de teléfono, tokens y direcciones del ejemplo son **ficticios**.

Para una ejecución real harían falta: credenciales de Meta/WhatsApp Business, un servidor Ollama/Llama Stack con `llama3.1:8b` y exponer el webhook con una URL pública para Meta.
