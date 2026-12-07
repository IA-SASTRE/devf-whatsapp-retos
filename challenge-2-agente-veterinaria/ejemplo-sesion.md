# Ejemplo de sesión — Agente de la Veterinaria Huellitas

> ⚠️ **Sesión SIMULADA.** Número de teléfono ficticio (`5215500000001`),
> LLM simulado (`SimulatedLLM`, respuestas con prefijo `[SIMULADO]`).
> No hubo interacción real con WhatsApp, Meta, Ollama ni Llama Stack.
> La sesión se reproduce con `AgenteVeterinaria(llm=SimulatedLLM())`.

## 1. Saludo

**Usuario:** Hola

**Agente:** ¡Hola! 👋 Soy el asistente virtual de la Veterinaria Huellitas. ¿En qué puedo ayudarte? Puedo agendar citas, resolver dudas sobre vacunas, desparasitación y cuidados de tu mascota.

*(Respuesta de regla fija: el mensaje es solo un saludo, no pasa por el LLM.)*

## 2. Cita con contexto: el agente recuerda nombre y raza

**Usuario:** Mi perro se llama Max, es un labrador

**Agente:** [SIMULADO] Anotado: tu mascota Max. ¿En qué más puedo ayudarte?

**Usuario:** Quiero una cita para él mañana

**Agente:** [SIMULADO] Perfecto, te agendo la cita para Max para mañana. ¿Prefieres por la mañana o por la tarde?

*(El agente recuerda "Max" del turno anterior gracias a la memoria por teléfono; el historial se conserva hasta 6 mensajes.)*

## 3. Emergencia médica

**Usuario:** Ayuda, mi perro sangra mucho

**Agente:** ⚠️ Esto suena como una urgencia médica para tu mascota. Por favor, ven de inmediato a la clínica o llama al veterinario de guardia. Si tu mascota no respira, sangra mucho o se tragó algo peligroso, no esperes: acude cuanto antes. Estamos en Av. Ejemplo 123, abiertos de lunes a sábado de 9:00 a 19:00.

*(Respuesta de regla fija: urgencia médica, sin pasar por el LLM. Prioridad sobre cualquier otra regla.)*

## 4. Pedir hablar con una persona

**Usuario:** Quiero hablar con una persona

**Agente:** Claro, te paso con una persona de nuestro equipo. Un asesor de la veterinaria te atenderá en cuanto esté disponible. Si prefieres, también puedes llamarnos directamente al teléfono de la clínica.

*(Respuesta de regla fija: escalamiento, sin pasar por el LLM.)*

## 5. Fallo del LLM (simulado): el bot nunca se queda mudo

**Usuario:** Quiero agendar una cita

**Agente:** Lo siento, en este momento no puedo procesar tu mensaje. Por favor, inténtalo de nuevo en unos minutos o contacta directamente a la clínica. Gracias por tu paciencia.

*(Con un LLM que lanza excepción, el agente registra la causa en `errores_procesamiento` — `{"telefono": "5215500000001", "causa": "llama_stack"/"ollama"/"interna", "detalle": "...", "timestamp": "..."}` — y devuelve este mensaje genérico.)*
