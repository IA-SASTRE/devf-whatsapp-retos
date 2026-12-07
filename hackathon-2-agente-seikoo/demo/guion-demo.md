# Guion de demo — Agente de WhatsApp Seikoo (5 minutos)

Hackathon 2 · DEV.F · Automatización Inteligente con WhatsApp

> Todo lo que se muestra en vivo es **SIMULADO** (chat local con LLM
> simulado y datos de ejemplo ficticios). No hay WhatsApp, Meta ni
> Ollama en vivo en esta máquina. Decirlo al inicio es parte de la demo.

## 0:00–0:45 — El problema

> "Un cliente de Seikoo escribe por WhatsApp: *¿ya salió mi
> cotización?* Hoy esa pregunta la responde una persona, buscando el
> folio en archivos. Si son diez clientes a la vez, diez búsquedas.
> Y si el mensaje es *hubo un accidente en la planta*, no puede esperar
> a que alguien lo lea: necesita una respuesta de prioridad inmediata."

Mostrar el problema: tres mensajes típicos (estatus de cotización, duda
de un curso, accidente) y el costo de responderlos a mano, uno por uno,
sin contexto.

## 0:45–2:00 — La solución (demo en vivo, simulada)

Abrir la demo de Streamlit (`streamlit run app_streamlit.py`) y mostrar,
en orden:

1. **Saludo:** escribir `Hola` → mensaje fijo de bienvenida.
2. **Estatus con folio:** `¿Cuál es el estatus de mi cotización
   COT-SKO-92-2026?` → el agente llama a `consultar_cotizacion`, la
   herramienta devuelve el estatus real del JSON de ejemplo
   (**aprobada**, $74,704 MXN) y la respuesta lo incluye. Repetir con
   un folio inexistente (`COT-SKO-00-0000`) para mostrar que dice que
   no lo encuentra, en vez de inventar.
3. **FAQ:** `¿Qué cursos ofrecen?` → `buscar_pregunta_frecuente`
   devuelve la respuesta de la base de FAQ.
4. **Urgencia:** `Hubo un accidente grave en la planta, ayuda urgente`
   → mensaje fijo de PRIORIDAD con 911, sin pasar por el LLM.
5. **Escalamiento:** `Quiero hablar con un asesor` → mensaje fijo de
   conexión con asesor.

Señalar en cada paso qué parte del módulo se está viendo (reglas,
function calling, memoria: preguntar `¿y el monto?` después del folio
para mostrar que recuerda el contexto).

## 2:00–3:15 — Decisiones técnicas

- **Reglas antes que LLM:** urgencia, escalamiento y saludo son mensajes
  fijos. En una emergencia no se apuesta a que el modelo "decida" bien.
- **Function calling real:** el estatus y el monto salen de la
  herramienta y del JSON, nunca del modelo. Si el folio no existe, la
  herramienta lo dice.
- **Memoria de 6 mensajes + lock por teléfono:** contexto suficiente
  para una conversación, sin crecer sin límite; un número se procesa
  en orden, dos clientes distintos en paralelo.
- **Dedupe por `wamid`:** Meta reenvía webhooks; sin dedupe el cliente
  recibiría la respuesta dos veces.
- **LLM abstraído:** la interfaz `LLMClient` tiene `LlamaStackClient`
  (Llama 3.1 8B) y `SimulatedLLM` (fallback determinista para demo y
  tests). Cambiar de proveedor es cambiar una clase.
- **Errores:** cualquier fallo → mensaje genérico, sin filtrar el
  error interno al cliente.

## 3:15–4:15 — Lo que no salió a la primera

- La primera versión dejaba que el LLM redactara el estatus "de
  memoria": inventaba montos. Solución: function calling obligatorio
  para folios; el modelo solo redacta lo que devuelve la herramienta.
- El dedupe se probó con el mismo `wamid` dos veces: al principio el
  segundo envío volvía a responder. Solución: set de wamids procesados
  antes de encolar el trabajo en background.
- La FAQ devolvía la primera pregunta con cualquier palabra común
  ("qué", "de"). Solución: stopwords + puntuación por palabras clave
  con bonus por clave compuesta (`nom-035`).

## 4:15–5:00 — Cierre y trabajo futuro

> "El agente ya responde estatus con folio, FAQ, urgencia y
> escalamiento, con memoria y sin duplicados. Siguiente paso: conectar
> el webhook real de Meta, sustituir el JSON de ejemplo por la base
> real de cotizaciones con autenticación del cliente, y persistir la
> memoria y el dedupe en base de datos."

Preguntas del jurado. Recordar: los datos mostrados son de ejemplo
ficticios; ningún cliente real está en la demo.
