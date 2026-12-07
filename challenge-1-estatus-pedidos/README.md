# Challenge 1 — Asistente de Estatus de Pedidos 📦

**Curso:** DEV.F · Módulo 2: Automatización Inteligente con WhatsApp
**Alumno:** Eduardo Sastre Flores — Seikoo Grupo de Consultorías (México)
**Campus:** https://edu.devf.la/campus/program/module/automatizacion-inteligente-con-whatsapp/whatsapp-cloud-api/project/challenge-1

## ¿Qué hace?

Un asistente de WhatsApp que responde el estatus de un pedido:

- `get_estado_pedido(numero)` consulta el catálogo y devuelve el estado
  real: **enviado**, **en tránsito**, **entregado** o **no existe**
  (número inválido o inexistente).
- El modelo (Llama 3.1 vía Llama Stack/Ollama) **solo interpreta la
  intención** y extrae el número de pedido. El estado **nunca** lo genera
  el modelo: siempre viene de `get_estado_pedido`. Así no se inventan
  estados ni números; si el mensaje no trae número, el asistente lo pide.
- Conversación con **memoria por número de teléfono**.
- Webhook FastAPI con verificación de Meta (`GET /webhook`) y recepción
  (`POST /webhook`): responde 200 de inmediato y envía la respuesta en
  segundo plano (`BackgroundTasks`) por WhatsApp Cloud API.
- **Mejoras (sin alterar la lógica base):**
  1. Si el usuario escribe solo `"hola"`, responde con un saludo y le
     pide el número de pedido.
  2. Si el pedido está **entregado**, responde con un mensaje especial
     de confirmación de entrega.
- **Deduplicación:** los mensajes duplicados (mismo `wamid`) se ignoran.

Archivos:

| Archivo | Descripción |
|---|---|
| `challenge-1-estatus-pedidos.ipynb` | Notebook estilo Colab (setup, lógica, webhook, ngrok, pruebas) |
| `pedidos.py` | Catálogo + `get_estado_pedido` (normaliza strip/upper) |
| `llm_client.py` | Interfaz LLM + `LlamaStackClient` + `SimulatedLLM` + `generar_respuesta` |
| `webhook.py` | App FastAPI (`GET/POST /webhook`, dedupe, `BackgroundTasks`) |
| `data/pedidos_ejemplo.json` | 6 pedidos **ficticios** de ejemplo |
| `tests/test_challenge1.py` | Tests con pytest (ver abajo) |
| `build_notebook.py` | Genera el `.ipynb` con nbformat |
| `ejemplo-sesion.md` | 4 intercambios **simulados** |
| `requirements.txt` | Dependencias |
| `.env.example` | Plantilla de variables de entorno (solo placeholders) |

## Cómo correrlo en local

```bash
cd challenge-1-estatus-pedidos

# 1. Instala dependencias (o usa el venv del workspace devf-whatsapp)
pip install -r requirements.txt

# 2. Configura tus credenciales (nunca las pegues en el código)
cp .env.example .env
# Edita .env: WHATSAPP_VERIFY_TOKEN, WHATSAPP_TOKEN,
# WHATSAPP_PHONE_NUMBER_ID, NGROK_AUTHTOKEN, LLM_BACKEND

# 3. Corre los tests
python -m pytest tests/test_challenge1.py -v

# 4. Levanta el webhook en local
uvicorn webhook:app --reload --port 8000
# Verificación: http://localhost:8000/webhook?hub.mode=subscribe&hub.verify_token=TU_TOKEN&hub.challenge=123
# Salud: http://localhost:8000/health
```

## Con Llama Stack / Ollama (modelo real)

```bash
ollama pull llama3.1:8b   # una sola vez
ollama serve              # en otra terminal
LLM_BACKEND=llama OLLAMA_URL=http://localhost:11434 uvicorn webhook:app --port 8000
```

Si el servidor no está disponible, `LlamaStackClient` falla limpio con
`LLMError` y el webhook cae al `SimulatedLLM` (documentado como simulado).

## Exponer con ngrok (para que Meta alcance tu webhook)

```bash
ngrok http 8000
# o desde Python (ver notebook): pyngrok con NGROK_AUTHTOKEN del entorno
# o de Colab Secrets. Copia la URL https que te da ngrok y ponla en
# Meta Developers > WhatsApp > Configuración > Webhook como URL de devolución
# de llamada, con el mismo WHATSAPP_VERIFY_TOKEN de tu .env.
```

## Variables de entorno

| Variable | Descripción |
|---|---|
| `WHATSAPP_VERIFY_TOKEN` | Token que defines tú en Meta para verificar el webhook |
| `WHATSAPP_TOKEN` | Token de acceso de WhatsApp Cloud API |
| `WHATSAPP_PHONE_NUMBER_ID` | ID del número de WhatsApp Business |
| `LLM_BACKEND` | `llama` (real) o `simulado` (por defecto, demo local) |
| `OLLAMA_URL` / `LLAMA_STACK_URL` | URL de Ollama/Llama Stack (por defecto `http://localhost:11434`) |
| `LLAMA_MODEL` | Modelo (por defecto `llama3.1:8b`) |
| `NGROK_AUTHTOKEN` | Token de ngrok |

## Honestidad: qué se ejecutó de verdad y qué es simulado

**Ejecutado de verdad en esta máquina:**
- `python -m py_compile` de todos los `.py` ✅
- `pytest tests/test_challenge1.py` — 14 tests en local ✅
- Webhook probado en local con `TestClient` (verificación con token
  correcto e incorrecto, recepción 200 y procesamiento en background) ✅
- El `.ipynb` es JSON válido y todas sus celdas de código compilan ✅

**Simulado / no ejecutado en vivo aquí:**
- **No hay** WhatsApp, Meta, Ollama ni Llama Stack en vivo en esta
  máquina: no se envió ningún mensaje real por WhatsApp, no se verificó
  ningún webhook contra Meta y no se llamó a ningún modelo real.
- `SimulatedLLM` es un clasificador determinista por reglas, usado solo
  para la demo local y los tests; está etiquetado como simulado en el
  código, el notebook, el README y `ejemplo-sesion.md`.
- ngrok está documentado (notebook y README) pero **no se ejecutó** en
  vivo aquí; para usarlo necesitas tu `NGROK_AUTHTOKEN` y una cuenta de
  Meta con número de WhatsApp Business.
- Todos los pedidos, clientes, teléfonos y fechas son **ficticios**.

## Seguridad

- Ninguna credencial está hardcodeada: todo se lee de variables de
  entorno (`.env`, nunca se sube a GitHub).
- `.env.example` contiene solo placeholders, sin valores reales.
