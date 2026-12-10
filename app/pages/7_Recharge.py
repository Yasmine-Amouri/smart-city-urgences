"""Page M7 — Bornes de recharge des véhicules d'urgence (PLM, charge fixe).

Structure « page type » : 1) données, 2) paramètres, 3) Résoudre, 4) KPI,
5) carte et graphiques, 6) tableaux + export.

Deux jeux de données :
- Tunisie : la chaîne M1 → M8 → M2 → M3 → M4 → M6 → M5 tourne d'abord sur le
  gouvernorat (core/pipeline.py) ; M7 reçoit ses vraies sorties amont.
- Ville fictive : mocks de data/mocks/, chaque table peut être remplacée par
  un fichier importé (CSV, Excel ou JSON).
"""

import json
import sys
from pathlib import Path

import folium
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from streamlit_folium import st_folium

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from core.loader import LISTE_GOUVERNORATS  # noqa: E402
from core.maps import create_map  # noqa: E402
from core.ui import (calques_en_dernier, configurer_page, entete, importer_table,  # noqa: E402
                     kpis_solveur, ligne_kpi, navigation, tableaux_et_export)
from modules.m7_recharge.model import PARAMS_DEFAUT, solve  # noqa: E402

MOCKS = RACINE / "data" / "mocks"
REEL = "Tunisie — un gouvernorat (chaîne M1 → M5)"
FICTIF = "Ville fictive (data/mocks)"
COULEURS = ["#3fa9d4", "#ff4fa3", "#e08a4a", "#7cc49a", "#a99be0", "#e6c14f", "#9aabb2",
            "#6cc3e6"]

configurer_page("M7 — Bornes de recharge")
entete("M7", "Bornes de recharge des véhicules d'urgence",
       "Où ouvrir des stations et combien de bornes y mettre pour recharger les véhicules "
       "de M5 et la flotte des bases de M3, avec l'électricité que M6 laisse disponible.")
navigation()

params_fichier = {**PARAMS_DEFAUT,
                  **json.loads((MOCKS / "m7_params.json").read_text(encoding="utf-8"))}


# ---- 1) Données -------------------------------------------------------------
@st.cache_data(show_spinner="Exécution de la chaîne M1 → M5 sur le gouvernorat…")
def _chaine(gouvernorat: str):
    """Sorties amont de M7 sur données réelles : on lance la chaîne sans M7."""
    from core.pipeline import charger_donnees, charger_solveurs, resume, run_pipeline
    data = charger_donnees(gouvernorat)
    resultats = run_pipeline(data=data, solveurs={**charger_solveurs(), "m7": None})
    upstream = {}
    for module, res in resultats.items():
        sorties = res.get("outputs") or {}
        if module != "m7" and sorties:
            upstream[module] = sorties
            upstream.update(sorties)
    etat = resume({m: r for m, r in resultats.items() if m != "m7"})
    return data, upstream, etat


with st.expander("1. Données", expanded=False):
    source = st.radio("Jeu de données", [FICTIF, REEL], horizontal=True)
    flotte_col, _ = st.columns([1, 1])
    with flotte_col:
        flotte, src_flotte = importer_table(
            "Flotte de secours par base (type, nb_par_base, besoin_kwh, …)",
            MOCKS / "m7_flotte.csv", "m7_flotte",
            colonnes=["type", "nb_par_base", "besoin_kwh", "puissance_max_kw",
                      "periode_debut", "periode_limite"])
    if source == REEL:
        gouv = st.selectbox("Gouvernorat", LISTE_GOUVERNORATS,
                            index=LISTE_GOUVERNORATS.index("Tunis"))
        try:
            data, upstream, etat = _chaine(gouv)
        except Exception as erreur:  # licence, données… : message lisible
            st.error(f"La chaîne amont n'a pas pu tourner : {erreur}")
            st.stop()
        data = dict(data)
        upstream = dict(upstream)
        st.caption("Statut des modules amont (un module absent n'empêche pas M7 de "
                   "tourner : il utilise alors une valeur de repli).")
        st.dataframe(etat, hide_index=True, width="stretch")
    else:
        c1, c2, c3 = st.columns(3)
        with c1:
            nodes, _ = importer_table("Zones et sites (nodes)", MOCKS / "nodes.csv", "m7_nodes",
                                      colonnes=["node", "type", "site", "zone", "lat", "lon",
                                                "capacite_borne_kw", "cout_fixe_borne"])
            bases, _ = importer_table("Bases ouvertes M3 (base)", MOCKS / "m3_bases.csv",
                                      "m7_bases", colonnes=["base"])
        with c2:
            conso, _ = importer_table("Consommation M5 (vehicule, base, distance_km, kwh)",
                                      MOCKS / "m5_conso.csv", "m7_conso",
                                      colonnes=["vehicule", "base", "distance_km", "kwh"])
            temps, _ = importer_table("Temps M8 (origine, destination, temps_min, distance_km)",
                                      MOCKS / "m8_temps.csv", "m7_temps",
                                      colonnes=["origine", "destination", "temps_min"])
        with c3:
            dispo, _ = importer_table("Puissance disponible M6 (poste, periode, kw_dispo)",
                                      MOCKS / "m6_puissance_dispo.csv", "m7_dispo",
                                      colonnes=["poste", "periode", "kw_dispo"])
            budgets, _ = importer_table("Budgets M1 (JSON)", MOCKS / "m1_budgets.json",
                                        "m7_budgets", types=("json",))
        if nodes is None:
            st.stop()
        data = {"nodes": nodes}
        upstream = {}
        for cle, valeur in (("bases", bases), ("conso", conso), ("temps", temps),
                            ("puissance_dispo", dispo), ("budgets", budgets)):
            if valeur is not None:
                upstream[cle] = valeur
    if flotte is not None:
        data["flotte"] = flotte

