"""Landing page for the Smart City emergency-planning app."""

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

st.set_page_config(page_title="Smart City — Urgences", layout="wide")
st.title("Smart City — Gestion des urgences")
st.write(
    "Cette application regroupe les modules de préparation aux inondations et "
    "de gestion des urgences. Choisissez une page dans le menu à gauche."
)

st.subheader("Par où commencer ?")
st.markdown(
    "- **Budget** : répartir le budget de préparation entre les catégories.\n"
    "- **Bases** : choisir les bases de secours et visualiser les résultats sur une carte."
)
st.page_link("pages/5_Tournees.py", label="M5 — Calculer une tournée de ravitaillement")
