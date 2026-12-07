"""Genera challenge-2-agente-veterinaria.ipynb con nbformat (estilo Colab).

Challenge 2 — DEV.F · Automatización Inteligente con WhatsApp
Módulo 2: Diseño de agentes conversacionales.

El notebook reproduce el flujo completo del reto: memoria por teléfono,
reglas fijas sin LLM, cliente Llama Stack / Ollama, agente, webhook
FastAPI y pruebas locales. Todo lo ejecutado en el notebook es LOCAL y
SIMULADO (SimulatedLLM): no hay credenciales reales de Meta/WhatsApp ni
servidor Ollama en esta máquina.
"""
import nbformat as nbf

nb = nbf.v4.new_notebook()
nb.metadata = {
    "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
    "language_info": {"name": "python", "version": "3.12.3"},
}

cells = [
    nbf.v4.new_markdown_cell(
        "# Challenge 2 — Agente de una Veterinaria (WhatsApp + Llama Stack)\n"
        "\n"
        "**Curso:** DEV.F · Automatización Inteligente con WhatsApp (Módulo 2)  \n"
        "**Alumno:** Eduardo Sastre Flores — Seikoo Grupo de Consultorías (México)\n"
        "\n"
        "Agente conversacional de una veterinaria que atiende por WhatsApp: "
        "memoria de conversación por número de teléfono (Llama Stack), locks por "
        "teléfono, reglas fijas sin pasar por Llama (urgencia médica, escalamiento "
        "a persona, saludo), registro de errores y webhook FastAPI con dedupe por "
        "`wamid`.\n"
        "\n"
        "> ⚠️ **Honestidad:** en esta máquina NO hay credenciales reales de "
        "Meta/WhatsApp ni servidor Ollama/Llama Stack. El notebook se ejecuta "
        "con `SimulatedLLM` (respuestas deterministas con prefijo `[SIMULADO]`) "
        "y el webhook se prueba con `TestClient`. Nada aquí es una ejecución en "
        "vivo contra WhatsApp, Meta, Ollama o Llama Stack."
    ),
    nbf.v4.new_markdown_cell(
        "## 0. Setup\n"
        "\n"
        "Instala dependencias (en Colab) e importa los módulos del reto. "
        "Los archivos `.py` viven en la misma carpeta que este notebook."
    ),
    nbf.v4.new_code_cell(
        "# En Colab: descomentar la siguiente línea\n"
        "# !pip install -q fastapi httpx uvicorn pytest\n"
        "\n"
        "import os, sys\n"
        "sys.path.insert(0, '.')\n"
        "from agente import AgenteVeterinaria, errores_procesamiento\n"
        "from llm_client import LlamaStackClient, SimulatedLLM\n"
        "from memoria import ConversationMemory, LockManager\n"
        "from reglas import (detectar_escalamiento, detectar_saludo,\n"
        "                    detectar_urgencia_medica)\n"
        "print('Módulos cargados. LLM por defecto:',\n"
        "      'LlamaStackClient' if os.getenv('OLLAMA_URL') or os.getenv('LLAMA_STACK_URL')\n"
        "      else 'SimulatedLLM (SIMULADO)')\n"
    ),
    nbf.v4.new_markdown_cell(
        "## 1. Memoria de conversación por teléfono\n"
        "\n"
        "`ConversationMemory` guarda el historial por número y lo recorta a los "
        "últimos **6 mensajes (3 intercambios)** para acotar el contexto que se "
        "envía a Llama Stack. `LockManager` da un `threading.Lock` por teléfono: "
        "dos mensajes del mismo usuario nunca se procesan en paralelo, pero "
        "usuarios distintos sí."
    ),
    nbf.v4.new_code_cell(
        "memoria = ConversationMemory()\n"
        "tel = '5215500000001'  # número FICTICIO, solo para la demo\n"
        "for i in range(8):\n"
        "    memoria.add(tel, 'user' if i % 2 == 0 else 'assistant', f'mensaje {i}')\n"
        "print('Historial tras 8 mensajes (máx. 6):')\n"
        "for m in memoria.get(tel):\n"
        "    print(' ', m['role'], '->', m['content'])\n"
        "\n"
        "locks = LockManager()\n"
        "print('Mismo teléfono, mismo lock:', locks.get_lock(tel) is locks.get_lock(tel))\n"
        "print('Teléfono distinto, lock distinto:',\n"
        "      locks.get_lock(tel) is not locks.get_lock('5215500000002'))\n"
    ),
    nbf.v4.new_markdown_cell(
        "## 2. Reglas fijas (SIN pasar por Llama)\n"
        "\n"
        "Tres funciones puras, deterministas, que se evalúan antes del LLM y en "
        "este orden de prioridad: **urgencia médica > escalamiento > saludo**. "
        "Como no dependen del modelo, funcionan aunque Llama Stack u Ollama fallen."
    ),
    nbf.v4.new_code_cell(
        "ejemplos = [\n"
        "    'Mi perro se tragó algo',\n"
        "    'Quiero hablar con una persona',\n"
        "    'Hola',\n"
        "    'Hola, quiero agendar una cita',\n"
        "    '¿Cuánto cuesta la consulta?',\n"
        "]\n"
        "for texto in ejemplos:\n"
        "    print(f'{texto!r:40} urgencia={detectar_urgencia_medica(texto)} '\n"
        "          f'escalamiento={detectar_escalamiento(texto)} '\n"
        "          f'saludo={detectar_saludo(texto)}')\n"
    ),
    nbf.v4.new_markdown_cell(
        "## 3. Cliente LLM: Llama Stack / Ollama y fallback simulado\n"
        "\n"
        "`LlamaStackClient` lee `OLLAMA_URL` o `LLAMA_STACK_URL` y el modelo "
        "`llama3.1:8b`; sin URL o sin servidor, falla limpio con `LLMError`. "
        "`SimulatedLLM` es determinista y está documentado como simulado: sus "
        "respuestas llevan el prefijo `[SIMULADO]`."
    ),
    nbf.v4.new_code_cell(
        "try:\n"
        "    llm_real = LlamaStackClient()  # sin OLLAMA_URL -> falla limpio\n"
        "    print('LlamaStackClient listo:', llm_real.base_url)\n"
        "except Exception as e:\n"
        "    print('LlamaStackClient sin configurar (esperado aquí):', e)\n"
        "\n"
        "llm_sim = SimulatedLLM()\n"
        "print(llm_sim.generar([{'role': 'user', 'content': '¿Cuál es su horario?'}]))\n"
    ),
    nbf.v4.new_markdown_cell(
        "## 4. Agente: sesión simulada con memoria\n"
        "\n"
        "Sesión SIMULADA (número ficticio, `SimulatedLLM`): el agente recuerda el "
        "nombre y la raza de la mascota en turnos siguientes. La emergencia y el "
        "escalamiento se resuelven con las reglas fijas, sin llamar al LLM."
    ),
    nbf.v4.new_code_cell(
        "agente = AgenteVeterinaria(llm=SimulatedLLM())\n"
        "sesion = [\n"
        "    ('Hola', None),\n"
        "    ('Mi perro se llama Max, es un labrador', None),\n"
        "    ('Quiero una cita para él mañana', None),\n"
        "    ('Mi perro sangra mucho', None),\n"
        "    ('Quiero hablar con una persona', None),\n"
        "]\n"
        "for texto, wamid in sesion:\n"
        "    print('Usuario:', texto)\n"
        "    print('Agente :', agente.procesar_mensaje(tel, texto, wamid=wamid))\n"
        "    print()\n"
        "print('Historial guardado (últimos 6):')\n"
        "for m in agente.memoria.get(tel):\n"
        "    print(' ', m['role'], '->', m['content'][:60])\n"
    ),
    nbf.v4.new_markdown_cell(
        "## 5. Errores: el bot nunca se queda mudo\n"
        "\n"
        "Si el LLM falla, el agente registra la causa en "
        "`errores_procesamiento` y responde con el mensaje genérico."
    ),
    nbf.v4.new_code_cell(
        "from llm_client import LLM\n"
        "\n"
        "class LLMRoto(LLM):\n"
        "    def generar(self, mensajes):\n"
        "        raise RuntimeError('conexión con Ollama rechazada (simulado)')\n"
        "\n"
        "agente_roto = AgenteVeterinaria(llm=LLMRoto())\n"
        "print('Respuesta:', agente_roto.procesar_mensaje(tel, 'Quiero una cita'))\n"
        "print('Errores registrados:', errores_procesamiento)\n"
    ),
    nbf.v4.new_markdown_cell(
        "## 6. Webhook FastAPI (prueba local con TestClient)\n"
        "\n"
        "Verificación `GET /webhook` con `WHATSAPP_VERIFY_TOKEN` y recepción "
        "`POST /webhook` con `BackgroundTasks` y dedupe por `wamid`. El envío se "
        "inyecta (doble de prueba) para no tocar la red."
    ),
    nbf.v4.new_code_cell(
        "import os\n"
        "os.environ['WHATSAPP_VERIFY_TOKEN'] = 'token_ficticio_demo'\n"
        "from fastapi.testclient import TestClient\n"
        "from webhook import crear_app\n"
        "\n"
        "enviados = []\n"
        "def enviar_falso(telefono, texto):\n"
        "    enviados.append((telefono, texto))\n"
        "    return {'messages': [{'id': 'wamid_enviado_ficticio'}]}\n"
        "\n"
        "client = TestClient(crear_app(agente=AgenteVeterinaria(llm=SimulatedLLM()),\n"
        "                              enviar=enviar_falso))\n"
        "r = client.get('/webhook', params={'hub.mode': 'subscribe',\n"
        "    'hub.verify_token': 'token_ficticio_demo', 'hub.challenge': '12345'})\n"
        "print('GET /webhook verificación:', r.status_code, r.text)\n"
        "\n"
        "payload = {'entry': [{'changes': [{'value': {'messages': [\n"
        "    {'from': tel, 'id': 'wamid_demo_1', 'type': 'text',\n"
        "     'text': {'body': 'Hola'}}]}}]}]}\n"
        "r = client.post('/webhook', json=payload)\n"
        "print('POST /webhook:', r.status_code, r.json())\n"
        "client.post('/webhook', json=payload)  # reenvío con el mismo wamid\n"
        "print('Mensajes enviados (el reenvío se ignora):', len(enviados))\n"
        "print('Enviado:', enviados[0][1])\n"
    ),
    nbf.v4.new_markdown_cell(
        "## 7. Pruebas locales\n"
        "\n"
        "Las 40 pruebas de `tests/test_challenge2.py` cubren: recorte de historial "
        "a 6 mensajes, urgencia, escalamiento, saludo, locks por teléfono "
        "(mismo/distinto lock y procesamiento serializado), dedupe por `wamid`, "
        "mensaje genérico ante fallo del LLM y webhook local. Se ejecutan con "
        "`pytest` en la terminal (no desde el notebook):\n"
        "\n"
        "```bash\n"
        "cd challenge-2-agente-veterinaria\n"
        "python -m pytest tests/ -q\n"
        "```"
    ),
    nbf.v4.new_markdown_cell(
        "## Conclusiones\n"
        "\n"
        "- La memoria por teléfono con recorte a 6 mensajes mantiene el contexto "
        "acotado y permite recordar datos (nombre/raza) entre turnos.\n"
        "- Los locks por teléfono evitan respuestas cruzadas sin bloquear a "
        "otros usuarios; el dedupe por `wamid` evita procesar dos veces el "
        "mismo mensaje de WhatsApp.\n"
        "- Las reglas fijas (urgencia, escalamiento, saludo) se resuelven sin "
        "LLM: son deterministas y siguen funcionando si Llama Stack u Ollama caen.\n"
        "- Cualquier fallo queda registrado en `errores_procesamiento` y el bot "
        "responde con un mensaje genérico: nunca se queda mudo.\n"
        "- Todo lo ejecutado aquí es local y simulado; para producción hacen "
        "falta las credenciales reales de Meta/WhatsApp y un servidor "
        "Ollama/Llama Stack en ejecución."
    ),
]

nb.cells = cells
nbf.write(nb, "challenge-2-agente-veterinaria.ipynb")
print("Notebook generado: challenge-2-agente-veterinaria.ipynb con", len(cells), "celdas")