nodes = data["nodes"]
sites_ids = nodes.loc[nodes["type"] == "site", "site"].tolist()
budget_m1 = (upstream.get("budgets") or {}).get("B_recharge", params_fichier["B_recharge"])

# ---- 2) Paramètres ----------------------------------------------------------
with st.sidebar:
    st.header("2. Paramètres")
    budget = st.number_input("Budget B_recharge (DT, M1)", 0.0, 2e6, float(budget_m1),
                             step=5000.0)
    st.subheader("Bornes")
    cout_borne = st.number_input("Coût d'une borne (DT)", 0.0, 1e5,
                                 float(params_fichier["cout_borne_dt"]), step=500.0)
    puissance = st.number_input("Puissance d'une borne (kW)", 1.0, 400.0,
                                float(params_fichier["puissance_borne_kw"]), step=5.0)
    n_max = st.slider("Bornes max par station (N_max)", 1, 20,
                      int(params_fichier["nb_max_bornes"]))
    prix = st.number_input("Prix du kWh (DT)", 0.0, 5.0, float(params_fichier["prix_kwh_dt"]),
                           step=0.05)
    st.subheader("Accès et inondation")
    acces = st.slider("Temps aller-retour max base → station (min)", 5.0, 120.0,
                      float(params_fichier["temps_acces_max_min"]), 1.0)
    k_stations = st.slider("Stations candidates par véhicule (max)", 1, 10,
                           int(params_fichier["nb_stations_par_vehicule"]),
                           help="Les k stations les plus proches de la base. Réduit "
                                "automatiquement si la licence Gurobi refuse la taille.")
    seuil = st.slider("Site inondable si risque de sa zone ≥", 1, 11,
                      int(params_fichier["seuil_inondable"]),
                      help="11 = aucun site exclu pour risque.")
    interdits = st.multiselect("Sites interdits (S5 : base inondée)", sites_ids)
    st.subheader("Électricité (S2)")
    sans_m6 = st.checkbox("Ignorer M6 : capacité des sites × facteur",
                          value="puissance_dispo" not in upstream)
    facteur = st.slider("Part de la puissance disponible", 0.0, 1.0,
                        float(params_fichier["facteur_puissance"]), 0.05,
                        disabled=not sans_m6,
                        help="Panne de la centrale principale (S2) : baisser ce facteur.")
    lancer = st.button("3. Résoudre", type="primary", width="stretch")

params = {**params_fichier, "cout_borne_dt": cout_borne, "puissance_borne_kw": puissance,
          "nb_max_bornes": n_max, "prix_kwh_dt": prix, "temps_acces_max_min": acces,
          "nb_stations_par_vehicule": k_stations, "seuil_inondable": seuil,
          "sites_interdits": interdits, "facteur_puissance": facteur, "B_recharge": budget}
upstream_m7 = {k: v for k, v in upstream.items() if not (sans_m6 and k in ("puissance_dispo",
                                                                            "m6"))}
