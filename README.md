# DEV.F — Módulo 2: Automatización Inteligente con WhatsApp

**Curso:** DEV.F · IA Aplicada con Modelos Abiertos (Módulo 2)
**Alumno:** Eduardo Sastre Flores — Seikoo Grupo de Consultorías (México)

Evidencia de los 4 retos del Módulo 2: un asistente de WhatsApp construido con
**WhatsApp Cloud API** (webhook FastAPI con verificación y recepción,
`BackgroundTasks`, ngrok), **Llama Stack con Ollama** (modelo `llama3.1:8b`) y
credenciales de WhatsApp desde variables de entorno / Colab Secrets.

> **Honestidad sobre lo ejecutado:** las pruebas se ejecutaron de verdad en
> local contra la lógica pura y el webhook local (FastAPI `TestClient`). NO se
> ejecutó nada en vivo contra WhatsApp, Meta, Ollama ni Llama Stack: no existen
> credenciales reales de Meta/WhatsApp ni Ollama en esta máquina. Todo lo que
> depende del modelo en vivo usa una interfaz LLM con un fallback simulado
> documentado como simulado, y los datos (pedidos, cotizaciones, folios) son
> ficticios y están etiquetados como datos de ejemplo.

## Retos

| Reto | Carpeta | Qué hace |
| ---- | ------- | -------- |
| Challenge 1 | `challenge-1-estatus-pedidos/` | Asistente de estatus de pedidos: `get_estado_pedido`, conversación Llama Stack por teléfono, webhook con verificación y recepción, respuesta inmediata con `BackgroundTasks`, ngrok, saludo "hola" y pedido "entregado", dedupe por `wamid`. |
| Challenge 2 | `challenge-2-agente-veterinaria/` | Agente de una veterinaria: memoria por teléfono con recorte a los últimos 6 mensajes, lock por número, reglas fijas sin Llama (urgencia médica, escalamiento, saludo), `errores_procesamiento` con mensaje genérico. |
| Challenge 3 | `challenge-3-atencion-pedidos/` | Agente de atención a pedidos: function calling con `consultar_pedido` y `buscar_pregunta_frecuente`, despacho real de herramientas, memoria + lock, reglas fijas (cargo duplicado, escalamiento, saludo). |
| Hackathon 2 | `hackathon-2-agente-seikoo/` | Asistente Seikoo por WhatsApp: estatus de cotización por folio COT-SKO, FAQ de servicios Seikoo y escalamiento a asesor; integra webhook, memoria, locks, function calling y reglas fijas. |

## Estructura

Cada reto es autocontenido: código Python real, notebook `.ipynb` estilo Colab
(generado con un script `build_notebook.py` con `nbformat`), pruebas con
`pytest`, `README.md` y sesión de ejemplo simulada.

## Requisitos

- Python 3.12
- FastAPI + httpx + uvicorn (webhook), pytest (pruebas), nbformat (notebooks),
  pyngrok (túnel, solo Challenge 1), streamlit (demo del Hackathon 2).
- Variables de entorno (ver el `.env.example` de cada reto):
  `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN`,
  `OLLAMA_URL` o `LLAMA_STACK_URL`, `NGROK_AUTHTOKEN` (solo Challenge 1).
  Sin estas variables el código falla limpio y usa el modo simulado local
  donde aplica; nunca se guardan credenciales reales en el repositorio.

## Cómo correr las pruebas

Las pruebas se corren desde la carpeta de cada reto (cada reto es
autocontenido y varios comparten nombres de módulo como `agente.py` o
`memoria.py`, por lo que no se pueden correr todas juntas desde la raíz):

```bash
python3 -m venv .venv
.venv/bin/pip install fastapi httpx uvicorn pytest nbformat pyngrok streamlit
cd challenge-1-estatus-pedidos && ../.venv/bin/pytest tests -q && cd ..
cd challenge-2-agente-veterinaria && ../.venv/bin/pytest tests -q && cd ..
cd challenge-3-atencion-pedidos && ../.venv/bin/pytest tests -q && cd ..
cd hackathon-2-agente-seikoo && ../.venv/bin/pytest tests -q && cd ..
```

Total verificado: **93 pruebas, 93 pasaron** (Challenge 1: 14, Challenge 2: 40,
Challenge 3: 19, Hackathon 2: 20).

## Estado

- Construido localmente; commit local en `main`.
- Pendiente (requiere a Eduardo): publicación en GitHub y entrega en el
  campus de DEV.F.
