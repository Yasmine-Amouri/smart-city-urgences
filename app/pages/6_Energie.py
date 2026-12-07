"""Page M6 — Production d'énergie de crise."""
import sys
from pathlib import Path

import plotly.express as px
import streamlit as st

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from modules.m6_energie.model import solve  # noqa: E402

st.title("M6 — Production d'énergie de crise")

budget = st.slider("Budget carburant B_energie (DT)", 0, 400000, 200000, 10000)
capacite_batterie = st.slider("Capacité des batteries (kWh)", 0, 600, 300, 50)

if st.button("Résoudre M6"):
    res = solve({}, {"budgets": {"B_energie": budget}}, {"S_max_kwh": capacite_batterie})
    st.write(f"Statut : **{res['status']}**")
    if res["status"] == "optimal":
        k = res["kpis"]
        col1, col2, col3 = st.columns(3)
        col1.metric("Coût total (DT)", f"{k['cout_total_dt']:.0f}")
        col2.metric("Énergie délestée (kWh)", f"{k['energie_delestee_kwh']:.0f}")
        col3.metric("Délestage critique (kWh)", f"{k['energie_delestee_critique_kwh']:.0f}")

        production = res["tables"]["production"]
        fig = px.bar(production, x="periode", y="kw", color="source",
                     title="Production par période (kW)")
        st.plotly_chart(fig, width="stretch")

        st.subheader("Délestage")
        st.dataframe(res["tables"]["delestage"], width="stretch")