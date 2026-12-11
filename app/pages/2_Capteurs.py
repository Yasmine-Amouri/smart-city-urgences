"""Page M2 — Placement optimal des capteurs d'inondation (PLNE, couverture maximale).

Structure « page type » (core/ui.py) : 1) données, 2) paramètres, 3) Résoudre,
4) KPI, 5) carte, 6) tableaux + export. Le modèle (modules/m2_capteurs) ne
change pas : la page ne fait que la mise en forme commune.

Nouveauté : la barre latérale est structurée en 3 blocs clairs
(Périmètre & Budget, Caractéristiques techniques du détecteur,
Contraintes de sécurité optionnelles) et la page affiche un encadré
récapitulatif des performances techniques effectives ainsi que 5 KPIs.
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

# Libellés de la sidebar <-> valeurs internes (miroir des catalogues de model.py).
MODES_DETECTION = {
    "Sonde d'humidité ponctuelle": "sonde_ponctuelle",
    "Câble / bande sensible linéaire": "cable_lineaire",
    "Station télémétrique radar": "station_telemetrique",
}
PROTOCOLES_RESEAU = {
    "Réseau Radio / Télésurveillance": "radio_lora",
    "Zigbee Mesh": "zigbee_mesh",
    "WiFi / GSM local": "wifi_gsm",
}
SENSIBILITES_ALERTE = {
    "Équilibrée (4% fausses alertes)": "equilibree",
    "Haute sensibilité (alerte rapide, 12% fausses alertes)": "haute",
    "Filtrée (1% fausses alertes, zones humides)": "filtre",
}
ORDRE_MODES = list(MODES_DETECTION)
ORDRE_PROTOCOLES = list(PROTOCOLES_RESEAU)
ORDRE_SENSIBILITES = list(SENSIBILITES_ALERTE)

configurer_page("M2 — Capteurs")
entete("M2", "Placement optimal des capteurs d'inondation",
       "Optimisation sous Gurobi du déploiement des capteurs hydrométéorologiques "
       "afin de maximiser la population pondérée par le risque d'inondation.")
navigation()

# ---- 2) Paramètres (barre latérale) ----------------------------------------

# Bloc 1 : Périmètre & Budget
st.sidebar.header("1. Périmètre & Budget")
source_donnees = st.sidebar.radio("Jeu de données", options=[REEL, MOCKS], index=0)
if source_donnees == REEL:
    default_idx = LISTE_GOUVERNORATS.index("Tunis") if "Tunis" in LISTE_GOUVERNORATS else 0
    gouvernorat = st.sidebar.selectbox("Gouvernorat", options=LISTE_GOUVERNORATS,
                                       index=default_idx)
else:
    gouvernorat = "Mocks"

b_capteurs = st.sidebar.slider(
    "Budget capteurs (DT)", min_value=20_000, max_value=200_000,
    value=100_000, step=5_000,
)

# Bloc 2 : Caractéristiques techniques du détecteur
st.sidebar.header("2. Caractéristiques techniques du détecteur")
mode_label = st.sidebar.selectbox(
    "Principe de détection",
    options=list(MODES_DETECTION.keys()),
    index=0,  # sonde_ponctuelle par défaut
)
mode_detection = MODES_DETECTION[mode_label]

protocole_label = st.sidebar.selectbox(
    "Connectivité & transmission",
    options=list(PROTOCOLES_RESEAU.keys()),
    index=0,  # radio_lora par défaut
)
protocole_reseau = PROTOCOLES_RESEAU[protocole_label]

sensibilite_label = st.sidebar.selectbox(
    "Sensibilité d'alerte (anti-fausses alertes)",
    options=list(SENSIBILITES_ALERTE.keys()),
    index=1,  # equilibree par défaut
)
sensibilite_alerte = SENSIBILITES_ALERTE[sensibilite_label]

frequence_label = st.sidebar.selectbox(
    "Fréquence de mesure",
    options=["5 min", "15 min", "30 min", "60 min"],
    index=1,  # 15 min par défaut
)
fiabilite_pct = st.sidebar.slider(
    "Fiabilité minimale exigée (%)", min_value=80, max_value=99, value=85
)
autonomie_h = st.sidebar.slider(
    "Autonomie batterie minimale (heures)", min_value=24, max_value=168,
    value=48, step=24,
)
entretien_pct = st.sidebar.slider(
    "Entretien & piles annuel (%)", min_value=0, max_value=25,
    value=10, step=5,
)

# Bloc 3 : Contraintes de sécurité (Optionnel)
st.sidebar.header("3. Contraintes de sécurité (Optionnel)")
redondance = st.sidebar.checkbox(
    "Double couverture (redondance) sur zones à haut risque",
)
seuil_risque = 0.8
if redondance:
    seuil_risque = st.sidebar.slider("Seuil de risque critique", min_value=0.5,
                                     max_value=1.0, value=0.8)
p_max_active = st.sidebar.checkbox("Plafonner le nombre de capteurs (P_max)")
p_max = None
if p_max_active:
    p_max = st.sidebar.slider("Nombre maximal de capteurs", min_value=1,
                              max_value=100, value=20)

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

frequence_min = float(frequence_label.split(" ")[0])
delai_base_h = round((frequence_min + 15.0) / 60.0, 2)
# Ajustement de délai lié à la sensibilité (valeur interne -> minutes).
DELAI_AJUSTEMENT_PAR_SENSIBILITE = {"haute": -10, "equilibree": 0, "filtre": +10}
delai_ajustement_min = DELAI_AJUSTEMENT_PAR_SENSIBILITE[sensibilite_alerte]
h_couverte = max(0.15, round(delai_base_h + delai_ajustement_min / 60.0, 2))

params = {
    "B_capteurs": float(b_capteurs),
    "mode_detection": mode_detection,
    "protocole_reseau": protocole_reseau,
    "sensibilite_alerte": sensibilite_alerte,
    "frequence_min": frequence_min,
    "fiabilite_min": fiabilite_pct / 100.0,
    "autonomie_min_h": float(autonomie_h),
    "taux_maintenance_pct": float(entretien_pct),
    "redondance_critique": redondance,
    "seuil_risque_critique": seuil_risque,
    "heure_detection_non_couverte_h": 4.0,
}
if p_max is not None:
    params["P_max"] = int(p_max)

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

# Encadré récapitulatif des performances techniques effectives.
rayon_effectif_km = float(kpis.get("rayon_effectif_km", 0.0))
cout_unitaire_moyen_dt = float(kpis.get("cout_unitaire_moyen_dt", 0.0))
taux_fausses_alertes_pct = float(kpis.get("taux_fausses_alertes_pct", 0.0))
st.info(
    f"**Rayon effectif :** {rayon_effectif_km:.2f} km  |  "
    f"**Coût complet par capteur :** {cout_unitaire_moyen_dt:,.0f} DT  |  "
    f"**Délai d'alerte :** {h_couverte * 60:.0f} min  |  "
    f"**Risque de fausses alertes :** {taux_fausses_alertes_pct:.0f} %  |  "
    f"**Détection :** {mode_detection} / {protocole_reseau}"
)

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
    ("Délai d'alerte moyen", f"{kpis.get('delai_detection_moyen_h', 0.0):.2f} h"),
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
