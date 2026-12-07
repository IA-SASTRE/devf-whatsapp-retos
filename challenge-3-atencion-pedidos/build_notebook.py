"""Genera challenge-3-atencion-pedidos.ipynb con nbformat (estilo Colab).

Challenge 3 — DEV.F · Automatización Inteligente con WhatsApp · Módulo 2
Alumno: Eduardo Sastre Flores — Seikoo Grupo de Consultorías (México)

El notebook replica el flujo del código local (herramientas, esquemas,
despacho de function calling, reglas fijas, webhook y pruebas) con
versiones autocontenidas de las funciones, para que cada celda pueda
ejecutarse en Colab sin depender de los archivos del repo. Todo lo que
aquí se ejecuta es local y simulado: no hay WhatsApp/Meta/Ollama en vivo.
"""
import nbformat as nbf

nb = nbf.v4.new_notebook()
nb.metadata = {
    "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
    "language_info": {"name": "python", "version": "3.12.3"},
}

cells = [
    nbf.v4.new_markdown_cell(
        "# Challenge 3 — Agente de Atención a Pedidos\n"
        "\n"
        "**Curso:** DEV.F · Automatización Inteligente con WhatsApp (Módulo 2)  \n"
        "**Alumno:** Eduardo Sastre Flores — Seikoo Grupo de Consultorías (México)\n"
        "\n"
        "Agente de WhatsApp con **function calling de Llama**: consulta el estado "
        "real de un pedido (`consultar_pedido`) y responde preguntas frecuentes "
        "(`buscar_pregunta_frecuente`) sobre una base FAQ real. Las reglas de "
        "urgencia por cargo, escalamiento y saludo se aplican **sin pasar por "
        "Llama**. El webhook es FastAPI con `BackgroundTasks` y dedupe por `wamid`.\n"
        "\n"
        "**Honestidad:** en esta máquina no hay credenciales reales de Meta/WhatsApp "
        "ni servidor Ollama/Llama Stack en vivo. El notebook usa un LLM simulado "
        "(decide la herramienta por reglas) y todo se ejecuta en local. El despacho "
        "de herramientas sí es real: las funciones se ejecutan de verdad contra "
        "los datos locales y su resultado se devuelve al modelo antes de la "
        "respuesta final."
    ),
    nbf.v4.new_markdown_cell(
        "## 0. Setup\n"
        "\n"
        "Dependencias del reto: `fastapi`, `httpx`, `uvicorn`, `pytest` "
        "(ver `requirements.txt`). En Colab, instalar con pip si hace falta."
    ),
    nbf.v4.new_code_cell(
        "import json, re, threading, unicodedata\n"
        "from dataclasses import dataclass\n"
        "\n"
        "print('Setup listo: solo librerías estándar para esta demo autocontenida.')"
    ),
    nbf.v4.new_markdown_cell(
        "## 1. Datos de ejemplo (ficticios)\n"
        "\n"
        "Catálogo de 6 pedidos (mismo formato que el reto 1 + campo `total`) y "
        "base FAQ con 10 entradas (envíos, devoluciones, formas de pago, facturas). "
        "En el repo viven en `data/pedidos_ejemplo.json` y `data/faq.json`."
    ),
    nbf.v4.new_code_cell(
        "PEDIDOS = {\n"
        "    'PED-1001': {'numero': 'PED-1001', 'estado': 'enviado', 'cliente': 'Cliente Ejemplo 1', 'fecha': '2026-12-01', 'articulos': ['Playera azul talla M', 'Gorra negra'], 'total': 549.0},\n"
        "    'PED-1002': {'numero': 'PED-1002', 'estado': 'en tránsito', 'cliente': 'Cliente Ejemplo 2', 'fecha': '2026-12-02', 'articulos': ['Tenis deportivos talla 27'], 'total': 1299.0},\n"
        "    'PED-1003': {'numero': 'PED-1003', 'estado': 'entregado', 'cliente': 'Cliente Ejemplo 3', 'fecha': '2026-11-28', 'articulos': ['Mochila gris', 'Botella térmica'], 'total': 799.0},\n"
        "}\n"
        "FAQ = [\n"
        "    {'pregunta': '¿Cuánto tarda en llegar mi pedido?', 'respuesta': 'Los envíos tardan de 2 a 5 días hábiles dentro de México.', 'palabras_clave': ['envio', 'tarda', 'llegar', 'entrega']},\n"
        "    {'pregunta': '¿Cómo puedo devolver un producto?', 'respuesta': 'Tienes 30 días naturales desde la entrega para devolver un producto sin usar y en su empaque original.', 'palabras_clave': ['devolver', 'devolucion', 'reembolso', 'cambio']},\n"
        "    {'pregunta': '¿Qué formas de pago aceptan?', 'respuesta': 'Aceptamos tarjeta de crédito y débito, transferencia bancaria, pago en OXXO y Mercado Pago.', 'palabras_clave': ['pago', 'tarjeta', 'oxxo', 'transferencia']},\n"
        "    {'pregunta': '¿Cómo solicito mi factura?', 'respuesta': 'Envíanos tu número de pedido y tus datos fiscales (RFC, razón social, código postal y régimen fiscal).', 'palabras_clave': ['factura', 'facturar', 'rfc']},\n"
        "]\n"
        "print(f'Pedidos de ejemplo: {len(PEDIDOS)} | Entradas FAQ: {len(FAQ)} (10 en data/faq.json)')"
    ),
    nbf.v4.new_markdown_cell(
        "## 2. Herramientas y sus esquemas (function calling)\n"
        "\n"
        "Cada herramienta tiene su esquema JSON Schema (formato OpenAI), que es lo "
        "que se le pasa al modelo para que decida llamarla. `consultar_pedido` nunca "
        "inventa un estado: si el número no está en el catálogo, el estado es "
        "`\"no existe\"`."
    ),
    nbf.v4.new_code_cell(
        "def consultar_pedido(numero_pedido: str) -> dict:\n"
        "    numero = str(numero_pedido).strip().upper()\n"
        "    if not re.match(r'^PED-\\d{4}$', numero):\n"
        "        return {'numero': numero, 'estado': 'no existe'}\n"
        "    return dict(PEDIDOS.get(numero, {'numero': numero, 'estado': 'no existe'}))\n"
        "\n"
        "def _norm(texto: str) -> str:\n"
        "    texto = ''.join(c for c in unicodedata.normalize('NFD', texto.lower())\n"
        "                   if unicodedata.category(c) != 'Mn')\n"
        "    return re.sub(r'[^a-z0-9 ]', ' ', texto)\n"
        "\n"
        "def buscar_pregunta_frecuente(pregunta: str) -> dict:\n"
        "    palabras = set(_norm(pregunta).split())\n"
        "    mejor, puntaje_max = None, 0\n"
        "    for entrada in FAQ:\n"
        "        claves = set(entrada['palabras_clave'])\n"
        "        puntaje = len(palabras & claves)\n"
        "        if puntaje > puntaje_max:\n"
        "            mejor, puntaje_max = entrada, puntaje\n"
        "    if mejor is None:\n"
        "        return {'encontrada': False}\n"
        "    return {'encontrada': True, 'pregunta_faq': mejor['pregunta'], 'respuesta': mejor['respuesta'], 'puntaje': puntaje_max}\n"
        "\n"
        "ESQUEMA_CONSULTAR_PEDIDO = {'type': 'function', 'function': {'name': 'consultar_pedido', 'description': 'Consulta el estado real de un pedido. Úsala cuando el usuario pregunte por su pedido y te haya dado su número (formato PED-NNNN). Si no dio número, primero pídelo.', 'parameters': {'type': 'object', 'properties': {'numero_pedido': {'type': 'string', 'description': 'Número del pedido, formato PED-NNNN.'}}, 'required': ['numero_pedido']}}}\n"
        "ESQUEMA_BUSCAR_FAQ = {'type': 'function', 'function': {'name': 'buscar_pregunta_frecuente', 'description': 'Busca la respuesta en la base de preguntas frecuentes (envíos, devoluciones, pagos, facturas).', 'parameters': {'type': 'object', 'properties': {'pregunta': {'type': 'string', 'description': 'La pregunta del usuario.'}}, 'required': ['pregunta']}}}\n"
        "\n"
        "REGISTRO = {'consultar_pedido': (ESQUEMA_CONSULTAR_PEDIDO, consultar_pedido),\n"
        "            'buscar_pregunta_frecuente': (ESQUEMA_BUSCAR_FAQ, buscar_pregunta_frecuente)}\n"
        "print(consultar_pedido('PED-1002'))\n"
        "print(buscar_pregunta_frecuente('¿Cuánto tarda mi envío?'))"
    ),
    nbf.v4.new_markdown_cell(
        "## 3. Despacho de function calling (real, no simulado)\n"
        "\n"
        "El modelo devuelve una llamada a herramienta; `despachar()` la ejecuta de "
        "verdad y el resultado se devuelve al modelo (mensaje `role='tool'`) antes "
        "de la respuesta final. El LLM de esta demo es **simulado**: decide por "
        "reglas (número `PED-NNNN` → `consultar_pedido`; palabras de FAQ → "
        "`buscar_pregunta_frecuente`). Con `LLAMA_STACK_URL`/`OLLAMA_URL` el repo "
        "usa el cliente real de Llama 3.1 (`llama3.1:8b`)."
    ),
    nbf.v4.new_code_cell(
        "@dataclass\n"
        "class ToolCall:\n"
        "    name: str\n"
        "    arguments: dict\n"
        "\n"
        "def despachar(nombre: str, argumentos: dict):\n"
        "    \"\"\"Ejecuta DE VERDAD la herramienta pedida por el modelo.\"\"\"\n"
        "    if nombre not in REGISTRO:\n"
        "        raise ValueError(f'Herramienta desconocida: {nombre}')\n"
        "    return REGISTRO[nombre][1](**argumentos)\n"
        "\n"
        "def llm_simulado(mensajes):\n"
        "    \"\"\"LLM SIMULADO: decide la herramienta por detección de patrones.\"\"\"\n"
        "    for m in reversed(mensajes):\n"
        "        if m.get('role') == 'tool':\n"
        "            r = json.loads(m['content'])\n"
        "            if 'estado' in r:\n"
        "                return {'content': f\"Tu pedido {r['numero']} está {r['estado']}. Total: ${r.get('total', 0):,.2f} MXN.\" if r['estado'] != 'no existe' else f\"No encontré el pedido {r.get('numero', '')}.\", 'tool_call': None}\n"
        "            return {'content': r['respuesta'] if r.get('encontrada') else 'No encontré esa información en las preguntas frecuentes.', 'tool_call': None}\n"
        "    texto = next((m['content'] for m in reversed(mensajes) if m.get('role') == 'user'), '')\n"
        "    match = re.search(r'PED-\\d{4}', texto, re.IGNORECASE)\n"
        "    if match:\n"
        "        return {'content': '', 'tool_call': ToolCall('consultar_pedido', {'numero_pedido': match.group(0).upper()})}\n"
        "    if any(p in texto.lower() for p in ['envio', 'devolver', 'devolucion', 'pago', 'factura']):\n"
        "        return {'content': '', 'tool_call': ToolCall('buscar_pregunta_frecuente', {'pregunta': texto})}\n"
        "    return {'content': '¿Me puedes dar más detalles?', 'tool_call': None}\n"
        "\n"
        "def responder(texto_usuario: str) -> str:\n"
        "    mensajes = [{'role': 'user', 'content': texto_usuario}]\n"
        "    primera = llm_simulado(mensajes)\n"
        "    if primera['tool_call'] is None:\n"
        "        return primera['content']\n"
        "    llamada = primera['tool_call']\n"
        "    resultado = despachar(llamada.name, llamada.arguments)  # ejecución REAL\n"
        "    mensajes.append({'role': 'tool', 'content': json.dumps(resultado, ensure_ascii=False)})\n"
        "    return llm_simulado(mensajes)['content']\n"
        "\n"
        "print(responder('¿Cuál es el estado de mi pedido PED-1002?'))\n"
        "print(responder('¿Cuánto tarda en llegar mi envío?'))"
    ),
    nbf.v4.new_markdown_cell(
        "## 4. Reglas fijas SIN pasar por Llama\n"
        "\n"
        "Orden de prioridad: (a) urgencia por problema con un cargo (doble cargo, "
        "cargo no reconocido, fraude) → mensaje fijo de prioridad; (b) escalamiento "
        "si pide una persona; (c) saludo fijo si el mensaje es solo un saludo. "
        "Si habla de su pedido sin dar número, se le pide el número (nunca se inventa)."
    ),
    nbf.v4.new_code_cell(
        "MENSAJE_URGENCIA = '⚠️ Esto es prioritario: un cargo duplicado o no reconocido se trata de inmediato. Ya registré tu caso con prioridad alta y un asesor de pagos te contactará.'\n"
        "MENSAJE_ESCALAMIENTO = 'Claro, te paso con una persona de nuestro equipo. Un asesor te atenderá en cuanto esté disponible.'\n"
        "MENSAJE_SALUDO = '¡Hola! 👋 Soy el asistente virtual de la tienda. ¿En qué puedo ayudarte? Puedo consultar tu pedido (dime tu número PED-XXXX) o resolver dudas sobre envíos, devoluciones, pagos y facturas.'\n"
        "MENSAJE_PEDIR_NUMERO = 'Claro, te ayudo con tu pedido. ¿Me compartes tu número de pedido? Tiene el formato PED-XXXX, por ejemplo PED-1001.'\n"
        "\n"
        "def procesar_mensaje_demo(texto: str) -> str:\n"
        "    t = _norm(texto)\n"
        "    if any(p in t for p in ['me cobraron dos veces', 'doble cargo', 'cargo duplicado', 'cargo no reconocido', 'fraude', 'me clonaron']):\n"
        "        return MENSAJE_URGENCIA\n"
        "    if any(p in t for p in ['hablar con una persona', 'asesor', 'humano', 'agente', 'operador']):\n"
        "        return MENSAJE_ESCALAMIENTO\n"
        "    if t in {'hola', 'buenas tardes', 'buenos dias', 'buenas noches', 'buenas', 'que tal'}:\n"
        "        return MENSAJE_SALUDO\n"
        "    if 'pedido' in t and not re.search(r'PED-\\d{4}', texto, re.IGNORECASE):\n"
        "        return MENSAJE_PEDIR_NUMERO\n"
        "    return responder(texto)\n"
        "\n"
        "for ejemplo in ['Hola', 'Me cobraron dos veces', 'Quiero hablar con una persona', '¿Dónde está mi pedido?', '¿Cuál es el estado de mi pedido PED-1001?']:\n"
        "    print(f'Usuario: {ejemplo}')\n"
        "    print(f'Bot: {procesar_mensaje_demo(ejemplo)}\\n')"
    ),
    nbf.v4.new_markdown_cell(
        "## 5. Memoria por teléfono y lock por número (diseño del reto 2)\n"
        "\n"
        "Historial por teléfono recortado a los últimos 6 mensajes y un "
        "`threading.Lock` por teléfono: dos mensajes del mismo usuario nunca se "
        "procesan en paralelo, pero usuarios distintos sí."
    ),
    nbf.v4.new_code_cell(
        "class ConversationMemory:\n"
        "    def __init__(self, max_mensajes=6):\n"
        "        self._max, self._historiales, self._lock = max_mensajes, {}, threading.Lock()\n"
        "    def add(self, telefono, role, content):\n"
        "        with self._lock:\n"
        "            h = self._historiales.setdefault(telefono, [])\n"
        "            h.append({'role': role, 'content': content})\n"
        "            self._historiales[telefono] = h[-self._max:]\n"
        "    def get(self, telefono):\n"
        "        with self._lock:\n"
        "            return list(self._historiales.get(telefono, []))\n"
        "\n"
        "memoria = ConversationMemory()\n"
        "for i in range(9):\n"
        "    memoria.add('521550000001', 'user' if i % 2 == 0 else 'assistant', f'mensaje {i}')\n"
        "print('Historial recortado a 6:', [m['content'] for m in memoria.get('521550000001')])"
    ),
    nbf.v4.new_markdown_cell(
        "## 6. Webhook FastAPI\n"
        "\n"
        "En el repo (`webhook.py`): `GET /webhook` verifica el token de Meta y "
        "`POST /webhook` recibe los mensajes, ignora `wamid` duplicados y procesa "
        "cada mensaje en `BackgroundTasks` para responder 200 de inmediato. La "
        "función de envío es inyectable (`set_sender`) para tests. Aquí se muestra "
        "la extracción de mensajes de un payload de ejemplo (sin servidor en vivo)."
    ),
    nbf.v4.new_code_cell(
        "def extraer_mensajes(payload: dict):\n"
        "    mensajes = []\n"
        "    for entry in payload.get('entry', []) or []:\n"
        "        for change in entry.get('changes', []) or []:\n"
        "            for msg in (change.get('value', {}) or {}).get('messages', []) or []:\n"
        "                if msg.get('type') == 'text':\n"
        "                    mensajes.append((msg.get('from', ''), msg['text']['body'], msg.get('id')))\n"
        "    return mensajes\n"
        "\n"
        "payload_ejemplo = {'entry': [{'changes': [{'value': {'messages': [\n"
        "    {'type': 'text', 'from': '521550000001', 'id': 'wamid.EJEMPLO1', 'text': {'body': 'Hola'}}\n"
        "]}}]}]}\n"
        "print(extraer_mensajes(payload_ejemplo))"
    ),
    nbf.v4.new_markdown_cell(
        "## 7. Pruebas\n"
        "\n"
        "El repo incluye `tests/test_challenge3.py` (pytest, 19 pruebas): consulta de "
        "pedido existente e inexistente, FAQ de envíos y devoluciones, urgencia por "
        "cargo duplicado, escalamiento, saludo, lock por teléfono, dedupe por `wamid` "
        "y flujo completo con herramienta real. Aquí, las verificaciones clave."
    ),
    nbf.v4.new_code_cell(
        "assert consultar_pedido('PED-1002')['estado'] == 'en tránsito'\n"
        "assert consultar_pedido('PED-9999')['estado'] == 'no existe'\n"
        "assert '2 a 5 días hábiles' in buscar_pregunta_frecuente('¿Cuánto tarda mi envío?')['respuesta']\n"
        "assert '30 días' in buscar_pregunta_frecuente('¿Cómo devuelvo un producto?')['respuesta']\n"
        "assert procesar_mensaje_demo('Me cobraron dos veces').startswith('⚠️ Esto es prioritario')\n"
        "assert procesar_mensaje_demo('Hola').startswith('¡Hola!')\n"
        "assert 'en tránsito' in procesar_mensaje_demo('¿Cuál es el estado de mi pedido PED-1002?')\n"
        "print('Todas las verificaciones del notebook pasaron ✅')"
    ),
    nbf.v4.new_markdown_cell(
        "## Conclusión\n"
        "\n"
        "El agente combina function calling real (herramientas ejecutadas de verdad "
        "contra datos locales, con el resultado devuelto al modelo), reglas fijas "
        "deterministas para los casos sensibles (cargos, escalamiento, saludo), "
        "memoria por teléfono con recorte a 6 mensajes, lock por número y webhook "
        "FastAPI con dedupe por `wamid`. Pendiente para producción: conectar el "
        "cliente real de Llama Stack (`LLAMA_STACK_URL`/`OLLAMA_URL`) y las "
        "credenciales reales de WhatsApp Cloud API — nada de eso se ejecutó en vivo "
        "en este reto."
    ),
]

nb.cells = cells

if __name__ == "__main__":
    import os
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "challenge-3-atencion-pedidos.ipynb")
    with open(out, "w", encoding="utf-8") as f:
        nbf.write(nb, f)
    print(f"Notebook generado: {out} ({len(cells)} celdas)")
