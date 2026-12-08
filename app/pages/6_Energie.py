"""Page M6 — Production d'énergie de crise."""
import sys
import time
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from core.export import exporter_m6_csv, exporter_m6_excel  # noqa: E402
from modules.m6_energie.model import MOCKS, solve  # noqa: E402

SCENARIOS = {
    "Normal (données mock)": {},
    "Panne partielle du groupe (× 0,5)": {"groupe": 0.5},
    "Groupe hors service (× 0)": {"groupe": 0.0},
}

st.title("M6 — Production d'énergie de crise")
st.caption("Données : ville fictive (fichiers `data/mocks/m6_*.csv`).")

with st.expander("Données utilisées"):
    fichier = st.selectbox(
        "Fichier à afficher",
        ["m6_sources.csv", "m6_capacites.csv", "m6_sites.csv", "m6_demande.csv"],
    )
    st.dataframe(pd.read_csv(MOCKS / fichier), width="stretch")

st.subheader("Paramètres")
scenario = st.selectbox("Scénario de données", list(SCENARIOS))
budget = st.slider("Budget carburant B_energie (DT)", 0, 400000, 200000, 10000)
capacite_batterie = st.slider("Capacité des batteries (kWh)", 0, 600, 300, 50)

if st.button("Résoudre M6"):
    debut = time.perf_counter()
    res = solve(
        {},
        {"budgets": {"B_energie": budget}},
        {"S_max_kwh": capacite_batterie, "facteur_capacite": SCENARIOS[scenario]},
    )
    duree = time.perf_counter() - debut

    if res["status"] != "optimal":
        st.error(f"Statut : {res['status']} (le problème n'a pas de solution optimale).")
    else:
        k = res["kpis"]
        st.subheader("KPI")
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Statut", res["status"])
        c2.metric("Coût total (DT)", f"{k['cout_total_dt']:.0f}")
        c3.metric("Délestage (kWh)", f"{k['energie_delestee_kwh']:.0f}")
        c4.metric("Délestage critique (kWh)", f"{k['energie_delestee_critique_kwh']:.0f}")
        c5.metric("Temps de calcul (s)", f"{duree:.3f}")
        st.caption(f"Gap : {k['gap']:.2f} % (problème linéaire : solution exacte).")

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
        st.plotly_chart(fig)

        st.subheader("Tableaux de résultats")
        st.dataframe(res["tables"]["production"], width="stretch")
        st.dataframe(delestage, width="stretch")

        st.subheader("Exports")
        st.download_button(
            "Excel (tous les tableaux)",
            data=exporter_m6_excel(res),
            file_name="m6_energie.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        st.download_button(
            "CSV : production",
            data=exporter_m6_csv(res["tables"]["production"]),
            file_name="m6_production.csv",
            mime="text/csv",
        )
        st.download_button(
            "CSV : délestage",
            data=exporter_m6_csv(delestage),
            file_name="m6_delestage.csv",
            mime="text/csv",
        )