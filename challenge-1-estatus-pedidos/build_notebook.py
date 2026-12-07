"""Genera challenge-1-estatus-pedidos.ipynb con nbformat (estilo Colab)."""
import nbformat as nbf

nb = nbf.v4.new_notebook()
nb.metadata = {
    "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
    "language_info": {"name": "python", "version": "3.12.3"},
}

cells = [
    nbf.v4.new_markdown_cell(
        "# Challenge 1 — Asistente de Estatus de Pedidos 📦\n"
        "\n"
        "**Curso:** DEV.F · Módulo 2: Automatización Inteligente con WhatsApp  \n"
        "**Alumno:** Eduardo Sastre Flores — Seikoo Grupo de Consultorías (México)\n"
        "\n"
        "Objetivo: un asistente de WhatsApp que responde el **estatus de un pedido** "
        "(`enviado`, `en tránsito`, `entregado` o `no existe`). El modelo (Llama 3.1) "
        "solo interpreta la intención y extrae el número; el estado siempre viene de "
        "`get_estado_pedido`, nunca lo inventa el modelo.\n"
        "\n"
        "> **Honestidad:** en esta máquina no hay WhatsApp/Meta/Ollama en vivo. "
        "Las pruebas de este notebook corren en local con `SimulatedLLM` (reglas "
        "deterministas, documentado como simulado) y el webhook se prueba con "
        "`TestClient`. ngrok está documentado pero no se ejecuta en vivo aquí."
    ),
    nbf.v4.new_markdown_cell(
        "## 0. Setup: Ollama / Llama Stack\n"
        "\n"
        "En Colab, instala las dependencias y levanta Ollama (o usa Llama Stack). "
        "El token de ngrok y las credenciales de WhatsApp van en **Colab Secrets** "
        "(panel izquierdo 🔑), nunca en el código."
    ),
    nbf.v4.new_code_cell(
        "import subprocess, sys\n"
        "# Instalación de dependencias (en Colab equivale a !pip install -q ...)\n"
        "subprocess.run([sys.executable, '-m', 'pip', 'install', '-q',\n"
        "                'fastapi', 'httpx', 'uvicorn', 'pyngrok', 'pytest'], check=True)\n"
        "# Ollama se instala en Colab con: curl -fsSL https://ollama.com/install.sh | sh\n"
        "print('Setup listo. Variables esperadas en Colab Secrets: WHATSAPP_VERIFY_TOKEN, WHATSAPP_TOKEN, WHATSAPP_PHONE_NUMBER_ID, NGROK_AUTHTOKEN')"
    ),
    nbf.v4.new_code_cell(
        "# Levantar Ollama en segundo plano y descargar el modelo (una sola vez)\n"
        "import subprocess, time\n"
        "subprocess.Popen(['ollama', 'serve'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
        "time.sleep(5)\n"
        "subprocess.run(['ollama', 'pull', 'llama3.1:8b'], check=True)\n"
        "subprocess.run(['ollama', 'list'], check=True)"
    ),
    nbf.v4.new_markdown_cell(
        "## 1. Catálogo de pedidos y `get_estado_pedido`\n"
        "\n"
        "6 pedidos **ficticios** en `data/pedidos_ejemplo.json`. El número se normaliza "
        "(`strip` + `upper`); un número inválido o inexistente devuelve estado `no existe`."
    ),
    nbf.v4.new_code_cell(
        "from pedidos import get_estado_pedido\n"
        "\n"
        "print(get_estado_pedido('PED-1002'))   # en tránsito\n"
        "print(get_estado_pedido('  ped-1003 '))  # entregado (normalizado)\n"
        "print(get_estado_pedido('PED-9999'))   # no existe\n"
        "print(get_estado_pedido('hola'))       # no existe (inválido)"
    ),
    nbf.v4.new_markdown_cell(
        "## 2. Cliente LLM y `generar_respuesta`\n"
        "\n"
        "`LlamaStackClient` habla con Llama 3.1 (`llama3.1:8b`) vía Ollama/Llama Stack "
        "(`OLLAMA_URL` o `LLAMA_STACK_URL`) y falla limpio con `LLMError` si no hay "
        "servidor. `SimulatedLLM` es un clasificador determinista por reglas, "
        "**documentado como simulado**, solo para demo local. La memoria de "
        "conversación se guarda por número de teléfono (`HISTORIAL`)."
    ),
    nbf.v4.new_code_cell(
        "from llm_client import HISTORIAL, LlamaStackClient, SimulatedLLM, generar_respuesta\n"
        "\n"
        "# Demo local con el LLM simulado (sin servidor Ollama en vivo aquí)\n"
        "llm = SimulatedLLM()\n"
        "tel = '5215500000001'  # teléfono FICTICIO de ejemplo\n"
        "print(generar_respuesta(tel, 'hola', llm=llm))\n"
        "print(generar_respuesta(tel, '¿Cuál es el estatus de mi pedido PED-1002?', llm=llm))\n"
        "print(generar_respuesta(tel, '¿Ya llegó mi pedido PED-1003?', llm=llm))\n"
        "print(generar_respuesta(tel, '¿Cuál es el estatus de mi pedido?', llm=llm))\n"
        "print('Historial guardado para', tel, ':', len(HISTORIAL[tel]), 'mensajes')"
    ),
    nbf.v4.new_code_cell(
        "# Con el modelo real (requiere 'ollama serve' + modelo descargado):\n"
        "# llm_real = LlamaStackClient()  # lee OLLAMA_URL / LLAMA_STACK_URL del entorno\n"
        "# print(generar_respuesta(tel, '¿Estatus del pedido PED-1005?', llm=llm_real))"
    ),
    nbf.v4.new_markdown_cell(
        "## 3. Webhook FastAPI\n"
        "\n"
        "- `GET /webhook`: verificación de Meta (`hub.mode=subscribe`, "
        "`hub.verify_token` contra `WHATSAPP_VERIFY_TOKEN`, `hub.challenge`).\n"
        "- `POST /webhook`: recepción; responde 200 de inmediato y procesa en "
        "segundo plano (`BackgroundTasks`); ignora duplicados por `wamid`."
    ),
    nbf.v4.new_code_cell(
        "import os\n"
        "from fastapi.testclient import TestClient\n"
        "import webhook as webhook_mod\n"
        "from webhook import PROCESSED, app\n"
        "\n"
        "os.environ['WHATSAPP_VERIFY_TOKEN'] = 'token_prueba'\n"
        "client = TestClient(app)\n"
        "\n"
        "# Verificación correcta e incorrecta\n"
        "r = client.get('/webhook', params={'hub.mode': 'subscribe', 'hub.verify_token': 'token_prueba', 'hub.challenge': 'reto123'})\n"
        "print('verify ok:', r.status_code, r.text)\n"
        "r = client.get('/webhook', params={'hub.mode': 'subscribe', 'hub.verify_token': 'mal', 'hub.challenge': 'reto123'})\n"
        "print('verify mal:', r.status_code)"
    ),
    nbf.v4.new_code_cell(
        "# Recepción con envío simulado (doble que registra, sin llamar a Meta)\n"
        "enviados = []\n"
        "webhook_mod.enviar_mensaje_whatsapp = lambda telefono, texto: enviados.append((telefono, texto)) or {'ok': True}\n"
        "payload = {'entry': [{'changes': [{'value': {'messages': [\n"
        "    {'id': 'wamid.NB1', 'from': '5215500000001', 'type': 'text', 'text': {'body': '¿Estatus del pedido PED-1005?'}}]}}]}]}\n"
        "r = client.post('/webhook', json=payload)\n"
        "print('receive:', r.status_code, '| procesados:', len(PROCESSED))\n"
        "print('respuesta:', PROCESSED[0]['respuesta'] if PROCESSED else 'ninguna')\n"
        "# Reenvío del mismo wamid: se ignora (dedupe)\n"
        "r = client.post('/webhook', json=payload)\n"
        "print('reenvío duplicado:', r.status_code, '| procesados siguen en:', len(PROCESSED))"
    ),
    nbf.v4.new_markdown_cell(
        "## 4. Exponer con ngrok\n"
        "\n"
        "El token va en el entorno o en Colab Secrets (`NGROK_AUTHTOKEN`). "
        "La URL pública que devuelve ngrok se registra en Meta Developers > "
        "WhatsApp > Configuración > Webhook, con el mismo `WHATSAPP_VERIFY_TOKEN`.\n"
        "\n"
        "**No ejecutado en vivo aquí** (no hay credenciales reales en esta máquina)."
    ),
    nbf.v4.new_code_cell(
        "import os\n"
        "from pyngrok import ngrok\n"
        "\n"
        "# En Colab: from google.colab import userdata; token = userdata.get('NGROK_AUTHTOKEN')\n"
        "token = os.getenv('NGROK_AUTHTOKEN')\n"
        "if not token:\n"
        "    print('Sin NGROK_AUTHTOKEN: ngrok no se levanta. Pon el token en el entorno o en Colab Secrets.')\n"
        "else:\n"
        "    ngrok.set_auth_token(token)\n"
        "    # Levanta el webhook en otra terminal/celda: uvicorn webhook:app --port 8000\n"
        "    tunnel = ngrok.connect(8000)\n"
        "    print('URL pública del webhook:', tunnel.public_url)\n"
        "    print('Regístrala en Meta Developers como URL de devolución de llamada.')"
    ),
    nbf.v4.new_markdown_cell(
        "## 5. Pruebas\n"
        "\n"
        "14 tests en local (sin WhatsApp/Meta/Ollama en vivo): búsqueda existente, "
        "número inválido/inexistente, saludo `hola`, pedido entregado, dedupe por "
        "`wamid`, verificación del webhook (token correcto e incorrecto) y recepción "
        "con `TestClient`."
    ),
    nbf.v4.new_code_cell(
        "import subprocess, sys\n"
        "subprocess.run([sys.executable, '-m', 'pytest', 'tests/test_challenge1.py', '-v'], check=True)"
    ),
    nbf.v4.new_markdown_cell(
        "## Conclusiones\n"
        "\n"
        "- El modelo solo interpreta intención y número; el estado lo da siempre "
        "`get_estado_pedido`, por lo que el asistente no inventa estados ni números.\n"
        "- El webhook responde 200 de inmediato a Meta y envía en segundo plano; "
        "los duplicados por `wamid` se ignoran.\n"
        "- Las 2 mejoras (saludo `hola` y mensaje especial de entregado) no alteran "
        "la lógica base de consulta.\n"
        "- Todo lo verificado aquí es local y simulado donde se indica: para uso real "
        "faltan credenciales de Meta/WhatsApp, Ollama o Llama Stack en vivo y ngrok."
    ),
]

nb.cells = cells
nbf.write(nb, "challenge-1-estatus-pedidos.ipynb")
print("Notebook generado: challenge-1-estatus-pedidos.ipynb con", len(cells), "celdas")
