"""M2 — Placement optimal des capteurs d'inondation."""

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.loader import LISTE_GOUVERNORATS, load_directory
from core.maps import create_map
from modules.m2_capteurs.model import solve

st.set_page_config(page_title="M2 — Capteurs", layout="wide")
st.title("M2 — Placement optimal des capteurs d'inondation")
st.write(
    "Optimisation sous Gurobi du déploiement des capteurs hydrométéorologiques "
    "afin de maximiser la population pondérée par le risque d'inondation."
)

# --- Barre latérale : Paramètres ---
st.sidebar.header("Paramètres M2")

source_donnees = st.sidebar.radio(
    "Jeu de données",
    options=["Données réelles (par gouvernorat)", "Mocks de test"],
    index=0,
)

if source_donnees == "Données réelles (par gouvernorat)":
    default_idx = LISTE_GOUVERNORATS.index("Tunis") if "Tunis" in LISTE_GOUVERNORATS else 0
    gouvernorat = st.sidebar.selectbox(
        "Gouvernorat",
        options=LISTE_GOUVERNORATS,
        index=default_idx,
    )
    data = load_directory(ROOT / "data" / "base", gouvernorat=gouvernorat)
else:
    gouvernorat = "Mocks"
    data = load_directory(ROOT / "data" / "mocks")

b_capteurs = st.sidebar.slider(
    "Budget capteurs (DT)",
    min_value=20_000,
    max_value=200_000,
    value=100_000,
    step=5_000,
)

rayon_km = st.sidebar.slider(
    "Rayon de couverture d'un capteur (km)",
    min_value=1.0,
    max_value=15.0,
    value=6.5,
    step=0.5,
)

limiter_pmax = st.sidebar.checkbox("Limiter le nombre maximal de capteurs (P_max)", value=False)
p_max = (
    st.sidebar.number_input("Nombre max de capteurs (P_max)", min_value=1, max_value=20, value=5)
    if limiter_pmax
    else None
)

# --- Résolution ---
params = {
    "B_capteurs": float(b_capteurs),
    "rayon_km": float(rayon_km),
    "heure_detection_couverte_h": 0.5,
    "heure_detection_non_couverte_h": 4.0,
}
if p_max is not None:
    params["P_max"] = int(p_max)

res = solve(data=data, upstream={}, params=params)

if str(res["status"]).lower() != "optimal":
    st.error(f"Statut de résolution non optimal : {res['status']}")
    st.stop()

kpis = res["kpis"]
outputs = res["outputs"]
capteurs_df = outputs["capteurs"]
couverture_df = outputs["couverture"]
details_sites_df = res["tables"]["details_sites"]

# --- Indicateurs clés (KPI) ---
st.subheader(f"Résultats — {gouvernorat}")

nb_sites = len(data["nodes"][data["nodes"]["type"].str.lower() == "site"])
nb_zones = len(couverture_df)
zones_couvertes = int(couverture_df["couverte"].sum())
cout_total = float(kpis.get("budget_utilise_dt", 0.0))

col1, col2, col3, col4 = st.columns(4)
col1.metric("Capteurs installés", f"{len(capteurs_df)} / {nb_sites}")
col2.metric("Budget utilisé", f"{cout_total:,.0f} DT", delta=f"sur {b_capteurs:,.0f} DT", delta_color="off")
col3.metric("Zones couvertes", f"{zones_couvertes} / {nb_zones}")
col4.metric("Population couverte", f"{kpis.get('taux_couverture_pop_pct', 0.0):.1f} %")

# --- Carte Folium ---
st.subheader("Carte des capteurs et zones couvertes")
carte = create_map(
    nodes=data["nodes"],
    couverture=couverture_df,
    capteurs=capteurs_df,
    zoom_start=10 if gouvernorat != "Mocks" else 11,
)
st.components.v1.html(carte._repr_html_(), height=520)

# --- Tableaux détaillés ---
st.subheader("Détails de la solution")
tab1, tab2 = st.tabs(["Capteurs sélectionnés", "Couverture par zone"])

with tab1:
    if details_sites_df.empty:
        st.info("Aucun capteur installé pour ce budget.")
    else:
        st.dataframe(details_sites_df, use_container_width=True, hide_index=True)

with tab2:
    st.dataframe(couverture_df, use_container_width=True, hide_index=True)