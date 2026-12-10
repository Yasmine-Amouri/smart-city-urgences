"""Page M3 — Bases de secours (PLNE) + réseau radio (Kruskal).

Structure « page type » : 1) données, 2) paramètres, 3) Résoudre,
4) KPI, 5) carte et graphiques, 6) tableaux + export.
"""

import io
import json
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st
from streamlit_folium import st_folium

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from core.loader import LISTE_GOUVERNORATS, load_directory  # noqa: E402
from core.maps import create_map  # noqa: E402
from modules.m2_capteurs.model import solve as solve_m2  # noqa: E402
from modules.m3_bases.model import PARAMS_DEFAUT, solve  # noqa: E402
from modules.m8_evacuation.model import solve as solve_m8  # noqa: E402

MOCKS = RACINE / "data" / "mocks"
COULEURS = ["#1f77b4", "#ff7f0e", "#2ca02c", "#9467bd", "#8c564b", "#e377c2",
            "#17becf", "#bcbd22", "#7f7f7f"]

st.set_page_config(page_title="M3 — Bases de secours", layout="wide")
st.title("M3 — Bases de secours et réseau radio")
st.caption("PLNE de couverture par ensembles (CH3) + arbre couvrant minimal (Kruskal)")


# ---- 1) Données -------------------------------------------------------------
BASE = RACINE / "data" / "base"


def _csv(fichier, defaut):
    return pd.read_csv(fichier) if fichier is not None else pd.read_csv(MOCKS / defaut)


@st.cache_data(show_spinner="Chargement du gouvernorat…")
def _donnees_reelles(gouvernorat: str):
    """Zones et sites du gouvernorat (core.loader) + réseau routier COMPLET."""
    nodes_g = load_directory(BASE, gouvernorat=gouvernorat)["nodes"]
    return nodes_g, pd.read_csv(BASE / "roads.csv")


@st.cache_data(show_spinner="Couverture des capteurs (M2)…")
def _couverture_m2(nodes_g: pd.DataFrame, b_capteurs: float):
    """Sortie M2 sur le même extrait, pour exiger 2 bases dans les zones non couvertes."""
    params_m2 = json.loads((MOCKS / "m2_params.json").read_text(encoding="utf-8"))
    res = solve_m2({"nodes": nodes_g}, {"budgets": {"B_capteurs": b_capteurs}}, params_m2)
    return res["outputs"]["couverture"]


