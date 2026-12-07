# Ejemplo de sesión — Agente de WhatsApp Seikoo

> **TODOS los intercambios de abajo son SIMULADOS** (chat local con
> `SimulatedLLM` y datos de ejemplo ficticios). Ningún mensaje se envió
> a WhatsApp ni lo recibió un cliente real. Los folios y clientes son
> datos de ejemplo ficticios.

## 1. Estatus de cotización con folio

**Cliente (simulado):** ¿Cuál es el estatus de mi cotización COT-SKO-92-2026?

**Agente (simulado):** Tu cotización COT-SKO-92-2026 está en estatus:
*aprobada*. Servicio: Estudio ergonómico NOM-036-1-STPS-2018 (23 puestos
de trabajo). Monto: $74,704.00 MXN. Fecha: 2026-12-01. ¿Te ayudo con algo
más?

*(El agente llamó a `consultar_cotizacion(folio="COT-SKO-92-2026")` y la
herramienta devolvió el estatus real del JSON de ejemplo; el LLM solo lo
redactó.)*

## 2. FAQ de cursos

**Cliente (simulado):** ¿Qué cursos ofrecen?

**Agente (simulado):** Ofrecemos cursos de seguridad y salud en el
trabajo, ergonomía, NOM-035, NOM-036-1, NOM-030, brigadas de emergencia,
metrología e ISO/IEC 17025, entre otros. Los cursos pueden ser
presenciales o virtuales y se emite constancia DC-3 cuando aplica. Pide
tu cotización con el folio o escribe "asesor" para que te armemos una
propuesta.

*(El agente llamó a `buscar_pregunta_frecuente(pregunta="¿Qué cursos
ofrecen?")` y devolvió la FAQ `faq-01`.)*

## 3. Escalamiento a asesor

**Cliente (simulado):** Quiero hablar con un asesor, por favor

**Agente (simulado):** Claro, te conecto con un asesor de Seikoo. Un
asesor te atenderá en horario de oficina (lunes a viernes, 9:00 a 18:00
h, hora del centro de México). Por favor cuéntame brevemente tu caso
para que el asesor llegue con contexto. 🙏

*(Mensaje fijo de escalamiento: no pasó por el LLM.)*

## 4. Saludo

**Cliente (simulado):** Hola

**Agente (simulado):** ¡Hola! 👋 Soy el asistente de Seikoo Grupo de
Consultorías. Puedo ayudarte con el estatus de tu cotización (dime tu
folio, por ejemplo COT-SKO-86-2026), con preguntas frecuentes sobre
nuestros cursos, estudios y normas, o conectarte con un asesor. ¿En qué
te ayudo?

*(Mensaje fijo de saludo: no pasó por el LLM.)*