upstream_m7["budgets"] = {**(upstream.get("budgets") or {}), "B_recharge": budget}
upstream_m7.pop("m1", None)  # le budget de la barre latérale prime

cle = (source, json.dumps(params, sort_keys=True, default=str), sans_m6, len(nodes),
       tuple(sites_ids), src_flotte, None if flotte is None else flotte.to_json(),
       tuple(sorted(upstream)))

# ---- 3) Résolution ----------------------------------------------------------
if lancer or st.session_state.get("m7_cle") != cle:
    st.session_state["m7_cle"] = cle
    try:
        with st.spinner("Résolution du PLM avec Gurobi…"):
            st.session_state["m7_resultat"] = solve(data, upstream_m7, params)
        st.session_state.pop("m7_erreur", None)
    except (RuntimeError, ValueError) as erreur:
        st.session_state["m7_erreur"] = str(erreur)
        st.session_state.pop("m7_resultat", None)

if "m7_erreur" in st.session_state:
    st.error(st.session_state["m7_erreur"])
    st.stop()

res = st.session_state["m7_resultat"]
k, tables = res["kpis"], res["tables"]

# ---- 4) KPI -----------------------------------------------------------------
kpis_solveur(res, "DT")
ligne_kpi([
    ("Stations ouvertes", k["nb_stations"], f"{k['sites_exclus']} site(s) exclu(s)"),
    ("Bornes installées", k["nb_bornes"], f"{k['nb_vehicules']} véhicules"),
    ("Coût d'installation", f"{k['cout_installation_dt']:,.0f} DT".replace(",", " "),
     f"reste {k['budget_restant_dt']:,.0f} DT".replace(",", " ")),
    ("Énergie fournie", f"{k['energie_fournie_kwh']:,.1f} kWh".replace(",", " "),
     f"{k['taux_couverture_pct']:.1f} % du besoin"),
])
ligne_kpi([
    ("Coût de l'énergie", f"{k['cout_energie_dt']:,.2f} DT".replace(",", " ")),
    ("Coût des trajets", f"{k['cout_deplacement_dt']:,.2f} DT".replace(",", " ")),
    ("Pic de puissance", f"{k['pic_puissance_kw']:,.1f} kW".replace(",", " ")),
    ("Écart relaxation", f"{k['ecart_relaxation_pct']:.2f} %",
     f"{k['noeuds_branch_and_bound']} nœud(s) B&B"),
])
st.caption(f"Temps de trajet : {k['source_temps']} · puissance : {k['source_puissance']} · "
           f"modèle : {k['nb_variables']} variables dont {k['nb_variables_entieres']} entières, "
           f"{k['nb_contraintes']} contraintes, {k['stations_candidates_par_vehicule']} "
           "station(s) candidate(s) au plus par véhicule.")
if k["vehicules_sans_station"]:
    st.error(f"{k['vehicules_sans_station']} véhicule(s) sans station accessible : augmentez le "
             "temps d'accès ou retirez des sites interdits.")
if k["energie_non_fournie_kwh"] > 1e-6:
    st.warning(f"{k['energie_non_fournie_kwh']:,.1f} kWh non fournis (budget ou puissance "
               "insuffisants) — voir l'onglet Véhicules.")
if k["vehicules_hors_delai"]:
    st.info(f"{k['vehicules_hors_delai']} véhicule(s) rechargent à plus de {acces:g} min "
            "aller-retour de leur base (aucune station ouverte plus proche) : chaque minute "
            "de trop est pénalisée dans l'objectif.")

# ---- 5) Carte et graphiques -------------------------------------------------
st.subheader("Carte des stations")
vehicules = tables["vehicules"]
carte = create_map(nodes, bases=upstream_m7.get("bases"), stations=res["outputs"]["stations"],
                   zoom_start=11)
positions = {str(r.site): (float(r.lat), float(r.lon))
             for r in nodes[nodes["type"] == "site"].itertuples(index=False)}
groupe = folium.FeatureGroup(name="Recharge M7 (base → station)", show=True)
stations = tables["sites"].set_index("site")
for r in vehicules.dropna(subset=["station"]).groupby(["base", "station"]):
    (base, station), lignes = r
    if base in positions and station in positions and base != station:
        folium.PolyLine([positions[base], positions[station]], color="#5cc08a", weight=3,
                        dash_array="4", tooltip=f"{base} → {station} : "
                        f"{', '.join(lignes['vehicule'])}").add_to(groupe)