@st.cache_data(show_spinner="Temps de trajet sur le graphe inondé (M8)…")
def _temps_m8(nodes_g: pd.DataFrame, facteur: float, coupees: bool,
              sites_inondes: tuple) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Sorties `temps` et `isolees` de M8 sur le même extrait (comme « Tout résoudre »).

    Crue centennale (S1) : comme data/scenarios/S1.json, seules les routes inondées
    entre deux lieux de risque 10 sont coupées, les autres sont ralenties.
    """
    data_m8 = {"nodes": nodes_g, "roads": pd.read_csv(BASE / "roads.csv"),
               "nodes_reseau": pd.read_csv(BASE / "nodes.csv")}
    params_m8 = {"facteur_inondation": facteur, "routes_coupees": coupees,
                 "risque_coupure": 10 if coupees else None,
                 "sites_inondes": list(sites_inondes), "paires_plne": 0}
    sorties = solve_m8(data_m8, {}, params_m8)["outputs"]
    return sorties["temps"], sorties["isolees"]


budgets_m1 = json.loads((MOCKS / "m1_budgets.json").read_text(encoding="utf-8"))
params_mock = {**PARAMS_DEFAUT,
               **json.loads((MOCKS / "m3_params.json").read_text(encoding="utf-8"))}

with st.expander("1. Données", expanded=True):
    source = st.radio("Jeu de données", ["Tunisie — un gouvernorat (data/base)",
                                         "Ville fictive (data/mocks)"], horizontal=True)
    reel = source.startswith("Tunisie")
    data = {}
    if reel:
        gouv = st.selectbox("Gouvernorat", LISTE_GOUVERNORATS,
                            index=LISTE_GOUVERNORATS.index("Tunis"))
        nodes, data["roads"] = _donnees_reelles(gouv)
        st.caption("Zones et sites filtrés par `core.loader` (40 zones, 8 sites). Temps de trajet "
                   "et zones isolées calculés par M8 sur le graphe routier inondé ; couverture "
                   "des capteurs calculée par M2 sur le même extrait (comme « Tout résoudre »).")
        upstream = {}
        try:
            upstream["couverture"] = _couverture_m2(nodes, float(budgets_m1["B_capteurs"]))
        except Exception as e:  # M2 indisponible : M3 tourne sans cette information
            st.warning(f"M2 non exécuté ({e}) : pas d'exigence de 2 bases liée aux capteurs.")
    else:
        st.write("Mocks communs de `data/mocks/`. Vous pouvez importer vos fichiers.")
        c1, c2, c3 = st.columns(3)
        f_nodes = c1.file_uploader("nodes.csv (zones + sites)", type="csv")
        f_temps = c2.file_uploader("Temps M8 (origine, destination, temps_min)", type="csv")
        f_iso = c3.file_uploader("Zones isolées M8 (zone)", type="csv")
        f_cov = c1.file_uploader("Couverture M2 (zone, couverte, …)", type="csv")
        nodes = _csv(f_nodes, "nodes.csv")
        upstream = {
            "temps": _csv(f_temps, "m8_temps.csv"),
            "isolees": _csv(f_iso, "m8_isolees.csv"),
            "couverture": _csv(f_cov, "m2_couverture.csv"),
        }

sites_ids = nodes.loc[nodes["type"] == "site", "site"].tolist()
zones_ids = nodes.loc[nodes["type"] == "zone", "zone"].tolist()
zones_nodes = nodes.loc[nodes["type"] == "zone"].sort_values("population", ascending=False)

# ---- 2) Paramètres ----------------------------------------------------------
with st.sidebar:
    st.header("2. Paramètres")
    budget = st.number_input("Budget bases B_bases (DT, M1)", 0.0, 2e6,
                             float(budgets_m1["B_bases"]), step=10000.0)
    t_max = st.slider("T_max (min)", 5.0, 60.0, 30.0 if reel else float(params_mock["T_max_min"]),
                      1.0)
    seuil = st.slider("Risque élevé à partir de", 1, 10, int(params_mock["seuil_risque_eleve"]))
    interdits = st.multiselect("Sites interdits (ex. S5 : base inondée)", sites_ids)
    isolees_plus = st.multiselect("Zones isolées supplémentaires", zones_ids)
    epsilon = st.number_input("ε (DT / minute)", 0.0, 1000.0, float(params_mock["epsilon"]))
    if reel:
        st.subheader("Inondation (M8)")
        coupees = st.checkbox("Crue centennale (S1) : routes inondées entre lieux de "
                              "risque 10 coupées", False)
        facteur = st.slider("Ralentissement des autres routes inondées (×)", 1.0, 5.0,
                            2.0 if coupees else float(PARAMS_DEFAUT["facteur_inondation"]), 0.1)
    st.subheader("Réseau radio")
    options_centre = zones_nodes["node"].tolist()
    defaut_centre = params_mock["centre_node"] if not reel else options_centre[0]
    centre = st.selectbox("Nœud du centre de commandement", options_centre,
                          index=options_centre.index(defaut_centre)
                          if defaut_centre in options_centre else 0,
                          format_func=lambda n: f"{n} — "
                          f"{zones_nodes.set_index('node').at[n, 'nom']}")
    cout_km = st.number_input("Coût au km (DT)", 0.0, 1e5, float(params_mock["cout_radio_km"]))
    relais = st.number_input("Coût d'un relais (DT)", 0.0, 1e6, float(params_mock["cout_relais_dt"]))
    lancer = st.button("3. Résoudre", type="primary", use_container_width=True)

params = {**params_mock, "T_max_min": t_max, "seuil_risque_eleve": seuil,
          "sites_interdits": interdits, "epsilon": epsilon, "centre_node": centre,
          "cout_radio_km": cout_km, "cout_relais_dt": relais}
if reel:
    params.update({"facteur_inondation": facteur, "routes_coupees": coupees})
    try:
        upstream["temps"], upstream["isolees"] = _temps_m8(nodes, facteur, coupees,
                                                           tuple(sorted(interdits)))
    except Exception as e:  # M8 indisponible : M3 calcule des temps provisoires (temps.py)
        st.warning(f"M8 non exécuté ({e}) : temps de trajet provisoires (networkx).")
if isolees_plus:
    deja = set(upstream["isolees"]["zone"]) if "isolees" in upstream else set()
    upstream["isolees"] = pd.DataFrame({"zone": sorted(deja | set(isolees_plus))})
upstream["budgets"] = {**budgets_m1, "B_bases": budget}
data["nodes"] = nodes
cle = (source, json.dumps(params, sort_keys=True, default=str), budget,
       tuple(isolees_plus), len(nodes), tuple(sites_ids))

# ---- 3) Résolution ----------------------------------------------------------
if lancer or st.session_state.get("m3_cle") != cle:
    st.session_state["m3_cle"] = cle
    try:
        st.session_state["m3_resultat"] = solve(data, upstream, params)
        st.session_state.pop("m3_erreur", None)
    except (RuntimeError, ValueError) as e:
        st.session_state["m3_erreur"] = str(e)
        st.session_state.pop("m3_resultat", None)

if "m3_erreur" in st.session_state:
    st.error(st.session_state["m3_erreur"])
    st.stop()

res = st.session_state["m3_resultat"]
k, tables = res["kpis"], res["tables"]
couleur = {base: COULEURS[i % len(COULEURS)]
           for i, base in enumerate(tables["bases"]["base"].tolist())}

# ---- 4) KPI -----------------------------------------------------------------
c = st.columns(3)
c[0].metric("Statut", res["status"], f"{k['temps_calcul_s']:.2f} s · gap {k['gap_mip_pct']:.2f} %",
            delta_color="off")
c[1].metric("Bases ouvertes", k["nb_bases"])
c[2].metric("Coût des bases", f"{k['cout_bases_dt']:,.0f} DT",
            f"reste {k['budget_restant_dt']:,.0f} DT", delta_color="off")
c = st.columns(3)
c[0].metric("Réseau radio", f"{k['cout_radio_dt']:,.0f} DT", f"{k['nb_liaisons_radio']} liaisons",
            delta_color="off")
c[1].metric("Temps moyen", f"{k['temps_moyen_min']:.1f} min")
c[2].metric("Temps max", f"{k['temps_max_min']:.0f} min", f"T_max = {t_max:g} min",
            delta_color="off")
st.caption(f"Temps de trajet : {k['source_temps']} · modèle : {k['nb_variables']} variables, "
           f"{k['nb_contraintes']} contraintes · centre de commandement : {k['centre_node']}")
if k["zones_sans_redondance"]:
    st.warning(f"{k['zones_sans_redondance']} zone(s) n'ont pas la seconde base exigée "
               "(budget insuffisant) — voir la colonne manque_redondance.")
if k["zones_non_desservies"]:
    st.error(f"{k['zones_non_desservies']} zone(s) non desservie(s) : budget insuffisant pour "
             "leur ouvrir une base (rattachées à la base ouverte la plus proche).")
if k["penurie_t"] > 0:
    st.warning(f"Vivres : {k['penurie_t']:,.1f} t non livrées sur {k['demande_vivres_t']:,.1f} t "
               "(capacité des bases ouvertes insuffisante) — voir l'onglet Approvisionnement.")
if k["zones_hors_delai"]:
    st.info(f"{k['zones_hors_delai']} zone(s) sans base à moins de T_max : rattachée(s) "
            "à la base ouverte la plus proche par la route.")
if k["zones_sans_route"]:
    st.info(f"{k['zones_sans_route']} zone(s) sans accès routier (M8) : rattachée(s) à la "
            "base ouverte la plus proche, accès nautique (M4).")

# ---- 5) Carte ---------------------------------------------------------------
st.subheader("Carte : bases, affectation des zones et arbre radio")
carte = create_map(
    nodes,
    couverture=upstream.get("couverture"),
    bases=tables["bases"],
    affectation=tables["affectation"],
    liaisons_radio=tables["liaisons_radio"],
    sommets_radio=tables["sommets_radio"],
    sites_m3=tables["sites"],
)
st_folium(carte, height=520, use_container_width=True, returned_objects=[])

# ---- Graphiques -------------------------------------------------------------
g1, g2 = st.columns(2)
with g1:
    aff = tables["affectation"].dropna(subset=["temps_min"])
    fig = px.bar(aff, x="zone", y="temps_min", color="base", title="Temps base → zone (min)",
                 color_discrete_map=couleur)
    fig.add_hline(y=params["T_max_min"], line_dash="dash", annotation_text="T_max")
    st.plotly_chart(fig, use_container_width=True)
with g2:
    rel = tables["relaxation"].melt(id_vars="site", value_vars=["y_relaxation", "y_entier"],
                                    var_name="solution", value_name="y")
    fig = px.bar(rel, x="site", y="y", color="solution", barmode="group",
                 title=f"Relaxation linéaire vs entier (écart {k['ecart_relaxation_pct']:.2f} %, "
                       f"{k['noeuds_branch_and_bound']} nœuds B&B)")
    st.plotly_chart(fig, use_container_width=True)

# ---- 6) Tableaux + export ---------------------------------------------------
st.subheader("Résultats")
onglets = st.tabs(["Affectation", "Sites", "Approvisionnement", "Liaisons radio",
                   "Trace de Kruskal", "Arêtes candidates", "Relaxation"])
for onglet, nom in zip(onglets, ["affectation", "sites", "approvisionnement", "liaisons_radio",
                                 "trace_kruskal", "aretes_candidates", "relaxation"]):
    with onglet:
        st.dataframe(tables[nom], use_container_width=True, hide_index=True)

tampon = io.BytesIO()
with pd.ExcelWriter(tampon, engine="openpyxl") as xl:
    for nom, df in tables.items():
        if nom == "approvisionnement_exact":
            continue  # Table interne utilisée par le pipeline M5.
        df.to_excel(xl, sheet_name=nom[:31], index=False)
    pd.DataFrame([k]).T.rename(columns={0: "valeur"}).to_excel(xl, sheet_name="kpis")
st.download_button("Exporter (Excel)", tampon.getvalue(), "m3_resultats.xlsx",
                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
