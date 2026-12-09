"""Page M1 — Allocation du budget de préparation (PL).

Structure « page type » (core/ui.py) : 1) données, 2) paramètres, 3) Résoudre,
4) KPI, 5) graphiques, 6) tableaux + export. Le modèle (modules/m1_budget) ne
change pas : la page ne fait que la mise en forme commune.
"""

import json
import sys
import time
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

# Retrouve la racine du projet à partir de l'emplacement de cette page.
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.loader import LISTE_GOUVERNORATS, load_directory  # noqa: E402
from core.ui import (configurer_page, entete, importer_table, kpis_solveur,  # noqa: E402
                     ligne_kpi, navigation, tableaux_et_export)
from modules.m1_budget.model import solve  # noqa: E402

BASE = ROOT / "data" / "base"
SYNTHETIC = ROOT / "data" / "synthetic"
COLONNES_PROJETS = ["projet", "categorie", "zone", "cout_dt", "reduction_risque"]

configurer_page("M1 — Budget")
entete("M1", "Allocation du budget de préparation",
       "M1 répartit un budget entre des projets synthétiques positionnés sur les zones "
       "réelles du gouvernorat sélectionné.")
navigation()

with open(SYNTHETIC / "m1_budget.json", encoding="utf-8") as fichier:
    parametres = json.load(fichier)

# ---- 2) Paramètres (barre latérale) ----------------------------------------
with st.sidebar:
    st.header("2. Paramètres")
    gouvernorat = st.selectbox(
        "Gouvernorat",
        options=LISTE_GOUVERNORATS,
        index=LISTE_GOUVERNORATS.index("Grand Tunis"),
    )
    budget_total = st.slider(
        "Budget total disponible (DT)",
        min_value=800_000,
        max_value=parametres["B_total"],
        value=parametres["B_total"],
        step=50_000,
        format="%d DT",
        help="800 000 DT correspond au budget réduit de 20 % prévu dans S3.",
    )
    lancer = st.button("3. Résoudre", type="primary", width="stretch")

nodes_region = load_directory(BASE, gouvernorat=gouvernorat)["nodes"]
zones_region = nodes_region.loc[nodes_region["type"] == "zone"].copy()
ids_zones = set(zones_region["zone"].dropna().astype(str))
parametres["zones_risque_eleve"] = zones_region.loc[
    pd.to_numeric(zones_region["risque"], errors="coerce")
    >= parametres["seuil_risque_eleve"],
    "zone",
].dropna().astype(str).tolist()

# ---- 1) Données -------------------------------------------------------------
with st.expander("1. Données", expanded=False):
    projets_importes, source = importer_table(
        "Projets candidats (projet, categorie, zone, cout_dt, reduction_risque)", None,
        "m1_projets", colonnes=COLONNES_PROJETS,
        aide="Sans fichier : portefeuille synthétique filtré sur le gouvernorat.")
    if isinstance(projets_importes, pd.DataFrame):
        projets = projets_importes.copy()
        st.caption(f"Fichier importé : {source} · {len(projets)} projets")
    else:
        projets_tunisie = pd.read_csv(SYNTHETIC / "m1_projets.csv")
        projets = projets_tunisie.loc[projets_tunisie["zone"].isin(ids_zones)].copy()
        source = "m1_projets.csv (synthétique)"
        st.caption(f"{len(zones_region)} zones prioritaires · {len(projets)} projets synthétiques")
    st.dataframe(projets, width="stretch", hide_index=True)

    st.markdown("**Enveloppes par catégorie**")
    enveloppes = pd.DataFrame(
        {
            "Catégorie": list(parametres["minimums_categorie"]),
            "Minimum (DT)": list(parametres["minimums_categorie"].values()),
            "Maximum (DT)": list(parametres["maximums_categorie"].values()),
        }
    )
    st.dataframe(enveloppes, hide_index=True, width="stretch")
    st.caption(
        "Les identifiants, noms, populations et risques des zones viennent des données "
        "géographiques réelles. Les projets, coûts et scores de réduction du risque sont "
        "synthétiques et servent à la démonstration."
    )