for site, ligne in stations[stations["ouverte"] == 1].iterrows():
    folium.CircleMarker(positions[site], radius=8 + 3 * int(ligne["nb_bornes"]),
                        color="#5cc08a", fill=False, weight=2,
                        tooltip=f"{site} — {ligne['nom']} | {int(ligne['nb_bornes'])} borne(s) | "
                                f"{ligne['energie_kwh']:.0f} kWh").add_to(groupe)
groupe.add_to(carte)
calques_en_dernier(carte)  # sinon la carte reste vide (calque ajouté après create_map)
st_folium(carte, height=480, use_container_width=True, returned_objects=[], key="m7_carte")
st.caption("Éclair vert : station ouverte (cercle proportionnel au nombre de bornes) · "
           "maison : base de M3 · tirets verts : trajet des véhicules vers leur station.")

charge = tables["charge_par_periode"]
ouvertes = stations.index[stations["ouverte"] == 1].tolist()
couleur = {s: COULEURS[i % len(COULEURS)] for i, s in enumerate(ouvertes)}

g1, g2 = st.columns(2)
with g1:
    ch = charge[charge["site"].isin(ouvertes)]
    fig = px.bar(ch, x="periode", y="kwh", color="site", color_discrete_map=couleur,
                 title="Énergie délivrée par période (kWh)",
                 labels={"periode": "Période (2 h)", "kwh": "kWh"})
    tot = ch.groupby("periode")[["capacite_bornes_kwh", "dispo_poste_kwh"]].sum().reset_index()
    fig.add_trace(go.Scatter(x=tot["periode"], y=tot["capacite_bornes_kwh"], mode="lines",
                             name="capacité des bornes", line=dict(dash="dash", color="#e4edef")))
    fig.add_trace(go.Scatter(x=tot["periode"], y=tot["dispo_poste_kwh"], mode="lines",
                             name="disponible au poste (M6)", line=dict(color="#ff6b6b")))
    fig.update_layout(barmode="stack", xaxis=dict(dtick=1), legend_title_text="")
    st.plotly_chart(fig, width="stretch")
with g2:
    plan = res["outputs"]["plan_recharge"]
    grille = (plan.pivot_table(index="vehicule", columns="periode", values="kwh", aggfunc="sum")
              .reindex(columns=range(1, int(params["nb_periodes"]) + 1)).fillna(0.0))
    grille = grille.reindex(vehicules["vehicule"]).fillna(0.0)
    fig = px.imshow(grille, aspect="auto", color_continuous_scale="Teal",
                    labels=dict(x="Période", y="Véhicule", color="kWh"),
                    title="Plan de recharge (kWh par véhicule et par période)")
    fig.update_xaxes(dtick=1)
    st.plotly_chart(fig, width="stretch")

g3, g4 = st.columns(2)
with g3:
    rel = tables["relaxation"].melt(id_vars="site", value_vars=["n_relaxation", "n_entier"],
                                    var_name="solution", value_name="bornes")
    fig = px.bar(rel, x="site", y="bornes", color="solution", barmode="group",
                 title=f"Relaxation linéaire vs entier (écart {k['ecart_relaxation_pct']:.2f} %)")
    st.plotly_chart(fig, width="stretch")
with g4:
    couts = pd.DataFrame({
        "poste": ["Installation", "Énergie", "Trajets"],
        "DT": [k["cout_installation_dt"], k["cout_energie_dt"], k["cout_deplacement_dt"]],
    })
    fig = px.pie(couts, names="poste", values="DT", hole=0.55, title="Répartition des coûts")
    st.plotly_chart(fig, width="stretch")
st.caption(
    f"Analyse CH3 : relaxation = {k['objectif_relaxation']:,.0f} DT, entier = "
    f"{k['objectif_plm']:,.0f} DT. Arrondir la relaxation donne "
    + ("une solution irréalisable." if not k["arrondi_realisable"] else
       f"{k['objectif_arrondi']:,.0f} DT (pénalités comprises).")
)

# ---- 6) Tableaux + export ---------------------------------------------------
st.subheader("Résultats")
tableaux_et_export(
    tables, k, "m7_recharge",
    libelles={"stations": "Stations", "plan_recharge": "Plan de recharge", "sites": "Sites",
              "vehicules": "Véhicules", "charge_par_periode": "Charge par période",
              "relaxation": "Relaxation"},
)
