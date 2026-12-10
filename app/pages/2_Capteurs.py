"""Page M2 — Placement optimal des capteurs d'inondation (PLNE, couverture maximale).

Structure « page type » (core/ui.py) : 1) données, 2) paramètres, 3) Résoudre,
4) KPI, 5) carte, 6) tableaux + export. Le modèle (modules/m2_capteurs) ne
change pas : la page ne fait que la mise en forme commune.
"""

import json
import sys
import time
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.loader import LISTE_GOUVERNORATS, load_directory  # noqa: E402
from core.maps import create_map  # noqa: E402
from core.ui import (configurer_page, entete, importer_table, kpis_solveur,  # noqa: E402
                     ligne_kpi, navigation, tableaux_et_export)
from modules.m2_capteurs.model import solve  # noqa: E402

REEL = "Données réelles (par gouvernorat)"
MOCKS = "Mocks de test"
COLONNES_NODES = ["node", "type", "zone", "site", "lat", "lon", "population", "risque"]

configurer_page("M2 — Capteurs")
entete("M2", "Placement optimal des capteurs d'inondation",
       "Optimisation sous Gurobi du déploiement des capteurs hydrométéorologiques "
       "afin de maximiser la population pondérée par le risque d'inondation.")
navigation()

# ---- 2) Paramètres (barre latérale) ----------------------------------------
st.sidebar.header("2. Paramètres")
source_donnees = st.sidebar.radio("Jeu de données", options=[REEL, MOCKS], index=0)
if source_donnees == REEL:
    default_idx = LISTE_GOUVERNORATS.index("Tunis") if "Tunis" in LISTE_GOUVERNORATS else 0
    gouvernorat = st.sidebar.selectbox("Gouvernorat", options=LISTE_GOUVERNORATS,
                                       index=default_idx)
else:
    gouvernorat = "Mocks"

rayon_km = st.sidebar.slider("Rayon de couverture d'un capteur (km)", min_value=1.0,
                             max_value=15.0, value=6.5, step=0.5)

# Le budget capteurs vient automatiquement de M1 (B_capteurs), pas d'un slider ici.
b_capteurs = 100_000.0  # valeur par défaut si aucune enveloppe M1 n'est disponible
upstream = st.session_state.get("m1_result", {}).get("outputs", {})
if upstream and "budgets" in upstream and "B_capteurs" in upstream["budgets"]:
    b_capteurs = float(upstream["budgets"]["B_capteurs"])
    st.sidebar.caption(f"Budget capteurs (de M1) : {b_capteurs:,.0f} DT".replace(",", " "))
else:
    st.sidebar.caption(f"Budget capteurs (défaut) : {b_capteurs:,.0f} DT".replace(",", " "))

lancer = st.sidebar.button("3. Résoudre", type="primary", width="stretch")

# ---- 1) Données -------------------------------------------------------------
with st.expander("1. Données", expanded=False):
    nodes_importes, source = importer_table(
        "Zones et sites (nodes : node, type, zone, site, lat, lon, population, risque)", None,
        "m2_nodes", colonnes=COLONNES_NODES,
        aide="Remplace le jeu de données choisi dans la barre latérale.")
    if nodes_importes is not None:
        data = {"nodes": nodes_importes}
        gouvernorat = f"Import ({source})"
    elif source_donnees == REEL:
        data = load_directory(ROOT / "data" / "base", gouvernorat=gouvernorat)
    else:
        data = load_directory(ROOT / "data" / "mocks")
    nodes = data["nodes"]
    st.caption(f"Source : {gouvernorat} · {int((nodes['type'] == 'zone').sum())} zones · "
               f"{int((nodes['type'] == 'site').sum())} sites")
    st.dataframe(nodes, width="stretch", hide_index=True)

params = {
    "B_capteurs": float(b_capteurs),
    "rayon_km": float(rayon_km),
    "heure_detection_couverte_h": 0.5,
    "heure_detection_non_couverte_h": 4.0,
}

# ---- 3) Résolution (relancée aussi quand les paramètres changent) -----------
cle = (gouvernorat, len(data["nodes"]), json.dumps(params, sort_keys=True))
if lancer or st.session_state.get("m2_cle") != cle:
    try:
        debut = time.perf_counter()
        with st.spinner("Résolution du PLNE avec Gurobi…"):
            resultat = solve(data=data, upstream={}, params=params)
        resultat.setdefault("temps_s", time.perf_counter() - debut)
        st.session_state["m2_resultat"] = resultat
        st.session_state.pop("m2_erreur", None)
    except Exception as erreur:  # données ou licence : message lisible
        st.session_state["m2_erreur"] = str(erreur)
        st.session_state.pop("m2_resultat", None)
    st.session_state["m2_cle"] = cle

if "m2_erreur" in st.session_state:
    st.error(f"Le solveur M2 n'a pas pu produire de solution : {st.session_state['m2_erreur']}")
    st.stop()
res = st.session_state["m2_resultat"]
if str(res["status"]).lower() != "optimal":
    st.error(f"Statut de résolution non optimal : {res['status']}")
    st.stop()

kpis = res["kpis"]
outputs = res["outputs"]
capteurs_df = outputs["capteurs"]
couverture_df = outputs["couverture"]
details_sites_df = res["tables"]["details_sites"]

# ---- 4) KPI -----------------------------------------------------------------
st.subheader(f"Résultats — {gouvernorat}")
nb_sites = len(data["nodes"][data["nodes"]["type"].str.lower() == "site"])
nb_zones = len(couverture_df)
zones_couvertes = int(couverture_df["couverte"].sum())
cout_total = float(kpis.get("budget_utilise_dt", 0.0))
kpis_solveur(res)
ligne_kpi([
    ("Capteurs installés", f"{len(capteurs_df)} / {nb_sites}"),
    ("Budget utilisé", f"{cout_total:,.0f} DT".replace(",", " "),
     f"sur {b_capteurs:,.0f} DT".replace(",", " ")),
    ("Zones couvertes", f"{zones_couvertes} / {nb_zones}"),
    ("Population couverte", f"{kpis.get('taux_couverture_pop_pct', 0.0):.1f} %"),
])

# ---- 5) Carte ---------------------------------------------------------------
st.subheader("Carte des capteurs et zones couvertes")
carte = create_map(
    nodes=data["nodes"],
    couverture=couverture_df,
    capteurs=capteurs_df,
    zoom_start=10 if gouvernorat != "Mocks" else 11,
)
st.components.v1.html(carte._repr_html_(), height=520)

# ---- 6) Tableaux + export ---------------------------------------------------
st.subheader("Détails de la solution")
if details_sites_df.empty:
    st.info("Aucun capteur installé pour ce budget.")
tableaux_et_export(
    {"capteurs": details_sites_df, "couverture": couverture_df},
    kpis, "m2_capteurs",
    libelles={"capteurs": "Capteurs sélectionnés", "couverture": "Couverture par zone"},
)
