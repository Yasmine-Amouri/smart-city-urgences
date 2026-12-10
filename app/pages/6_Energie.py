"""Page M6 — Production d'énergie de crise (PL).

Structure « page type » (core/ui.py) : 1) données, 2) paramètres, 3) Résoudre,
4) KPI, 5) graphique, 6) tableaux + export. Le modèle (modules/m6_energie) ne
change pas : la page ne fait que la mise en forme commune. M6 lit lui-même
data/mocks/m6_*.csv, la section Données les montre donc sans import.
"""
import sys
import time
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from core.ui import (configurer_page, entete, kpis_solveur, ligne_kpi,  # noqa: E402
                     navigation, tableaux_et_export)
from modules.m6_energie.model import MOCKS, solve  # noqa: E402

# Chaque scénario donne les paramètres passés à solve() (mêmes noms que core/scenarios.py)
SCENARIOS = {
    "Normal (données mock)": {},
    "S2 — Panne de la centrale principale (réseau × 0)": {"facteur_capacite": {"reseau": 0.0}},
    "S4 — Carburant +30 %": {"facteur_cout_carburant": 1.3},
    "Panne partielle du groupe (× 0,5)": {"facteur_capacite": {"groupe": 0.5}},
    "Groupe hors service (× 0)": {"facteur_capacite": {"groupe": 0.0}},
}
FICHIERS = ["m6_sources.csv", "m6_capacites.csv", "m6_sites.csv", "m6_demande.csv"]

configurer_page("M6 — Énergie de crise")
entete("M6", "Production d'énergie de crise",
       "Quelles sources faire tourner à chaque période, et quand stocker ou délester, "
       "pour alimenter les sites critiques au moindre coût.")
navigation()

# ---- 1) Données -------------------------------------------------------------
with st.expander("1. Données", expanded=False):
    st.caption("Ville fictive : fichiers `data/mocks/m6_*.csv`, lus directement par le modèle M6.")
    fichier = st.selectbox("Fichier à afficher", FICHIERS)
    st.dataframe(pd.read_csv(MOCKS / fichier), width="stretch", hide_index=True)

# ---- 2) Paramètres (barre latérale) ----------------------------------------
with st.sidebar:
    st.header("2. Paramètres")
    scenario = st.selectbox("Scénario de données", list(SCENARIOS))
    budget = st.slider("Budget carburant B_energie (DT)", 0, 400000, 200000, 10000)
    capacite_batterie = st.slider("Capacité des batteries (kWh)", 0, 600, 300, 50)
    lancer = st.button("3. Résoudre", type="primary", width="stretch")

# ---- 3) Résolution ----------------------------------------------------------
cle = (scenario, budget, capacite_batterie)
if lancer:
    debut = time.perf_counter()
    res = solve(
        {},
        {"budgets": {"B_energie": budget}},
        {"S_max_kwh": capacite_batterie, **SCENARIOS[scenario]},
    )
    res.setdefault("temps_s", time.perf_counter() - debut)
    st.session_state["m6_resultat"] = res
    st.session_state["m6_cle"] = cle

res = st.session_state.get("m6_resultat")
if res is None:
    st.info("Réglez les paramètres dans la barre latérale puis cliquez sur « 3. Résoudre ».")
    st.stop()
if st.session_state.get("m6_cle") != cle:
    st.warning("Les paramètres ont changé depuis la dernière résolution : relancez "
               "« 3. Résoudre » pour mettre les résultats à jour.")

# ---- 4) KPI -----------------------------------------------------------------
kpis_solveur(res, "DT")
if res["status"] != "optimal":
    st.error(f"Statut : {res['status']} (le problème n'a pas de solution optimale).")
    st.stop()
k = res["kpis"]
ligne_kpi([
    ("Coût total", f"{k['cout_total_dt']:,.0f} DT".replace(",", " ")),
    ("Délestage", f"{k['energie_delestee_kwh']:,.0f} kWh".replace(",", " ")),
    ("Délestage critique", f"{k['energie_delestee_critique_kwh']:,.0f} kWh".replace(",", " ")),
])
st.caption(f"Gap : {k['gap']:.2f} % (problème linéaire : solution exacte).")

# ---- 5) Graphique -----------------------------------------------------------
st.subheader("Production et délestage par période")
production = res["tables"]["production"].rename(columns={"kw": "valeur"})
production["type"] = production["source"]
delestage = res["tables"]["delestage"]
# Délestage en kW moyens (kWh / 2 h) pour l'empiler avec la production
dl = (delestage.groupby("periode", as_index=False)["kwh"].sum()
      .assign(valeur=lambda d: d["kwh"] / 2, type="délestage")
      .drop(columns="kwh"))
graphique = pd.concat([production[["periode", "type", "valeur"]],
                       dl[["periode", "type", "valeur"]]])
fig = px.bar(graphique, x="periode", y="valeur", color="type",
             labels={"valeur": "kW", "periode": "Période (2 h)", "type": "Source"})
st.plotly_chart(fig, width="stretch")

# ---- 6) Tableaux + export ---------------------------------------------------
st.subheader("Résultats")
tableaux_et_export(res["tables"], k, "m6_energie",
                   libelles={"production": "Production", "delestage": "Délestage"})
