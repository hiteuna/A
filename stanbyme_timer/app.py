"""Standalone deadline timer; deploy this file as a separate Streamlit app."""
from pathlib import Path

import streamlit as st

st.set_page_config(
    page_title="SK hynix AI 해커톤 · 종료 시각 타이머",
    page_icon="⏱️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# This app has one trusted, bundled HTML document. All timer controls and state
# stay inside the browser, so no per-second Streamlit rerun is needed.
st.markdown(
    """
    <style>
    html, body, .stApp {margin: 0; padding: 0; background: #140d18;}
    header[data-testid="stHeader"], footer, #MainMenu {display: none;}
    [data-testid="stMainBlockContainer"] {padding: 0; max-width: none;}
    iframe[title="Hackathon end-time timer"] {
        position: fixed; inset: 0; display: block; border: 0;
        width: 100vw; height: 100vh; z-index: 100;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.iframe(
    Path(__file__).with_name("timer.html"),
    height=900,
    alt="Hackathon end-time timer",
)
