"""Demo web (Streamlit) — chat SIMULADO, sin WhatsApp real.

Usa SimulatedLLM y los datos de ejemplo (ficticios). Es solo una
demostración local del agente: ningún mensaje sale a WhatsApp.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import streamlit as st

from app.agente import AgenteSeikoo
from app.llm_client import SimulatedLLM

st.set_page_config(page_title="Seikoo — Asistente WhatsApp (demo)", page_icon="🦺")
st.title("🦺 Seikoo — Asistente por WhatsApp")
st.warning(
    "⚠️ **DEMO SIMULADA (modo local):** este chat NO está conectado a "
    "WhatsApp ni a Meta. Usa un LLM simulado y cotizaciones de ejemplo "
    "ficticias. Ningún mensaje se envía a un cliente real."
)

if "agente" not in st.session_state:
    st.session_state.agente = AgenteSeikoo(llm=SimulatedLLM())
if "historial" not in st.session_state:
    st.session_state.historial = []

telefono = st.text_input("Número de teléfono (simulado)", value="5215500000000")

ejemplos = [
    "Hola",
    "¿Cuál es el estatus de mi cotización COT-SKO-86-2026?",
    "¿Qué cursos ofrecen?",
    "¿Qué es la NOM-036-1?",
    "Quiero hablar con un asesor",
    "Hubo un accidente en la planta, ayuda urgente",
]
cols = st.columns(3)
for i, ejemplo in enumerate(ejemplos):
    if cols[i % 3].button(ejemplo, key=f"ej-{i}"):
        st.session_state.historial.append(("user", ejemplo))
        respuesta = st.session_state.agente.procesar_mensaje(telefono, ejemplo)
        st.session_state.historial.append(("assistant", respuesta))

for rol, texto in st.session_state.historial:
    with st.chat_message("user" if rol == "user" else "assistant"):
        st.write(texto)

if mensaje := st.chat_input("Escribe tu mensaje (simulado)..."):
    st.session_state.historial.append(("user", mensaje))
    respuesta = st.session_state.agente.procesar_mensaje(telefono, mensaje)
    st.session_state.historial.append(("assistant", respuesta))
    st.rerun()

st.caption(
    "Datos de ejemplo ficticios (folios COT-SKO-86-2026, COT-SKO-91-2026, "
    "COT-SKO-92-2026 y COT-SKO-93-2026). Para WhatsApp real configura "
    "las variables de entorno de .env.example y usa app/webhook.py."
)