# ---- 3) Résolution ----------------------------------------------------------
cle = (gouvernorat, budget_total, source, len(projets))
if lancer:
    try:
        parametres_resolution = {**parametres, "B_total": budget_total}
        debut = time.perf_counter()
        with st.spinner("Gurobi cherche la meilleure allocation..."):
            resultat = solve(
                data={"projets": projets},
                upstream={},
                params=parametres_resolution,
            )
        resultat.setdefault("temps_s", time.perf_counter() - debut)
        st.session_state["m1_result"] = resultat
        st.session_state["m1_gouvernorat"] = gouvernorat
        st.session_state["m1_seuil_risque_eleve"] = parametres_resolution[
            "seuil_risque_eleve"
        ]
        st.session_state["m1_cle"] = cle
        st.session_state.pop("m1_erreur", None)
    except Exception as erreur:
        st.session_state["m1_erreur"] = str(erreur)
        st.session_state.pop("m1_result", None)

if "m1_erreur" in st.session_state:
    st.error(f"Le solveur M1 n'a pas pu produire de solution : {st.session_state['m1_erreur']}")
    st.stop()
resultat = st.session_state.get("m1_result")
if resultat is None:
    st.info("Réglez les paramètres dans la barre latérale puis cliquez sur « 3. Résoudre ».")
    st.stop()
if st.session_state.get("m1_cle") != cle:
    st.warning("Les paramètres ont changé depuis la dernière résolution : relancez "
               "« 3. Résoudre » pour mettre les résultats à jour.")

# ---- 4) KPI -----------------------------------------------------------------
kpis = resultat["kpis"]
kpis_solveur(resultat)
ligne_kpi([
    ("Score de réduction du risque", f"{kpis['reduction_risque_totale']:.2f}"),
    ("Budget utilisé", f"{kpis['budget_utilise_dt']:,.0f} DT".replace(",", " ")),
    ("Budget restant", f"{kpis['budget_restant_dt']:,.0f} DT".replace(",", " ")),
])

# ---- 5) Graphiques ----------------------------------------------------------
allocation = resultat["outputs"]["allocation"]
g1, g2 = st.columns(2)
with g1:
    graphique_projets = px.bar(
        allocation,
        x="projet",
        y="montant_dt",
        color="categorie",
        hover_data=["fraction", "zone"],
        title="Montant alloué par projet",
        labels={
            "projet": "Projet",
            "montant_dt": "Montant alloué (DT)",
            "categorie": "Catégorie",
            "fraction": "Fraction financée",
            "zone": "Zone",
        },
    )
    graphique_projets.update_layout(yaxis_tickformat=",.0f")
    st.plotly_chart(graphique_projets, width="stretch")
with g2:
    graphique_categories = px.bar(
        allocation,
        x="categorie",
        y="montant_dt",
        color="zone",
        barmode="stack",
        hover_data=["projet", "fraction"],
        title="Répartition par catégorie et par zone",
        labels={
            "categorie": "Catégorie",
            "montant_dt": "Montant alloué (DT)",
            "zone": "Zone",
            "projet": "Projet",
            "fraction": "Fraction financée",
        },
    )
    graphique_categories.update_layout(yaxis_tickformat=",.0f")
    st.plotly_chart(graphique_categories, width="stretch")

# ---- 6) Tableaux + export ---------------------------------------------------
st.subheader("Résultats")
budgets = resultat["outputs"]["budgets"]
tableau_budgets = pd.DataFrame(
    [{"Catégorie": categorie.removeprefix("B_"), "Budget (DT)": montant}
     for categorie, montant in budgets.items()]
)
tableaux_et_export(
    {"allocation": allocation, "budgets": tableau_budgets, "projets": projets},
    kpis, "m1_budget",
    libelles={"allocation": "Allocation par projet",
              "budgets": "Budgets transmis aux autres modules",
              "projets": "Projets candidats"},
)
