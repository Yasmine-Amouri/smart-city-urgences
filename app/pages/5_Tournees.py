"""Page M5 · Tournée de ravitaillement à un véhicule sur la ville fictive."""

import sys
from itertools import pairwise
from pathlib import Path

import pandas as pd
import streamlit as st
from gurobipy import GurobiError
from streamlit_folium import st_folium

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from core.loader import load_file  # noqa: E402
from core.maps import create_map  # noqa: E402
from modules.m5_tournees.mocks import construire_trajets_mock  # noqa: E402
from modules.m5_tournees.model import solve  # noqa: E402

MOCKS = RACINE / "data" / "mocks"

st.set_page_config(page_title="M5 — Tournées de ravitaillement", layout="wide")


@st.cache_data(show_spinner=False)
def _charger_mocks():
    nodes = load_file(MOCKS / "nodes.csv")
    bases = load_file(MOCKS / "m3_bases.csv")
    distances, chemins = construire_trajets_mock(load_file(MOCKS / "roads.csv"))
    return nodes, bases, distances, chemins


st.title("M5 — Tournées de ravitaillement")
st.caption("Ville fictive · Un véhicule · Routes inondées fermées")

try:
    nodes, bases, distances, chemins = _charger_mocks()
except (OSError, ValueError) as erreur:
    st.error(f"Impossible de charger les données de démonstration. {erreur}")
    st.stop()

sites = nodes.loc[nodes["type"].eq("site")].set_index("site")
zones = nodes.loc[nodes["type"].eq("zone")].set_index("node")
bases_ouvertes = bases["base"].tolist()
if not bases_ouvertes or zones.empty:
    st.error("Le jeu de démonstration doit contenir une base ouverte et des zones à livrer.")
    st.stop()

base_defaut = bases_ouvertes.index("S02") if "S02" in bases_ouvertes else 0
points_defaut = [point for point in ("N01", "N05", "N08") if point in zones.index]

with st.sidebar.form("m5_parametres"):
    st.subheader("Paramètres de la tournée")
    base = st.selectbox(
        "Base de départ",
        bases_ouvertes,
        index=base_defaut,
        format_func=lambda site: f"{site} · {sites.at[site, 'nom']}",
    )
    points = st.multiselect(
        "Zones à livrer",
        zones.index.tolist(),
        default=points_defaut or zones.index[:3].tolist(),
        format_func=lambda point: f"{zones.at[point, 'zone']} · {zones.at[point, 'nom']}",
    )
    capacite = st.number_input("Capacité utile (t)", min_value=0.0, value=35.0, step=1.0)
    consommation = st.number_input(
        "Consommation (kWh/km)", min_value=0.0, value=1.2, step=0.1, format="%.2f"
    )
    lancer = st.form_submit_button("Calculer la tournée", type="primary", width="stretch")

if lancer or "m5_calcul" not in st.session_state:
    try:
        with st.spinner("Calcul de la tournée…"):
            resultat = solve(
                {"nodes": nodes, "distances": distances},
                {"m3": {"bases": bases}},
                {
                    "base": base,
                    "points": points,
                    "vehicule": "V1",
                    "capacite_t": capacite,
                    "kwh_par_km": consommation,
                },
            )
    except GurobiError:
        st.session_state["m5_calcul"] = (
            None, "Gurobi n’a pas pu résoudre le modèle. Vérifiez l’installation et la licence."
        )
    except (RuntimeError, ValueError) as erreur:
        st.session_state["m5_calcul"] = (None, str(erreur))
    else:
        st.session_state["m5_calcul"] = (resultat, None)

resultat, erreur = st.session_state["m5_calcul"]
if erreur is not None:
    st.error(erreur)
    st.stop()

kpis = resultat["kpis"]
distance, charge, energie, statut = st.columns(4)
distance.metric("Distance totale", f"{kpis['distance_km']:.1f} km")
charge.metric("Charge livrée", f"{kpis['charge_t']:.1f} t")
energie.metric("Énergie estimée", f"{kpis['kwh']:.1f} kWh")
statut.metric("Statut", "Optimal" if resultat["status"] == "optimal" else "Temps limite")
if resultat["status"] == "time_limit":
    st.warning(f"Tournée réalisable, gap du solveur de {kpis['gap']:.1%}.")

tournee = resultat["outputs"]["tournees"].sort_values("ordre")
parcours = tournee["point"].tolist()
etapes = list(pairwise(parcours))

# Pour la carte, développer chaque étape en nœuds routiers sans modifier les arrêts livrés.
trace = [parcours[0]]
for paire in etapes:
    trace.extend(chemins[paire][1:])
base_tournee = tournee["base"].iat[0]
trace_carte = pd.DataFrame({
    "vehicule": tournee["vehicule"].iat[0],
    "base": base_tournee,
    "ordre": range(1, len(trace) + 1),
    "point": trace,
})

carte, arrets = st.columns([3, 2], gap="large")
with carte:
    st.subheader("Carte de la tournée")
    st_folium(
        create_map(nodes, bases=bases.loc[bases["base"].eq(base_tournee)], tournees=trace_carte),
        height=490,
        use_container_width=True,
        returned_objects=[],
        key="m5_carte",
    )
    st.caption("La distance suit les chemins les plus rapides sur les routes ouvertes du jeu fictif.")

with arrets:
    st.subheader("Ordre des arrêts")
    noms = nodes.set_index("node")["nom"]
    distances_par_paire = distances.set_index(["origine", "destination"])["distance_km"]
    tableau = pd.DataFrame({
        "Étape": tournee["ordre"].tolist(),
        "Nœud": parcours,
        "Lieu": noms.loc[parcours].tolist(),
        "Distance (km)": [None, *(distances_par_paire.at[paire] for paire in etapes)],
    })
    st.dataframe(
        tableau,
        hide_index=True,
        width="stretch",
        column_order=("Étape", "Lieu", "Distance (km)"),
        column_config={
            "Étape": st.column_config.NumberColumn(width=50),
            "Lieu": st.column_config.TextColumn(width=165),
            "Distance (km)": st.column_config.NumberColumn("km", format="%.1f", width=64),
        },
    )
    st.download_button(
        "Télécharger les arrêts (CSV)",
        tableau.to_csv(index=False),
        file_name="m5_tournee.csv",
        mime="text/csv",
    )
