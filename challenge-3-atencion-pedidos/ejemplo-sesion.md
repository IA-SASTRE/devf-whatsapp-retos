# Ejemplo de sesión — Challenge 3: Agente de Atención a Pedidos

> **Todos los intercambios de este archivo son SIMULADOS** (etiquetados como tales).
> Se generaron en local con el LLM simulado (`SimulatedLLM`) y los datos
> ficticios de ejemplo. No hubo ninguna conversación real por WhatsApp ni
> ejecución en vivo contra Meta, Ollama o Llama Stack.

## 1. Consulta de pedido con número (SIMULADO)

**Cliente (SIMULADO):** ¿Cuál es el estado de mi pedido PED-1002?

**Bot (SIMULADO):** Tu pedido PED-1002 está en tránsito. Cliente: Cliente Ejemplo 2. Fecha: 2026-12-02. Artículos: Tenis deportivos talla 27. Total: $1,299.00 MXN.

*Flujo real en local: el modelo (simulado) pidió `consultar_pedido` con `{"numero_pedido": "PED-1002"}`, la herramienta se ejecutó de verdad contra `data/pedidos_ejemplo.json` y el resultado se devolvió al modelo antes de la respuesta final.*

## 2. Pregunta frecuente de devoluciones (SIMULADO)

**Cliente (SIMULADO):** ¿Cómo puedo devolver un producto?

**Bot (SIMULADO):** Tienes 30 días naturales desde la entrega para devolver un producto sin usar y en su empaque original. Escríbenos con tu número de pedido y te enviamos la guía de devolución. El reembolso se refleja en 5 a 10 días hábiles.

*Flujo real en local: el modelo (simulado) pidió `buscar_pregunta_frecuente` y la herramienta encontró la entrada de devoluciones en `data/faq.json` por coincidencia de palabras clave.*

## 3. Cargo duplicado — urgencia fija (SIMULADO)

**Cliente (SIMULADO):** Me cobraron dos veces en mi tarjeta

**Bot (SIMULADO):** ⚠️ Esto es prioritario: un cargo duplicado o no reconocido se trata de inmediato. Ya registré tu caso con prioridad alta y un asesor de pagos te contactará en cuanto esté disponible. Por favor, no compartas por este chat los datos completos de tu tarjeta; solo tu número de pedido, si lo tienes. Si el cargo sigue apareciendo, repórtalo también a tu banco.

*Esta regla NO pasa por Llama: es una regla fija determinista que se evalúa antes de llamar al modelo.*

## 4. Saludo (SIMULADO)

**Cliente (SIMULADO):** Hola

**Bot (SIMULADO):** ¡Hola! 👋 Soy el asistente virtual de la tienda. ¿En qué puedo ayudarte? Puedo consultar el estado de tu pedido (dime tu número PED-XXXX) o resolver dudas sobre envíos, devoluciones, formas de pago y facturas.

*También es una regla fija: el mensaje es solo un saludo, así que no se llama al modelo.*
