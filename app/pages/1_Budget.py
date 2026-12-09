import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st
import plotly.express as px

# Retrouve la racine du projet à partir de l'emplacement de cette page.
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.loader import LISTE_GOUVERNORATS, load_directory  # noqa: E402
from modules.m1_budget.model import solve  # noqa: E402

BASE = ROOT / "data" / "base"
SYNTHETIC = ROOT / "data" / "synthetic"

st.set_page_config(page_title="M1 — Budget", layout="wide")

st.title("M1 — Allocation du budget de préparation")
st.write(
    "M1 répartit un budget entre des projets synthétiques positionnés sur les zones "
    "réelles du gouvernorat sélectionné."
)

gouvernorat = st.selectbox(
    "Gouvernorat",
    options=LISTE_GOUVERNORATS,
    index=LISTE_GOUVERNORATS.index("Grand Tunis"),
)
nodes_region = load_directory(BASE, gouvernorat=gouvernorat)["nodes"]
zones_region = nodes_region.loc[nodes_region["type"] == "zone"].copy()
ids_zones = set(zones_region["zone"].dropna().astype(str))
projets_tunisie = pd.read_csv(SYNTHETIC / "m1_projets.csv")
projets = projets_tunisie.loc[projets_tunisie["zone"].isin(ids_zones)].copy()

with open(SYNTHETIC / "m1_budget.json", encoding="utf-8") as fichier:
    parametres = json.load(fichier)
parametres["zones_risque_eleve"] = zones_region.loc[
    pd.to_numeric(zones_region["risque"], errors="coerce")
    >= parametres["seuil_risque_eleve"],
    "zone",
].dropna().astype(str).tolist()

# Affiche quelques informations sur les données.
st.subheader("Paramètres du budget")
budget_total = st.slider(
    "Budget total disponible (DT)",
    min_value=800_000,
    max_value=parametres["B_total"],
    value=parametres["B_total"],
    step=50_000,
    format="%d DT",
    help="800 000 DT correspond au budget réduit de 20 % prévu dans S3.",
)

st.subheader("Projets candidats")
st.caption(f"{len(zones_region)} zones prioritaires · {len(projets)} projets synthétiques")
st.dataframe(projets, use_container_width=True)

st.subheader("Enveloppes par catégorie")
enveloppes = pd.DataFrame(
    {
        "Catégorie": list(parametres["minimums_categorie"]),
        "Minimum (DT)": list(parametres["minimums_categorie"].values()),
        "Maximum (DT)": list(parametres["maximums_categorie"].values()),
    }
)
st.dataframe(enveloppes, hide_index=True, use_container_width=True)

st.caption(
    "Les identifiants, noms, populations et risques des zones viennent des données "
    "géographiques réelles. Les projets, coûts et scores de réduction du risque sont "
    "synthétiques et servent à la démonstration."
)

st.divider()
st.subheader("Résoudre l’allocation")

if st.button("Lancer le modèle M1", type="primary"):
    try:
        parametres_resolution = {**parametres, "B_total": budget_total}
        with st.spinner("Gurobi cherche la meilleure allocation..."):
            resultat = solve(
                data={"projets": projets},
                upstream={},
                params=parametres_resolution,
            )

        st.session_state["m1_result"] = resultat
        st.session_state["m1_gouvernorat"] = gouvernorat
        st.session_state["m1_seuil_risque_eleve"] = parametres_resolution[
            "seuil_risque_eleve"
        ]

        st.success("Une solution optimale a été trouvée.")

        kpis = resultat["kpis"]
        col1, col2, col3 = st.columns(3)

        col1.metric("Score de réduction du risque", f"{kpis['reduction_risque_totale']:.2f}")
        col2.metric("Budget utilisé", f"{kpis['budget_utilise_dt']:,.0f} DT")
        col3.metric("Budget restant", f"{kpis['budget_restant_dt']:,.0f} DT")

        st.subheader("Budgets transmis aux autres modules")
        budgets = resultat["outputs"]["budgets"]
        tableau_budgets = pd.DataFrame(
            [
                {
                    "Catégorie": categorie.removeprefix("B_"),
                    "Budget (DT)": montant,
                }
                for categorie, montant in budgets.items()
            ]
        )
        st.dataframe(tableau_budgets, hide_index=True, use_container_width=True)

        st.subheader("Allocation par projet")
        st.dataframe(
            resultat["outputs"]["allocation"],
            hide_index=True,
            use_container_width=True,
        )

        allocation = resultat["outputs"]["allocation"]

        st.subheader("Montant alloué par projet")
        graphique_projets = px.bar(
            allocation,
            x="projet",
            y="montant_dt",
            color="categorie",
            hover_data=["fraction", "zone"],
            labels={
                "projet": "Projet",
                "montant_dt": "Montant alloué (DT)",
                "categorie": "Catégorie",
                "fraction": "Fraction financée",
                "zone": "Zone",
            },
        )

        graphique_projets.update_layout(yaxis_tickformat=",.0f")
        st.plotly_chart(graphique_projets, use_container_width=True)

        st.subheader("Répartition par catégorie et par zone")
        graphique_categories = px.bar(
            allocation,
            x="categorie",
            y="montant_dt",
            color="zone",
            barmode="stack",
            hover_data=["projet", "fraction"],
            labels={
                "categorie": "Catégorie",
                "montant_dt": "Montant alloué (DT)",
                "zone": "Zone",
                "projet": "Projet",
                "fraction": "Fraction financée",
            },
        )
        graphique_categories.update_layout(yaxis_tickformat=",.0f")
        st.plotly_chart(graphique_categories, use_container_width=True)

    except Exception as erreur:
        st.error(f"Le solveur M1 n'a pas pu produire de solution : {erreur}")
