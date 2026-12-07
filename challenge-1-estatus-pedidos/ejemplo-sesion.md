# Ejemplo de sesión — SIMULADO

> **Aviso de honestidad:** los 4 intercambios de abajo son **SIMULADOS**.
> Se generaron en local con `SimulatedLLM` (reglas deterministas, no un
> modelo real) y con los pedidos ficticios de `data/pedidos_ejemplo.json`.
> No hubo ninguna conversación real por WhatsApp, ni llamada a Meta,
> Ollama o Llama Stack. Para reproducirlos:
> `python -c "from llm_client import generar_respuesta; ..."` o
> `pytest tests/test_challenge1.py -v`.

Teléfono de ejemplo (ficticio): +52 1 55 0000 0001

---

## 1. Saludo — el usuario escribe solo "hola" (mejora 1)

**Usuario:** hola

**Asistente:** ¡Hola! 👋 Soy el asistente de estatus de pedidos. Escríbeme tu número
de pedido (por ejemplo, PED-1002) y te digo en qué estado está: enviado, en
tránsito o entregado.

## 2. Consulta con número en tránsito

**Usuario:** ¿Cuál es el estatus de mi pedido PED-1002?

**Asistente:** Tu pedido PED-1002 está en tránsito 🚚. Fue enviado el 2026-12-02
y va en camino. Te avisaremos cuando sea entregado.

## 3. Pedido entregado (mejora 2)

**Usuario:** ¿Ya llegó mi pedido PED-1003?

**Asistente:** ¡Buenas noticias! 🎉 Tu pedido PED-1003 ya fue entregado el
2026-11-28. Esperamos que disfrutes tu compra. Si algo no está bien con tu
pedido, escríbenos y con gusto te ayudamos.

## 4. Consulta sin número — el asistente pide el número

**Usuario:** ¿Cuál es el estatus de mi pedido?

**Asistente:** Claro, con gusto te ayudo con el estatus de tu pedido. ¿Me
compartes tu número de pedido? Tiene el formato PED-1001, por ejemplo: PED-1002.
